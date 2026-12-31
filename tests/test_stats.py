import json
from pathlib import Path

import pytest

from tft.stats import (
    Rank,
    RiotIdError,
    game_ended_ms,
    is_double_up,
    is_ranked,
    order_ladder,
    ordinal,
    parse_riot_id,
    participant,
    profile_stats,
    rank_from_entries,
    sort_units,
    team_placement,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


# ---------------------------------------------------------------- 2.2 Riot ID parsing


def test_parse_valid_riot_id():
    assert parse_riot_id("Sam#EUW") == ("Sam", "EUW")


def test_parse_trims_spaces_around_parts():
    assert parse_riot_id("  Sam Wise #  EUW ") == ("Sam Wise", "EUW")


@pytest.mark.parametrize("text", ["Sam", "Sam#", "Sam#EUW#1", ""])
def test_parse_rejects_missing_or_extra_tag(text):
    with pytest.raises(RiotIdError):
        parse_riot_id(text)


def test_parse_rejects_empty_name():
    with pytest.raises(RiotIdError, match="name"):
        parse_riot_id("  #EUW")


def test_missing_tag_message_has_example():
    with pytest.raises(RiotIdError, match="Sam#EUW"):
        parse_riot_id("Sam")


# ---------------------------------------------------------------- 2.3 rank ordering


def test_rank_label():
    assert Rank("DIAMOND", "II", 64).label == "Diamond II 64 LP"
    assert Rank("MASTER", None, 120).label == "Master 120 LP"


def test_rank_from_entries_picks_ranked_tft():
    rank = rank_from_entries(load("league_entries.json"))
    assert rank == Rank("DIAMOND", "II", 64)


def test_rank_from_entries_apex_has_no_division():
    rank = rank_from_entries([{"queueType": "RANKED_TFT", "tier": "CHALLENGER", "rank": "I", "leaguePoints": 900}])
    assert rank == Rank("CHALLENGER", None, 900)


def test_rank_from_entries_unranked():
    assert rank_from_entries([]) is None
    assert rank_from_entries([{"queueType": "RANKED_TFT_DOUBLE_UP", "tier": "GOLD", "rank": "I"}]) is None


def test_ladder_order_spec_scenario():
    players = [
        ("diamond50", Rank("DIAMOND", "I", 50)),
        ("unranked", None),
        ("master120", Rank("MASTER", None, 120)),
        ("diamond80", Rank("DIAMOND", "I", 80)),
    ]
    names = [name for _, name, _ in order_ladder(players)]
    assert names == ["master120", "diamond80", "diamond50", "unranked"]


def test_ladder_divisions_and_tiers():
    players = [("d4", Rank("DIAMOND", "IV", 99)), ("d1", Rank("DIAMOND", "I", 0)), ("e1", Rank("EMERALD", "I", 99))]
    assert [n for _, n, _ in order_ladder(players)] == ["d1", "d4", "e1"]


def test_ladder_equal_ranks_share_position():
    players = [
        ("bob", Rank("GOLD", "II", 40)),
        ("amy", Rank("GOLD", "II", 40)),
        ("cat", Rank("GOLD", "III", 10)),
        ("dan", None),
        ("eve", None),
    ]
    assert order_ladder(players) == [
        (1, "amy", Rank("GOLD", "II", 40)),
        (1, "bob", Rank("GOLD", "II", 40)),
        (3, "cat", Rank("GOLD", "III", 10)),
        (4, "dan", None),
        (4, "eve", None),
    ]


# ---------------------------------------------------------------- 2.4 profile stats


def games_with(placements, traits=None):
    return [{"placement": p, "traits": traits or []} for p in placements]


def test_profile_stats_spec_scenario():
    # 3 firsts, 11 top-4 finishes in total, placements adding up to 76
    placements = [1, 1, 1, 2, 2, 3, 3, 4, 4, 4, 4] + [5, 5, 5, 5, 5, 5, 5, 5, 7]
    assert len(placements) == 20 and sum(placements) == 76
    stats = profile_stats(games_with(placements))
    assert (stats.games, stats.firsts, stats.top4_rate, stats.avg_placement) == (20, 3, 55, 3.8)


def test_profile_stats_uses_at_most_20_games():
    stats = profile_stats(games_with([1] * 20 + [8] * 5))
    assert stats.games == 20 and stats.avg_placement == 1.0


def test_profile_stats_fewer_games():
    stats = profile_stats(games_with([2, 4, 6, 8, 1, 3, 5]))
    assert stats.games == 7 and stats.firsts == 1 and stats.top4_rate == 57 and stats.avg_placement == 4.1


def test_profile_stats_rounds_half_up():
    # average 34 / 8 = 4.25 -> 4.3 ; top-4 rate 1/8 = 12.5% -> 13%
    stats = profile_stats(games_with([1, 5, 5, 5, 5, 5, 7, 1]))
    assert stats.avg_placement == 4.3
    stats = profile_stats(games_with([1, 5, 5, 5, 5, 5, 5, 5]))
    assert stats.top4_rate == 13


def test_profile_stats_no_games():
    assert profile_stats([]) is None


def test_profile_top_traits_only_active_and_most_played():
    a = {"name": "A", "style": 1}
    b = {"name": "B", "style": 2}
    c = {"name": "C", "style": 1}
    d = {"name": "D", "style": 3}
    inactive = {"name": "Z", "style": 0}
    games = [
        {"placement": 1, "traits": [a, b, inactive]},
        {"placement": 2, "traits": [a, c, inactive]},
        {"placement": 3, "traits": [a, b, d, inactive]},
    ]
    assert profile_stats(games).top_traits == ["A", "B", "C"]


def test_profile_from_fixture_match():
    match = load("match_ranked.json")
    sam = participant(match, "puuid-sam")
    stats = profile_stats([sam])
    assert stats.firsts == 1 and "TFT19_EDM" not in stats.top_traits  # EDM was inactive (style 0)


# ---------------------------------------------------------------- 2.5 unit order and Double Up


def test_unit_order_spec_scenario():
    costs = {"one": 1, "four": 4, "two": 2}
    units = [
        {"character_id": "two", "tier": 2},
        {"character_id": "one", "tier": 3},
        {"character_id": "four", "tier": 2},
    ]
    assert [u["character_id"] for u in sort_units(units, costs.get)] == ["one", "four", "two"]


def test_unit_order_unknown_cost_goes_last_within_star_level():
    units = [{"character_id": "mystery", "tier": 2}, {"character_id": "known", "tier": 2}]
    assert [u["character_id"] for u in sort_units(units, {"known": 3}.get)] == ["known", "mystery"]


@pytest.mark.parametrize("individual,team", [(1, 1), (2, 1), (3, 2), (4, 2), (7, 4), (8, 4)])
def test_double_up_team_placement(individual, team):
    assert team_placement(individual) == team


def test_detects_modes_from_fixtures():
    ranked, double_up = load("match_ranked.json"), load("match_doubleup.json")
    assert is_ranked(ranked) and not is_double_up(ranked)
    assert is_double_up(double_up) and not is_ranked(double_up)


def test_double_up_detected_from_partner_group_alone():
    match = {"info": {"queueId": 9999, "participants": [{"partner_group_id": 1}]}}
    assert is_double_up(match)


def test_game_end_time_uses_later_timestamp():
    match = {"info": {"game_datetime": 1_000_000, "gameCreation": 1_000_000, "game_length": 2000}}
    assert game_ended_ms(match) == 1_000_000 + 2_000_000
    assert game_ended_ms({"info": {"game_datetime": 5}}) == 5


@pytest.mark.parametrize("n,text", [(1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (8, "8th"), (11, "11th"), (21, "21st")])
def test_ordinal(n, text):
    assert ordinal(n) == text
