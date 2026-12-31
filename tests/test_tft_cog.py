"""The /tft commands, run against a fake Riot API and fake Discord interactions.

Each test follows a scenario from openspec/changes/add-tft-stats/specs/. The real check in a
Discord server (tasks 7.2 to 7.6) still has to be done by hand.
"""

import asyncio
import logging
import time

import discord
import pytest

import db
from cogs.tft import EMPTY_LADDER, KEY_NEEDS_RENEWING, NOT_SET_UP, RIOT_DOWN, SERVER_ONLY, TFT
from tft import cards
from tft.riot import RiotKeyError, RiotUnavailable
from tft.service import NAME_TTL, RANK_TTL

from conftest import FakeGuild, FakeInteraction, FakeRiot, load_fixture, make_match, user

SAM, JO, KIM = user(1, "Sam"), user(2, "Jo"), user(3, "Kim")
DIAMOND_II = [{"queueType": "RANKED_TFT", "tier": "DIAMOND", "rank": "II", "leaguePoints": 64}]


@pytest.fixture
def riot():
    fake = FakeRiot()
    fake.add_account("puuid-sam", "Sam", "EUW")
    fake.add_account("puuid-jo", "Jo", "EUW")
    fake.add_account("puuid-kim", "Kim", "NA1")
    fake.entries["puuid-sam"] = DIAMOND_II
    fake.ids["puuid-sam"] = ["EUW1_3", "EUW1_2", "EUW1_1"]
    fake.matches["EUW1_3"] = make_match("EUW1_3", placement=1)
    fake.matches["EUW1_2"] = make_match("EUW1_2", placement=4)
    fake.matches["EUW1_1"] = make_match("EUW1_1", queue=1090, placement=8)  # Normal: not in ranked stats
    return fake


@pytest.fixture
def cog(riot, static, temp_db, monkeypatch):
    tft = TFT(bot=None, api_key="test-key", static=static, client=riot)
    tft.sent_cards = []

    async def capture(interaction, card):
        tft.sent_cards.append(card)
        await interaction.followup.send(f"[{type(card).__name__}]")

    monkeypatch.setattr(tft, "_send_card", capture)
    return tft


async def call(cog, name, interaction, **options):
    command = next(c for c in cog.app_command.commands if c.name == name)
    await command.callback(cog, interaction, **options)
    if cog._background:
        await asyncio.gather(*cog._background)


def link(cog, who, riot_id, guild=None, **options):
    interaction = FakeInteraction(who, guild)
    asyncio.run(call(cog, "link", interaction, riot_id=riot_id, **options))
    return interaction


# ---------------------------------------------------------------- no key


def test_every_command_says_not_set_up_without_key(static, temp_db, monkeypatch):
    monkeypatch.delenv("RIOT_API_KEY", raising=False)
    tft = TFT(bot=None, static=static)
    assert tft.service is None
    for name, options in [("link", {"riot_id": "Sam#EUW"}), ("unlink", {}), ("profile", {}), ("lastgame", {}), ("ladder", {})]:
        interaction = FakeInteraction(SAM, FakeGuild())
        asyncio.run(call(tft, name, interaction, **options))
        assert interaction.last.content == NOT_SET_UP and interaction.last.ephemeral, name


# ---------------------------------------------------------------- tft-accounts


def test_successful_link_uses_official_spelling_and_joins_ladder(cog, riot):
    guild = FakeGuild(members=[SAM])
    interaction = link(cog, SAM, "sam # euw", guild)
    assert interaction.deferred == "private"
    assert interaction.last.ephemeral and interaction.last.content.startswith("Linked to **Sam#EUW** (EUW)")
    assert db.tft_get_link(1)["puuid"] == "puuid-sam"
    assert [r["discord_user_id"] for r in db.tft_ladder_links(100)] == [1]
    assert ("account_by_riot_id", "europe", "sam", "euw") in riot.calls
    # recent matches were downloaded in the background
    assert db.tft_get_match("EUW1_3") is not None


def test_link_other_region(cog, riot):
    interaction = link(cog, KIM, "Kim#NA1", region="NA")
    assert ("account_by_riot_id", "americas", "Kim", "NA1") in riot.calls
    assert db.tft_get_link(3)["region"] == "NA" and "(NA)" in interaction.last.content


def test_region_choices(cog):
    command = next(c for c in cog.app_command.commands if c.name == "link")
    region = next(p for p in command.parameters if p.name == "region")
    assert [c.value for c in region.choices] == ["EUW", "EUNE", "NA", "TR", "KR"]
    assert region.default == "EUW" and not region.required


def test_missing_tag_is_explained_privately(cog, riot):
    interaction = link(cog, SAM, "Sam")
    assert interaction.deferred is None and interaction.last.ephemeral
    assert "Sam#EUW" in interaction.last.content and riot.calls == []


def test_unknown_account_keeps_previous_link(cog):
    link(cog, SAM, "Sam#EUW")
    interaction = link(cog, SAM, "NoSuchPlayer#XYZ")
    assert "couldn't find" in interaction.last.content and interaction.last.ephemeral
    assert db.tft_get_link(1)["puuid"] == "puuid-sam"


