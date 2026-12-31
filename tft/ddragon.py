"""Riot's Data Dragon: TFT champion, trait, item, augment and queue names, costs and icons.

Match data and Data Dragon don't always use the same IDs (for example `TFT19_Ziggs` in a match
and `DA_Ziggs19` in Data Dragon), so lookups try the exact ID first and then a normalized form.
Anything still unknown gets a readable name made from its ID and no icon.
"""

from __future__ import annotations

import asyncio
import logging
import re
import string
import time
from dataclasses import dataclass
from pathlib import Path

import aiohttp

log = logging.getLogger("tft.ddragon")

DDRAGON_URL = "https://ddragon.leagueoflegends.com"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / "cache" / "ddragon"
FILES = {
    "champion": "tft-champion",
    "trait": "tft-trait",
    "item": "tft-item",
    "augment": "tft-augments",
    "queue": "tft-queues",
}
REFRESH_AFTER = 24 * 60 * 60  # seconds
RETRY_AFTER = 10 * 60  # after a failed load, wait this long before trying again

QUEUE_LABELS = {  # by Data Dragon's queueType
    "RANKED_TFT": "Ranked",
    "NORMAL_TFT": "Normal",
    "RANKED_TFT_DOUBLE_UP": "Double Up",
    "RANKED_TFT_PAIRS": "Double Up",
    "RANKED_TFT_TURBO": "Hyper Roll",
}
FALLBACK_QUEUES = {1100: "Ranked", 1090: "Normal", 1160: "Double Up", 1130: "Hyper Roll"}


class IconsUnavailable(Exception):
    """Data Dragon couldn't be reached, so cards can't be drawn right now."""


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    image: str | None  # path under the version folder, e.g. "img/tft-champion/DA_Ziggs19.png"
    cost: int | None = None
    queue_type: str | None = None


# ---------------------------------------------------------------- ID helpers

_PREFIX = re.compile(r"^(da_|tft\d*_|set\d+_|\d+_|item_|augment_)", re.IGNORECASE)


def _strip_prefixes(text: str) -> str:
    previous = None
    while previous != text:
        previous, text = text, _PREFIX.sub("", text)
    return text


def norm_id(raw: str) -> str:
    """'TFT19_Ziggs', 'DA_Ziggs19' -> 'ziggs'; 'TFT_Item_InfinityEdge', 'DA_InfinityEdge' -> 'infinityedge'."""
    text = _strip_prefixes(raw.lower())
    text = re.sub(r"(?<=[a-z])\d+(?=_|$)", "", text)  # set number glued to a word: ziggs19, zeri19_unique
    return text.replace("_", "")


def pretty_id(raw: str) -> str:
    """A readable name for an ID Data Dragon doesn't know: 'TFT19_BrandNewChamp' -> 'Brand New Champ'."""
    text = _strip_prefixes(raw)
    text = re.sub(r"(?<=[A-Za-z])\d+(?=_|$)", "", text)
    text = text.replace("_", " ")
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text.strip() or raw


# ---------------------------------------------------------------- static data


