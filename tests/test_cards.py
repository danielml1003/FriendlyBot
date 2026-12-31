import asyncio
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import discord
import pytest
from PIL import Image

from tft import cards
from tft.ddragon import FILES, StaticData
from tft.stats import Rank, participant

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def static(tmp_path):
    data = StaticData(cache_dir=tmp_path)
    files = {kind: json.loads((FIXTURES / "ddragon" / f"{name}.json").read_text()) for kind, name in FILES.items()}
    data.load("16.24.1", files)
    return data


def load(name):
    return json.loads((FIXTURES / name).read_text())


def ranked_games(match):
    return [participant(match, "puuid-sam")]


# ---------------------------------------------------------------- 6.1 card data and embeds


def test_last_game_card_from_ranked_fixture(static):
    card = cards.build_last_game("Sam#EUW", "EUW", load("match_ranked.json"), "puuid-sam", static)
    assert card.mode == "Ranked" and card.placement == 1 and not card.double_up and card.level == 9
    # 3-star Kennen first, then 2-stars by cost (Ahri 4, Garen 4, Bard 3, Ekko 3, Ezreal 2), then 1-stars
    assert [u.name for u in card.units] == [
        "Kennen", "Ahri", "Garen", "Bard", "Ekko", "Ezreal", "Aphelios", "Gwen", "Brand New Champ"]
    ahri = card.units[1]
    assert [i.name for i in ahri.items] == ["Jeweled Gauntlet", "Blue Buff", "Spear of Shojin"]
    # inactive traits are left out; unknown ones get a readable name
    assert [t.name for t in card.traits] == ["Heartsteel", "Arcanist", "Bodyguard", "Something New"]
    assert [a.name for a in card.augments] == ["Aim High", "Arcanist Circlet", "Choreographer Crown"]
    assert card.ended_at == datetime.fromtimestamp((1767100000000 + 2105300) / 1000, timezone.utc)


def test_last_game_double_up_shows_team_placement(static):
    card = cards.build_last_game("Sam#EUW", "EUW", load("match_doubleup.json"), "puuid-sam", static)
    assert card.double_up and card.mode == "Double Up" and card.placement == 2  # 3rd individually
    assert cards.last_game_embed(card).title == "Double Up · 2nd"


def test_last_game_for_player_not_in_match(static):
    assert cards.build_last_game("X#1", "EUW", load("match_ranked.json"), "someone-else", static) is None


def test_profile_card_and_embed(static):
    card = cards.build_profile("Sam#EUW", "EUW", Rank("DIAMOND", "II", 64), ranked_games(load("match_ranked.json")), static)
    assert card.stats.games == 1 and [t.name for t in card.top_traits] == ["Arcanist", "Bodyguard", "Heartsteel"]
    embed = cards.profile_embed(card)
    fields = {f.name: f.value for f in embed.fields}
    assert fields["Rank"] == "Diamond II 64 LP" and fields["Top 4"] == "100%" and fields["Avg place"] == "1.0"
    assert embed.footer.text == "Based on the last 1 ranked game"


def test_profile_unranked_without_games(static):
    card = cards.build_profile("New#EUW", "EUW", None, [], static)
    fields = {f.name: f.value for f in cards.profile_embed(card).fields}
    assert fields["Rank"] == "Unranked" and "No recent ranked games" in fields["Recent ranked games"]


def test_ladder_card_and_embed():
    players = [
        ("Jo", Rank("DIAMOND", "I", 80), "Jo#EUW"),
        ("Al", None, "Al#EUW"),
        ("Sam", Rank("MASTER", None, 120), "Sam#EUW"),
        ("Bo_b", Rank("DIAMOND", "I", 50), "Bob#EUW"),
    ]
    card = cards.build_ladder("Friends", players)
    assert [(r.position, r.name) for r in card.rows] == [(1, "Sam"), (2, "Jo"), (3, "Bo_b"), (4, "Al")]
    lines = cards.ladder_embed(card).description.splitlines()
    assert lines[0].startswith("🥇 **Sam**") and lines[2].startswith("🥉 **Bo\\_b**")
    assert lines[3] == "`#4` **Al** (Al#EUW) — Unranked"


# ---------------------------------------------------------------- 6.2 drawing


def png_size(data: bytes):
    image = Image.open(io.BytesIO(data))
    assert image.format == "PNG"
    return image.size