def test_switching_accounts(cog, riot):
    riot.add_account("puuid-alt", "SamAlt", "EUW")
    link(cog, SAM, "Sam#EUW")
    link(cog, SAM, "SamAlt#EUW")
    assert db.tft_get_link(1)["puuid"] == "puuid-alt"


def test_account_taken(cog):
    link(cog, SAM, "Sam#EUW")
    interaction = link(cog, JO, "Sam#EUW")
    assert "already linked by someone else" in interaction.last.content and interaction.last.ephemeral
    assert db.tft_get_link(2) is None


def test_joining_a_second_servers_ladder(cog):
    link(cog, SAM, "Sam#EUW", FakeGuild(100))
    link(cog, SAM, "Sam#EUW", FakeGuild(200))
    assert len(db.tft_ladder_links(100)) == 1 and len(db.tft_ladder_links(200)) == 1


def test_linking_in_dms_joins_no_ladder(cog):
    interaction = link(cog, SAM, "Sam#EUW", guild=None)
    assert db.tft_get_link(1) is not None and db.tft_ladder_links(100) == []
    assert "in a server" in interaction.last.content


def test_player_rename_shows_new_riot_id(cog, riot):
    link(cog, SAM, "Sam#EUW")
    riot.add_account("puuid-sam", "Samwise", "EUW")
    cog.service.wall_clock = lambda: time.time() + NAME_TTL + 1
    asyncio.run(call(cog, "profile", FakeInteraction(SAM)))
    assert cog.sent_cards[-1].riot_id == "Samwise#EUW"
    assert db.tft_get_link(1)["game_name"] == "Samwise"


def test_unlink_then_profile(cog):
    link(cog, SAM, "Sam#EUW", FakeGuild(100))
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "unlink", interaction))
    assert interaction.last.ephemeral and "unlinked" in interaction.last.content
    assert db.tft_ladder_links(100) == []
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "profile", interaction))
    assert "haven't linked" in interaction.last.content and interaction.last.ephemeral


def test_unlink_with_nothing_linked(cog):
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "unlink", interaction))
    assert "nothing to unlink" in interaction.last.content and interaction.last.ephemeral


# ---------------------------------------------------------------- tft-stats: profile


def test_profile_card(cog):
    link(cog, SAM, "Sam#EUW")
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "profile", interaction))
    assert interaction.deferred == "public"
    card = cog.sent_cards[-1]
    assert (card.riot_id, card.region, card.rank.label) == ("Sam#EUW", "EUW", "Diamond II 64 LP")
    assert card.stats.games == 2 and card.stats.firsts == 1 and card.stats.avg_placement == 2.5  # Normal game left out


def test_viewing_a_friend(cog):
    link(cog, SAM, "Sam#EUW")
    asyncio.run(call(cog, "profile", FakeInteraction(JO), member=SAM))
    assert cog.sent_cards[-1].riot_id == "Sam#EUW"


def test_unranked_without_games(cog, riot):
    link(cog, JO, "Jo#EUW")
    asyncio.run(call(cog, "profile", FakeInteraction(JO)))
    card = cog.sent_cards[-1]
    assert card.rank is None and card.stats is None


def test_profile_looks_back_40_matches_for_20_ranked(cog, riot):
    riot.ids["puuid-sam"] = [f"EUW1_{n}" for n in range(100, 60, -1)]  # 40 IDs, newest first
    for n in range(100, 60, -1):
        riot.matches[f"EUW1_{n}"] = make_match(f"EUW1_{n}", queue=1100 if n % 2 else 1090, placement=2)
    link(cog, SAM, "Sam#EUW")  # also downloads the recent matches in the background
    asyncio.run(call(cog, "profile", FakeInteraction(SAM)))
    assert ("match_ids", "europe", "puuid-sam", 40) in riot.calls
    assert cog.sent_cards[-1].stats.games == 20


def test_profile_stops_downloading_once_it_has_20(cog, riot, temp_db):
    riot.ids["puuid-sam"] = [f"EUW1_{n}" for n in range(40)]
    for n in range(40):
        riot.matches[f"EUW1_{n}"] = make_match(f"EUW1_{n}")
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    asyncio.run(call(cog, "profile", FakeInteraction(SAM)))
    assert riot.count("match") == 20


def test_rank_is_cached_for_five_minutes(cog, riot):
    link(cog, SAM, "Sam#EUW")
    now = [1000.0]
    cog.service.clock = lambda: now[0]
    for _ in range(2):
        asyncio.run(call(cog, "profile", FakeInteraction(SAM)))
    assert riot.count("league_entries") == 1
    now[0] += RANK_TTL + 1
    asyncio.run(call(cog, "profile", FakeInteraction(SAM)))
    assert riot.count("league_entries") == 2


def test_caller_not_linked(cog):
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "profile", interaction))
    assert "/tft link" in interaction.last.content and interaction.last.ephemeral and interaction.deferred is None


def test_member_not_linked(cog):
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "lastgame", interaction, member=JO))
    assert interaction.last.content == "Jo hasn't linked a Riot account." and interaction.last.ephemeral


