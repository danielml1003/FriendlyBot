"""Shared test helpers: a fake Riot API, fake Discord interactions, and a temporary database."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import discord
import pytest

import db
from tft.ddragon import FILES, StaticData
from tft.riot import RiotNotFound

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text())


def make_match(match_id, *, queue=1100, placement=1, puuid="puuid-sam", ended_ms=1767102105300):
    """A copy of the Ranked fixture with a new ID, queue and placement for `puuid`."""
    match = copy.deepcopy(load_fixture("match_ranked.json"))
    match["metadata"]["match_id"] = match_id
    match["info"].update(queueId=queue, queue_id=queue, game_datetime=ended_ms, gameCreation=ended_ms - 2105300)
    for p in match["info"]["participants"]:
        if p["puuid"] == "puuid-sam":
            p["puuid"] = puuid
            p["placement"] = placement
    return match


class FakeRiot:
    """Answers like Riot's API from in-memory data and records every call."""

    def __init__(self):
        self.accounts = {}  # puuid -> {"puuid", "gameName", "tagLine"}
        self.entries = {}  # puuid -> league entries
        self.ids = {}  # puuid -> match IDs, newest first
        self.matches = {}  # match ID -> match
        self.calls = []
        self.error = None  # raise this from every call when set

    def add_account(self, puuid, name, tag):
        self.accounts[puuid] = {"puuid": puuid, "gameName": name, "tagLine": tag}

    def _call(self, *args):
        self.calls.append(args)
        if self.error:
            raise self.error

    async def account_by_riot_id(self, region, name, tag):
        self._call("account_by_riot_id", region.regional, name, tag)
        for account in self.accounts.values():
            if account["gameName"].lower() == name.lower() and account["tagLine"].lower() == tag.lower():
                return dict(account)
        raise RiotNotFound(name)

    async def account_by_puuid(self, region, puuid):
        self._call("account_by_puuid", region.regional, puuid)
        if puuid not in self.accounts:
            raise RiotNotFound(puuid)
        return dict(self.accounts[puuid])

    async def league_entries(self, region, puuid):
        self._call("league_entries", region.platform, puuid)
        return self.entries.get(puuid, [])

    async def match_ids(self, region, puuid, count=20):
        self._call("match_ids", region.regional, puuid, count)
        return self.ids.get(puuid, [])[:count]

    async def match(self, region, match_id):
        self._call("match", region.regional, match_id)
        if match_id not in self.matches:
            raise RiotNotFound(match_id)
        return copy.deepcopy(self.matches[match_id])

    async def close(self):
        pass

    def count(self, name):
        return sum(1 for call in self.calls if call[0] == name)


# ---------------------------------------------------------------- fake Discord objects


class FakeResponse:
    def __init__(self, interaction):
        self.interaction = interaction
        self.done = False

    def is_done(self):
        return self.done

    async def send_message(self, content=None, *, ephemeral=False, embed=None, file=None):
        self.done = True
        self.interaction.messages.append(SimpleNamespace(content=content, ephemeral=ephemeral, embed=embed, file=file))

    async def defer(self, *, ephemeral=False, thinking=False):
        self.done = True
        self.interaction.deferred = "private" if ephemeral else "public"


class FakeFollowup:
    def __init__(self, interaction):
        self.interaction = interaction

    async def send(self, content=None, *, ephemeral=False, embed=None, file=None):
        self.interaction.messages.append(SimpleNamespace(content=content, ephemeral=ephemeral, embed=embed, file=file))


class FakeGuild:
    def __init__(self, guild_id=100, name="Friends", members=None):
        self.id = guild_id
        self.name = name
        self.members = {m.id: m for m in (members or [])}

    def get_member(self, user_id):
        return None  # like a bot without the members intent: nobody is cached

    async def fetch_member(self, user_id):
        if user_id not in self.members:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "Unknown Member")
        return self.members[user_id]


class FakeInteraction:
    def __init__(self, user, guild=None):
        self.user = user
        self.guild = guild
        self.messages = []
        self.deferred = None
        self.deleted_original = False
        self.response = FakeResponse(self)
        self.followup = FakeFollowup(self)

    async def delete_original_response(self):
        self.deleted_original = True

    @property
    def last(self):
        return self.messages[-1]


def user(user_id, name):
    return SimpleNamespace(id=user_id, display_name=name, mention=f"<@{user_id}>")


# ---------------------------------------------------------------- fixtures


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "bot.db")
    db.init()


@pytest.fixture
def static(tmp_path):
    data = StaticData(cache_dir=tmp_path / "ddragon")
    files = {kind: json.loads((FIXTURES / "ddragon" / f"{name}.json").read_text()) for kind, name in FILES.items()}
    data.load("16.24.1", files)
    return data