def test_render_all_cards_without_icons(static):
    last = cards.build_last_game("Sam#EUW", "EUW", load("match_ranked.json"), "puuid-sam", static)
    profile = cards.build_profile("Sam#EUW", "EUW", Rank("MASTER", None, 120), ranked_games(load("match_ranked.json")), static)
    empty_profile = cards.build_profile("New#EUW", "EUW", None, [], static)
    ladder = cards.build_ladder("Friends", [("Sam", Rank("GOLD", "II", 10), "Sam#EUW"), ("Jo", None, "Jo#EUW")])
    for data in (cards.render_last_game(last, {}), cards.render_profile(profile, {}),
                 cards.render_profile(empty_profile, {}), cards.render_ladder(ladder, {})):
        width, height = png_size(data)
        assert width == cards.WIDTH and height > 100


def test_render_with_icons_and_broken_icon(static):
    icon = io.BytesIO()
    Image.new("RGBA", (64, 64), (200, 50, 50, 255)).save(icon, format="PNG")
    last = cards.build_last_game("Sam#EUW", "EUW", load("match_ranked.json"), "puuid-sam", static)
    icons = {key: icon.getvalue() for key in cards.last_game_icons(last)}
    icons[("champion", "TFT19_Kennen")] = b"not a png"  # a damaged download just leaves the tile empty
    assert png_size(cards.render_last_game(last, icons))[0] == cards.WIDTH


def test_time_ago():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    ago = lambda **kw: cards._time_ago(now.replace(**kw) if kw else now, now)  # noqa: E731
    assert ago() == "just now"
    assert ago(hour=11) == "1 hour ago"
    assert ago(minute=0, hour=9) == "3 hours ago"
    assert cards._time_ago(datetime(2025, 12, 30, 12, tzinfo=timezone.utc), now) == "2 days ago"


# ---------------------------------------------------------------- 6.3 fallback to text


class NoIcons(StaticData):
    async def icons(self, wanted):
        return {}


def test_card_or_embed_returns_image(static, monkeypatch):
    monkeypatch.setattr(static, "icons", NoIcons.icons.__get__(static))
    card = cards.build_ladder("Friends", [("Sam", Rank("GOLD", "II", 10), "Sam#EUW")])
    result = asyncio.run(cards.card_or_embed(static, card))
    assert isinstance(result["file"], discord.File) and result["file"].filename == "tft-ladder.png"


def test_card_or_embed_falls_back_when_drawing_fails(static, monkeypatch):
    monkeypatch.setattr(static, "icons", NoIcons.icons.__get__(static))

    def broken(card, icons):
        raise OSError("font missing")

    monkeypatch.setitem(cards.KINDS, cards.LadderCard, (broken, cards.ladder_icons, cards.ladder_embed, "x.png"))
    card = cards.build_ladder("Friends", [("Sam", Rank("GOLD", "II", 10), "Sam#EUW")])
    result = asyncio.run(cards.card_or_embed(static, card))
    assert isinstance(result["embed"], discord.Embed) and "Sam" in result["embed"].description


def test_card_or_embed_falls_back_when_icons_unreachable(static):
    static.base_url = "http://127.0.0.1:9"
    card = cards.build_last_game("Sam#EUW", "EUW", load("match_ranked.json"), "puuid-sam", static)

    async def run():
        try:
            return await cards.card_or_embed(static, card)
        finally:
            await static.close()

    result = asyncio.run(run())
    assert isinstance(result["embed"], discord.Embed) and result["embed"].title == "Ranked · 1st"


def test_trait_style_names_follow_riot_numbering(static):
    """Riot's style: 1 bronze, 2 silver, 3 unique (1/1 trait), 4 gold, 5 prismatic (checked on real matches)."""
    card = cards.build_last_game("Sam#EUW", "EUW", load("match_ranked.json"), "puuid-sam", static)
    card.traits = [cards.TraitView("a", "Gold", 6, 4), cards.TraitView("b", "Solo", 1, 3),
                   cards.TraitView("c", "Silver", 4, 2), cards.TraitView("d", "Shiny", 9, 5)]
    traits = next(f.value for f in cards.last_game_embed(card).fields if f.name == "Traits")
    assert traits == "6 Gold (gold), 1 Solo, 4 Silver (silver), 9 Shiny (prismatic)"
    assert cards.STYLE_COLORS[4] != cards.STYLE_COLORS[5]
