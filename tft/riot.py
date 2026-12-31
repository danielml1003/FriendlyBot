"""A small async client for the Riot API endpoints FriendlyBot uses for TFT.

It keeps requests within the key's rate limits and turns Riot's errors into three
exception types the commands can show friendly messages for.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass
from urllib.parse import quote

import aiohttp

log = logging.getLogger("tft.riot")

# ---------------------------------------------------------------- regions


@dataclass(frozen=True)
class Region:
    name: str  # what users pick, e.g. "EUW"
    platform: str  # host for rank lookups, e.g. "euw1"
    regional: str  # host for accounts and matches, e.g. "europe"


REGIONS: dict[str, Region] = {
    "EUW": Region("EUW", "euw1", "europe"),
    "EUNE": Region("EUNE", "eun1", "europe"),
    "TR": Region("TR", "tr1", "europe"),
    "NA": Region("NA", "na1", "americas"),
    "KR": Region("KR", "kr", "asia"),
}
DEFAULT_REGION = "EUW"

# ---------------------------------------------------------------- errors


class RiotError(Exception):
    """Base class for Riot API problems."""


class RiotKeyError(RiotError):
    """Riot rejected the API key (missing, wrong or expired)."""


class RiotNotFound(RiotError):
    """Riot has no such account or match."""


class RiotUnavailable(RiotError):
    """Riot is down, too slow, or still rate-limiting us after a retry."""


# ---------------------------------------------------------------- rate limiting

# Limits for a personal API key, counted separately for every host (euw1, europe, ...).
# With a production key you can raise these to what the Riot developer portal shows.
PERSONAL_KEY_LIMITS = ((20, 1.0), (100, 120.0))  # (requests, per seconds)


class RateLimiter:
    """Sliding-window limiter: a request waits until every window has room."""

    def __init__(self, windows=PERSONAL_KEY_LIMITS, clock=time.monotonic, sleep=asyncio.sleep):
        self.windows = [(limit, period, deque()) for limit, period in windows]
        self.clock = clock
        self.sleep = sleep
        self.paused_until = 0.0
        self._lock = asyncio.Lock()

    def pause(self, seconds: float) -> None:
        """Riot told us to back off: send nothing to this host for `seconds`."""
        self.paused_until = max(self.paused_until, self.clock() + seconds)

    def _wait_time(self, now: float) -> float:
        wait = max(0.0, self.paused_until - now)
        for limit, period, stamps in self.windows:
            while stamps and stamps[0] <= now - period:
                stamps.popleft()
            if len(stamps) >= limit:
                wait = max(wait, stamps[0] + period - now)
        return wait

    async def acquire(self) -> None:
        async with self._lock:  # one waiter at a time keeps requests in order
            while True:
                now = self.clock()
                wait = self._wait_time(now)
                if wait <= 0:
                    for _, _, stamps in self.windows:
                        stamps.append(now)
                    return
                await self.sleep(wait)


# ---------------------------------------------------------------- client


class RiotClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://{host}.api.riotgames.com",
        timeout: float = 10.0,
        limiter_factory=RateLimiter,
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self._limiter_factory = limiter_factory
        self._limiters: dict[str, RateLimiter] = {}
        self._session: aiohttp.ClientSession | None = None

    def limiter(self, host: str) -> RateLimiter:
        if host not in self._limiters:
            self._limiters[host] = self._limiter_factory()
        return self._limiters[host]

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def _get(self, host: str, path: str, params: dict | None = None):
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self.timeout, trust_env=True)
        url = self.base_url.format(host=host) + path
        limiter = self.limiter(host)

        for attempt in (1, 2):
            await limiter.acquire()
            try:
                async with self._session.get(url, params=params, headers={"X-Riot-Token": self.api_key}) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    if resp.status in (401, 403):
                        raise RiotKeyError(f"Riot rejected the API key ({resp.status}) for {path}")
                    if resp.status == 404:
                        raise RiotNotFound(path)
                    if resp.status == 429:
                        retry_after = _retry_after(resp.headers.get("Retry-After"))
                        log.warning("Rate limited by Riot on %s, waiting %ss", host, retry_after)
                        limiter.pause(retry_after)
                        if attempt == 1:
                            continue
                        raise RiotUnavailable("still rate limited after waiting")
                    raise RiotUnavailable(f"Riot answered {resp.status} for {path}")
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                raise RiotUnavailable(f"could not reach Riot: {e!r}") from e
        raise RiotUnavailable("unreachable")  # pragma: no cover

    # ---- endpoints (see design.md for the routing of each) ----

    async def account_by_riot_id(self, region: Region, name: str, tag: str) -> dict:
        path = f"/riot/account/v1/accounts/by-riot-id/{quote(name, safe='')}/{quote(tag, safe='')}"
        return await self._get(region.regional, path)

    async def account_by_puuid(self, region: Region, puuid: str) -> dict:
        return await self._get(region.regional, f"/riot/account/v1/accounts/by-puuid/{quote(puuid, safe='')}")

    async def league_entries(self, region: Region, puuid: str) -> list[dict]:
        return await self._get(region.platform, f"/tft/league/v1/by-puuid/{quote(puuid, safe='')}")

    async def match_ids(self, region: Region, puuid: str, count: int = 20) -> list[str]:
        path = f"/tft/match/v1/matches/by-puuid/{quote(puuid, safe='')}/ids"
        return await self._get(region.regional, path, params={"count": count})

    async def match(self, region: Region, match_id: str) -> dict:
        return await self._get(region.regional, f"/tft/match/v1/matches/{quote(match_id, safe='')}")


def _retry_after(value: str | None) -> float:
    try:
        return max(1.0, float(value))
    except (TypeError, ValueError):
        return 10.0