# ---------------------------------------------------------------- tft-stats: last game


def test_last_game_ranked(cog):
    link(cog, SAM, "Sam#EUW")
    asyncio.run(call(cog, "lastgame", FakeInteraction(SAM)))
    card = cog.sent_cards[-1]
    assert (card.mode, card.placement, card.level) == ("Ranked", 1, 9)
    assert card.units[0].name == "Kennen" and card.units[0].stars == 3


def test_last_game_double_up(cog, riot):
    riot.ids["puuid-sam"] = ["EUW1_9"] + riot.ids["puuid-sam"]
    riot.matches["EUW1_9"] = load_fixture("match_doubleup.json")
    link(cog, SAM, "Sam#EUW")
    asyncio.run(call(cog, "lastgame", FakeInteraction(SAM)))
    card = cog.sent_cards[-1]
    assert (card.mode, card.placement) == ("Double Up", 2)


def test_last_game_any_mode(cog, riot):
    riot.ids["puuid-sam"] = ["EUW1_1"]  # a Normal game
    link(cog, SAM, "Sam#EUW")
    asyncio.run(call(cog, "lastgame", FakeInteraction(SAM)))
    assert cog.sent_cards[-1].mode == "Normal"


def test_no_games_found(cog, riot):
    link(cog, JO, "Jo#EUW")
    interaction = FakeInteraction(JO)
    asyncio.run(call(cog, "lastgame", interaction))
    assert interaction.last.content == "I couldn't find any recent TFT games for **Jo#EUW**."


# ---------------------------------------------------------------- tft-stats: ladder


def test_ladder_order_and_members_who_left(cog, riot):
    riot.entries["puuid-jo"] = [{"queueType": "RANKED_TFT", "tier": "MASTER", "rank": "I", "leaguePoints": 120}]
    riot.add_account("puuid-gone", "Gone", "EUW")
    guild = FakeGuild(100, "Friends", members=[SAM, JO, KIM])
    for who, riot_id in [(SAM, "Sam#EUW"), (JO, "Jo#EUW"), (KIM, "Kim#NA1")]:
        link(cog, who, riot_id, guild, **({"region": "NA"} if who is KIM else {}))
    db.tft_save_link(99, "puuid-gone", "Gone", "EUW", "EUW")
    db.tft_join_ladder(100, 99)  # linked, but no longer in the server
    interaction = FakeInteraction(SAM, guild)
    asyncio.run(call(cog, "ladder", interaction))
    card = cog.sent_cards[-1]
    assert card.server == "Friends"
    assert [(r.position, r.name) for r in card.rows] == [(1, "Jo"), (2, "Sam"), (3, "Kim")]
    assert card.rows[2].rank is None


def test_empty_ladder(cog):
    interaction = FakeInteraction(SAM, FakeGuild())
    asyncio.run(call(cog, "ladder", interaction))
    assert interaction.last.content == EMPTY_LADDER and "/tft link" in EMPTY_LADDER


def test_ladder_only_in_servers(cog):
    interaction = FakeInteraction(SAM, None)
    asyncio.run(call(cog, "ladder", interaction))
    assert interaction.last.content == SERVER_ONLY and interaction.last.ephemeral


# ---------------------------------------------------------------- Riot problems


def test_riot_down_after_defer_is_private(cog, riot):
    link(cog, SAM, "Sam#EUW")
    riot.error = RiotUnavailable("503")
    interaction = FakeInteraction(SAM)
    asyncio.run(call(cog, "profile", interaction))
    assert interaction.deferred == "public" and interaction.deleted_original
    assert interaction.last.content == RIOT_DOWN and interaction.last.ephemeral


def test_expired_key_is_logged(cog, riot, caplog):
    link(cog, SAM, "Sam#EUW")
    cog.service.forget("puuid-sam")  # empty the caches so the next command has to ask Riot
    riot.error = RiotKeyError("401")
    interaction = FakeInteraction(SAM)
    with caplog.at_level(logging.ERROR, logger="cogs.tft"):
        asyncio.run(call(cog, "lastgame", interaction))
    assert interaction.last.content == KEY_NEEDS_RENEWING and interaction.last.ephemeral
    assert "renew RIOT_API_KEY" in caplog.text


def test_link_error_stays_private_without_deleting(cog, riot):
    riot.error = RiotUnavailable("timeout")
    interaction = link(cog, SAM, "Sam#EUW")
    assert interaction.last.content == RIOT_DOWN and interaction.last.ephemeral and not interaction.deleted_original


# ---------------------------------------------------------------- the real card sender


def test_send_card_posts_an_image(static, temp_db, monkeypatch):
    async def no_icons(wanted):
        return {}

    monkeypatch.setattr(static, "icons", no_icons)
    tft = TFT(bot=None, api_key="k", static=static, client=FakeRiot())
    interaction = FakeInteraction(SAM)
    asyncio.run(tft._send_card(interaction, cards.build_ladder("Friends", [("Sam", None, "Sam#EUW")])))
    assert isinstance(interaction.last.file, discord.File) and not interaction.last.ephemeral
