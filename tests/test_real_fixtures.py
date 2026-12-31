"""Checks against real Riot responses (anonymized), saved from a live EUW check in December 2026.

These catch differences between Riot's real data and the documented format the other tests use.
"""

import io
import json

from PIL import Image

from tft import cards
from tft.stats import (
    game_ended_ms,
    is_double_up,
    is_ranked,
    participant,
    profile_stats,
    rank_from_entries,
    sort_units,
    team_placement,
)

from conftest import FIXTURES


def load_real(name):
    with open(FIXTURES / name) as f:
        return json.load(f)


def everyone(match):
    return match["info"]["participants"]


def test_fixtures_load_and_have_eight_players():
    for name in ["real_match_ranked.json", "real_match_doubleup.json"]:
        match = load_real(name)
        assert len(everyone(match)) == 8
        assert sorted(p["placement"] for p in everyone(match)) == list(range(1, 9))


def test_modes_detected():
    ranked, double_up = load_real("real_match_ranked.json"), load_real("real_match_doubleup.json")
    assert is_ranked(ranked) and not is_double_up(ranked)
    assert is_double_up(double_up) and not is_ranked(double_up)


def test_end_time_is_after_the_game_started():
    info = load_real("real_match_ranked.json")["info"]
    assert game_ended_ms({"info": info}) >= info["gameCreation"] + info["game_length"] * 1000 - 5000


def test_every_id_in_real_games_has_a_name_and_icon(static):
    for name in ["real_match_ranked.json", "real_match_doubleup.json"]:
        for p in everyone(load_real(name)):
            ids = [("champion", u["character_id"]) for u in p["units"]]
            ids += [("item", i) for u in p["units"] for i in u["itemNames"]]
            ids += [("trait", t["name"]) for t in p["traits"]]
            for kind, raw in ids:
                assert static.lookup(kind, raw) is not None, (kind, raw)
                assert static.icon_path(kind, raw) is not None, (kind, raw)
            for u in p["units"]:
                assert static.cost(u["character_id"]) in {1, 2, 3, 4, 5, 7}, u["character_id"]


def test_double_up_teammates_hold_neighbouring_placements():
    """Confirms the design's assumption that team placement is ceil(individual / 2)."""
    teams = {}
    for p in everyone(load_real("real_match_doubleup.json")):
        teams.setdefault(p["partner_group_id"], set()).add(team_placement(p["placement"]))
    assert len(teams) == 4 and all(len(places) == 1 for places in teams.values())
    assert sorted(next(iter(places)) for places in teams.values()) == [1, 2, 3, 4]


def test_trait_styles_match_riot_numbering():
    for name in ["real_match_ranked.json", "real_match_doubleup.json"]:
        for p in everyone(load_real(name)):
            for t in p["traits"]:
                if t["style"] == 3:  # unique: a one-champion trait
                    assert (t["tier_current"], t["tier_total"]) == (1, 1)


def test_cards_from_every_player_in_real_games(static):
    for name in ["real_match_ranked.json", "real_match_doubleup.json"]:
        match = load_real(name)
        for p in everyone(match):
            card = cards.build_last_game(p["riotIdGameName"] + "#EUW", "EUW", match, p["puuid"], static)
            assert card.placement == (team_placement(p["placement"]) if is_double_up(match) else p["placement"])
            assert [u.id for u in card.units] == [u["character_id"] for u in sort_units(p["units"], static.cost)]
            order = [(u.stars, u.cost) for u in card.units]
            assert order == sorted(order, reverse=True)
            assert all(t.style > 0 for t in card.traits)
            assert card.augments == []  # Riot's match data has no augments
    png = cards.render_last_game(card, {})
    assert Image.open(io.BytesIO(png)).format == "PNG"


def test_profile_stats_from_real_participants():
    match = load_real("real_match_ranked.json")
    stats = profile_stats([participant(match, f"puuid-player{n}") for n in range(1, 9)])
    assert (stats.games, stats.firsts, stats.top4_rate, stats.avg_placement) == (8, 1, 50, 4.5)
    assert len(stats.top_traits) == 3


def test_real_league_entry():
    rank = rank_from_entries(load_real("real_league_entries.json"))
    assert rank.tier == "CHALLENGER" and rank.division is None and rank.lp > 0
