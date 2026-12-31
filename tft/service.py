"""Looks up linked players' Riot IDs, ranks and matches, with the caching described in design.md.

- Ranks are cached in memory for 5 minutes, match ID lists for 60 seconds.
- Finished matches never change, so each one is downloaded once and kept in the database.
- A player's Riot ID is checked again once a day, so renames show up without linking again.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from dataclasses import dataclass

import db

from .ddragon import StaticData
from .riot import REGIONS, Region, RiotClient, RiotError, RiotNotFound
from .stats import PROFILE_GAMES, RANKED_QUEUE_ID, Rank, participant, queue_id, rank_from_entries

log = logging.getLogger("tft.service")

RANK_TTL = 5 * 60
IDS_TTL = 60
NAME_TTL = 24 * 60 * 60
LOOKBACK = 40  # match IDs to look through for up to 20 ranked games
BATCH = 10  # matches downloaded at a time while looking for ranked games


@dataclass(frozen=True)
class Player:
    discord_user_id: int
    puuid: str
    riot_id: str  # current "Name#TAG"
    region: Region


class TFTService:
    def __init__(self, client: RiotClient, static: StaticData, clock=time.monotonic, wall_clock=time.time):
        self.client = client
        self.static = static
        self.clock = clock
        self.wall_clock = wall_clock
        self._ranks: dict[str, tuple[float, Rank | None]] = {}
        self._ids: dict[str, tuple[float, list[str]]] = {}

    async def find_account(self, region: str, name: str, tag: str) -> dict:
        """Riot's account for a Riot ID: {"puuid", "gameName", "tagLine"}. Raises RiotNotFound."""
        return await self.client.account_by_riot_id(REGIONS[region], name, tag)

    async def player(self, link: sqlite3.Row) -> Player:
        """The linked player, with their Riot ID re-checked if the saved one is over a day old."""
        region = REGIONS[link["region"]]
        name, tag = link["game_name"], link["tag_line"]
        if self.wall_clock() - link["name_checked_at"] > NAME_TTL:
            try:
                account = await self.client.account_by_puuid(region, link["puuid"])
            except RiotError as e:
                log.info("Couldn't refresh the Riot ID of %s, using the saved one: %r", link["puuid"], e)
            else:
                name, tag = account.get("gameName") or name, account.get("tagLine") or tag
                db.tft_update_name(link["discord_user_id"], name, tag)
        return Player(link["discord_user_id"], link["puuid"], f"{name}#{tag}", region)

    async def rank(self, player: Player) -> Rank | None:
        cached = self._ranks.get(player.puuid)
        if cached and self.clock() - cached[0] < RANK_TTL:
            return cached[1]
        rank = rank_from_entries(await self.client.league_entries(player.region, player.puuid))
        self._ranks[player.puuid] = (self.clock(), rank)
        return rank

    async def match_ids(self, player: Player) -> list[str]:
        cached = self._ids.get(player.puuid)
        if cached and self.clock() - cached[0] < IDS_TTL:
            return cached[1]
        ids = await self.client.match_ids(player.region, player.puuid, count=LOOKBACK)
        self._ids[player.puuid] = (self.clock(), ids)
        return ids

    async def match(self, player: Player, match_id: str) -> dict | None:
        """A finished match, from the database if we have it. None if Riot can't return it."""
        stored = db.tft_get_match(match_id)
        if stored is not None:
            return stored
        try:
            match = await self.client.match(player.region, match_id)
        except RiotNotFound:
            return None
        db.tft_save_match(match_id, player.region.name, match)
        return match

    def is_ranked(self, match: dict) -> bool:
        queue_type = self.static.queue_type(queue_id(match))
        if queue_type:
            return queue_type == "RANKED_TFT"
        return queue_id(match) == RANKED_QUEUE_ID

    async def ranked_games(self, player: Player) -> list[dict]:
        """The player's own records from up to 20 of their most recent Ranked games, newest first."""
        ids = await self.match_ids(player)
        games: list[dict] = []
        for start in range(0, len(ids), BATCH):
            matches = await _gather(*(self.match(player, match_id) for match_id in ids[start : start + BATCH]))
            for match in matches:
                me = participant(match, player.puuid) if match else None
                if me and self.is_ranked(match):
                    games.append(me)
            if len(games) >= PROFILE_GAMES:
                break
        return games[:PROFILE_GAMES]

    async def last_game(self, player: Player) -> dict | None:
        """The player's most recent finished game in any mode, or None."""
        for match_id in (await self.match_ids(player))[:3]:
            match = await self.match(player, match_id)
            if match and participant(match, player.puuid):
                return match
        return None

    async def prefetch(self, link: sqlite3.Row) -> None:
        """Download a newly linked player's recent matches, so their first /tft profile is quick."""
        try:
            await self.ranked_games(await self.player(link))
        except Exception:
            log.warning("Background download of recent matches failed", exc_info=True)

    def forget(self, puuid: str) -> None:
        self._ranks.pop(puuid, None)
        self._ids.pop(puuid, None)


async def _gather(*aws):
    """Like asyncio.gather, but waits for everything to finish before raising the first error."""
    results = await asyncio.gather(*aws, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return results
