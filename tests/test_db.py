import json
import sqlite3
from pathlib import Path

import pytest

import db

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "bot.db")
    db.init()
    return tmp_path / "bot.db"


# ---------------------------------------------------------------- 4.1 tables on an existing database


def test_init_adds_tft_tables_and_keeps_existing_data(tmp_path, monkeypatch):
    path = tmp_path / "bot.db"
    # A bot.db from before this change: only the old tables, with a to-do in it.
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE todos (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, text TEXT NOT NULL,
                            created_at INTEGER NOT NULL);
        INSERT INTO todos (user_id, text, created_at) VALUES (1, 'math homework', 0);
        """
    )
    old.commit()
    old.close()

    monkeypatch.setattr(db, "DB_PATH", path)
    db.init()

    assert db.list_todos(1) == ["math homework"]
    tables = {r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"tft_links", "tft_ladder_members", "tft_matches"} <= tables


# ---------------------------------------------------------------- 4.2 link helpers (tft-accounts scenarios)


def test_successful_link(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    link = db.tft_get_link(1)
    assert (link["puuid"], link["game_name"], link["tag_line"], link["region"]) == ("puuid-sam", "Sam", "EUW", "EUW")


def test_switching_accounts_replaces_link(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_save_link(1, "puuid-alt", "SamAlt", "EUW", "EUW")
    assert db.tft_get_link(1)["puuid"] == "puuid-alt"
    # the old account is free again for someone else
    db.tft_save_link(2, "puuid-sam", "Sam", "EUW", "EUW")


def test_relinking_same_account_is_fine(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    assert db.tft_get_link(1)["puuid"] == "puuid-sam"


def test_account_taken_by_someone_else(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_save_link(2, "puuid-jo", "Jo", "EUW", "EUW")
    with pytest.raises(db.AccountTaken):
        db.tft_save_link(2, "puuid-sam", "Sam", "EUW", "EUW")
    assert db.tft_get_link(1)["puuid"] == "puuid-sam"
    assert db.tft_get_link(2)["puuid"] == "puuid-jo"  # nothing changed


def test_ladder_membership_per_server(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_join_ladder(100, 1)
    db.tft_join_ladder(200, 1)
    db.tft_join_ladder(100, 1)  # joining twice is harmless
    assert [r["discord_user_id"] for r in db.tft_ladder_links(100)] == [1]
    assert [r["discord_user_id"] for r in db.tft_ladder_links(200)] == [1]


def test_linking_in_dms_joins_no_ladder(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")  # the command skips tft_join_ladder in DMs
    assert db.tft_ladder_links(100) == []


def test_switching_accounts_keeps_ladder_spots(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_join_ladder(100, 1)
    db.tft_save_link(1, "puuid-alt", "SamAlt", "EUW", "EUW")
    assert [r["puuid"] for r in db.tft_ladder_links(100)] == ["puuid-alt"]


def test_unlink_removes_link_and_all_ladder_spots(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_join_ladder(100, 1)
    db.tft_join_ladder(200, 1)
    assert db.tft_unlink(1) is True
    assert db.tft_get_link(1) is None
    assert db.tft_ladder_links(100) == [] and db.tft_ladder_links(200) == []


def test_unlink_with_nothing_linked(fresh_db):
    assert db.tft_unlink(1) is False


def test_name_change_keeps_link(fresh_db):
    db.tft_save_link(1, "puuid-sam", "Sam", "EUW", "EUW")
    db.tft_update_name(1, "Samwise", "EUW")
    link = db.tft_get_link(1)
    assert (link["puuid"], link["game_name"]) == ("puuid-sam", "Samwise")


# ---------------------------------------------------------------- stored matches


def test_match_round_trip(fresh_db):
    match = json.loads((FIXTURES / "match_ranked.json").read_text())
    assert db.tft_get_match("EUW1_7000000001") is None
    db.tft_save_match("EUW1_7000000001", "EUW", match)
    db.tft_save_match("EUW1_7000000001", "EUW", match)  # saving again is ignored
    assert db.tft_get_match("EUW1_7000000001") == match