class StaticData:
    def __init__(self, cache_dir: Path = DEFAULT_CACHE_DIR, base_url: str = DDRAGON_URL, timeout: float = 15):
        self.cache_dir = Path(cache_dir)
        self.base_url = base_url
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.version: str | None = None
        self.loaded_at = 0.0
        self._tried_at = 0.0
        self._exact: dict[str, dict[str, Entry]] = {kind: {} for kind in FILES}
        self._normal: dict[str, dict[str, Entry]] = {kind: {} for kind in FILES}
        self._missing_icons: set[str] = set()
        self._session: aiohttp.ClientSession | None = None
        self._icon_limit = asyncio.Semaphore(8)

    # ---- loading ----

    def load(self, version: str, files: dict[str, dict]) -> None:
        """Build lookups from Data Dragon JSON documents, keyed like FILES (champion, trait, ...)."""
        for kind, document in files.items():
            exact, normal = {}, {}
            for key, raw in document.get("data", {}).items():
                entry = _entry(kind, key, raw)
                exact[entry.id] = entry
                exact.setdefault(key, entry)
                normal.setdefault(norm_id(entry.id), entry)
            self._exact[kind], self._normal[kind] = exact, normal
        self.version = version
        self.loaded_at = time.time()

    async def refresh(self) -> bool:
        """Load the newest Data Dragon version. Returns False (and keeps old data) if it fails."""
        try:
            versions = await self._get_json("/api/versions.json")
            latest = versions[0]
            documents = await asyncio.gather(
                *(self._get_json(f"/cdn/{latest}/data/en_US/{name}.json") for name in FILES.values())
            )
            self.load(latest, dict(zip(FILES, documents)))
            log.info("Loaded TFT static data %s", latest)
            return True
        except Exception:
            log.exception("Could not load Data Dragon; keeping %s", self.version or "no data")
            return False

    async def ensure_fresh(self) -> None:
        """Reload once a day. After a failure, wait a while before trying again so commands stay quick."""
        now = time.time()
        if now - self.loaded_at > REFRESH_AFTER and now - self._tried_at > RETRY_AFTER:
            self._tried_at = now
            await self.refresh()

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ---- lookups ----

    def lookup(self, kind: str, raw_id: str) -> Entry | None:
        if not raw_id:
            return None
        return self._exact[kind].get(raw_id) or self._normal[kind].get(norm_id(raw_id))

    def name(self, kind: str, raw_id: str) -> str:
        entry = self.lookup(kind, raw_id)
        return entry.name if entry else pretty_id(raw_id)

    def cost(self, champion_id: str) -> int | None:
        entry = self.lookup("champion", champion_id)
        return entry.cost if entry else None

    def queue_type(self, queue_id: int | None) -> str | None:
        """Data Dragon's queue type, e.g. "RANKED_TFT", or None if the queue isn't listed."""
        entry = self._exact["queue"].get(str(queue_id)) if queue_id is not None else None
        return entry.queue_type if entry else None

    def queue_label(self, queue_id: int | None) -> str:
        entry = self._exact["queue"].get(str(queue_id)) if queue_id is not None else None
        if entry:
            if entry.name.upper().startswith("CUSTOM"):
                return "Custom"
            readable = entry.name if any(c.islower() for c in entry.name) else string.capwords(entry.name.lower())
            return QUEUE_LABELS.get(entry.queue_type or "", readable)
        return FALLBACK_QUEUES.get(queue_id, "TFT")

    # ---- icons ----

    def icon_path(self, kind: str, raw_id: str) -> Path | None:
        entry = self.lookup(kind, raw_id)
        if not entry or not entry.image or not self.version:
            return None
        return self.cache_dir / self.version / entry.image

    async def icon(self, kind: str, raw_id: str) -> bytes | None:
        """Icon bytes from the disk cache, downloading them the first time.

        Returns None for IDs without an icon. Raises IconsUnavailable if Data Dragon can't be reached.
        """
        path = self.icon_path(kind, raw_id)
        if path is None:
            return None
        if path.exists():
            return path.read_bytes()
        entry = self.lookup(kind, raw_id)
        url = f"{self.base_url}/cdn/{self.version}/{entry.image}"
        if url in self._missing_icons:
            return None
        async with self._icon_limit:
            try:
                session = self._get_session()
                async with session.get(url) as resp:
                    if resp.status in (403, 404):
                        self._missing_icons.add(url)
                        return None
                    if resp.status != 200:
                        raise IconsUnavailable(f"Data Dragon answered {resp.status}")
                    data = await resp.read()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                raise IconsUnavailable(repr(e)) from e
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return data

    async def icons(self, wanted) -> dict[tuple[str, str], bytes | None]:
        """Fetch several icons at once. `wanted` is an iterable of (kind, id) pairs."""
        keys = list(dict.fromkeys(wanted))
        # Let every download finish before reporting a failure, so none is left running in the background.
        results = await asyncio.gather(*(self.icon(kind, raw_id) for kind, raw_id in keys), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result
        return dict(zip(keys, results))

    # ---- HTTP ----

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout, trust_env=True)
        return self._session

    async def _get_json(self, path: str):
        async with self._get_session().get(self.base_url + path) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)


def _entry(kind: str, key: str, raw: dict) -> Entry:
    image = raw.get("image") or {}
    group = Path(image.get("group") or f"tft-{kind}").name
    # Champions have a square "icon" (Set 19.1+) as well as a wide splash in "full".
    file_name = image.get("icon") if kind == "champion" and image.get("icon") else image.get("full")
    image_path = f"img/{group}/{Path(file_name).name}" if file_name else None
    cost = raw.get("cost", raw.get("tier")) if kind == "champion" else None
    return Entry(
        id=str(raw.get("id") or key),
        name=raw.get("name") or pretty_id(str(raw.get("id") or key)),
        image=image_path,
        cost=int(cost) if isinstance(cost, (int, float)) else None,
        queue_type=raw.get("queueType"),
    )
