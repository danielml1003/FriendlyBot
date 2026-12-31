"""Pure TFT logic: no Discord, no network. Everything here is easy to unit test."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# ---------------------------------------------------------------- Riot IDs


class RiotIdError(ValueError):
    """The text isn't a valid Riot ID. The message explains why, for the user."""


def parse_riot_id(text: str) -> tuple[str, str]:
    """'Sam #EUW ' -> ('Sam', 'EUW'). Raises RiotIdError with a friendly reason."""
    if text.count("#") != 1:
        raise RiotIdError("A Riot ID has a name and a tag separated by `#`, like `Sam#EUW`.")
    name, tag = (part.strip() for part in text.split("#"))
    if not name:
        raise RiotIdError("The name part is missing. Write it like `Sam#EUW`.")
    if not tag:
        raise RiotIdError("The tag part (after `#`) is missing. Write it like `Sam#EUW`.")
    return name, tag


# ---------------------------------------------------------------- ranks

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"]
APEX_TIERS = {"MASTER", "GRANDMASTER", "CHALLENGER"}
DIVISIONS = {"IV": 1, "III": 2, "II": 3, "I": 4}


@dataclass(frozen=True)
class Rank:
    tier: str  # e.g. "DIAMOND"
    division: str | None  # "I".."IV", or None for Master and above
    lp: int

    @classmethod
    def from_league_entry(cls, entry: dict) -> "Rank":
        tier = entry["tier"].upper()
        division = None if tier in APEX_TIERS else entry.get("rank")
        return cls(tier=tier, division=division, lp=int(entry.get("leaguePoints", 0)))

    @property
    def label(self) -> str:
        """'Diamond II 64 LP' or 'Master 120 LP'."""
        parts = [self.tier.capitalize()]
        if self.division:
            parts.append(self.division)
        return f"{' '.join(parts)} {self.lp} LP"


def rank_from_entries(entries: list[dict]) -> Rank | None:
    """Pick the Ranked TFT entry out of Riot's league entries (other queues are ignored)."""
    for entry in entries:
        if entry.get("queueType") == "RANKED_TFT" and entry.get("tier"):
            return Rank.from_league_entry(entry)
    return None


def rank_key(rank: Rank | None) -> tuple[int, int, int]:
    """Sort key using only Riot's official tier, division and LP. Unranked sorts lowest."""
    if rank is None:
        return (-1, 0, 0)
    tier = TIERS.index(rank.tier) if rank.tier in TIERS else -1
    division = DIVISIONS.get(rank.division, 0) if rank.division else 0
    return (tier, division, rank.lp)


def order_ladder(players: list[tuple]) -> list[tuple]:
    """Order (name, rank, ...) tuples best first. Players with identical ranks share a position.

    Returns (position, name, rank, ...): anything after the rank is passed through unchanged.
    Ties are listed alphabetically but keep the same position, e.g. positions 1, 2, 2, 4.
    Unranked players come last and share one position.
    """
    ordered = sorted(players, key=lambda p: (tuple(-x for x in rank_key(p[1])), p[0].lower()))
    result: list[tuple] = []
    for index, player in enumerate(ordered):
        rank = player[1]
        if result and rank_key(result[-1][2]) == rank_key(rank):
            position = result[-1][0]
        else:
            position = index + 1
        result.append((position, *player))
    return result


# ---------------------------------------------------------------- matches

RANKED_QUEUE_ID = 1100
DOUBLE_UP_QUEUE_IDS = {1160, 3020}


def queue_id(match: dict) -> int | None:
    info = match.get("info", {})
    value = info.get("queueId", info.get("queue_id"))
    return int(value) if value is not None else None


def is_ranked(match: dict) -> bool:
    return queue_id(match) == RANKED_QUEUE_ID


def is_double_up(match: dict) -> bool:
    info = match.get("info", {})
    if info.get("tft_game_type") == "pairs" or queue_id(match) in DOUBLE_UP_QUEUE_IDS:
        return True
    return any("partner_group_id" in p for p in info.get("participants", []))


def participant(match: dict, puuid: str) -> dict | None:
    for p in match.get("info", {}).get("participants", []):
        if p.get("puuid") == puuid:
            return p
    return None


def game_ended_ms(match: dict) -> int:
    """When the game ended, in milliseconds since 1970.

    Riot gives `game_datetime` and, in newer data, `gameCreation` + `game_length` (seconds).
    Taking the later of the two works whichever one `game_datetime` refers to.
    """
    info = match.get("info", {})
    ended = int(info.get("game_datetime") or 0)
    if info.get("gameCreation") and info.get("game_length"):
        ended = max(ended, int(info["gameCreation"] + info["game_length"] * 1000))
    return ended


def team_placement(placement: int) -> int:
    """Double Up: two players per team, so individual 1-2 -> team 1st, 3-4 -> 2nd, and so on."""
    return (placement + 1) // 2


def ordinal(n: int) -> str:
    """1 -> '1st', 2 -> '2nd', 11 -> '11th'."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ---------------------------------------------------------------- profile stats

PROFILE_GAMES = 20


@dataclass(frozen=True)
class ProfileStats:
    games: int
    firsts: int
    top4_rate: int  # whole percent
    avg_placement: float  # one decimal
    top_traits: list[str]  # trait ids, most played first (up to 3)


def _round_half_up(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def profile_stats(games: list[dict]) -> ProfileStats | None:
    """Stats over up to 20 participant records (newest first). None when there are no games."""
    games = games[:PROFILE_GAMES]
    if not games:
        return None
    placements = [int(g["placement"]) for g in games]
    n = len(placements)
    top4 = sum(1 for p in placements if p <= 4)
    traits = Counter(
        t["name"] for g in games for t in g.get("traits", []) if t.get("style", 0) > 0 and t.get("name")
    )
    top_traits = [name for name, _ in sorted(traits.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    return ProfileStats(
        games=n,
        firsts=sum(1 for p in placements if p == 1),
        top4_rate=int(_round_half_up(Decimal(top4 * 100) / n, "1")),
        avg_placement=float(_round_half_up(Decimal(sum(placements)) / n, "0.1")),
        top_traits=top_traits,
    )


# ---------------------------------------------------------------- units


def sort_units(units: list[dict], cost_of) -> list[dict]:
    """Strongest first: by star level, then cost, both highest first. Keeps Riot's order for ties.

    `cost_of` is a function that returns a champion's cost from its character_id.
    """
    return sorted(units, key=lambda u: (-int(u.get("tier", 1)), -int(cost_of(u.get("character_id", "")) or 0)))
