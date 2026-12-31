"""Tiny SQLite storage for todos, study time, reminders and TFT. The data lives in bot.db next to this file."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).with_name("bot.db")


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id         INTEGER PRIMARY KEY,
                user_id    INTEGER NOT NULL,
                text       TEXT    NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS study_sessions (
                id       INTEGER PRIMARY KEY,
                user_id  INTEGER NOT NULL,
                guild_id INTEGER NOT NULL,
                minutes  INTEGER NOT NULL,
                ended_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id         INTEGER PRIMARY KEY,
                user_id    INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                due_at     INTEGER NOT NULL,
                text       TEXT    NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tft_links (
                discord_user_id INTEGER PRIMARY KEY,
                puuid           TEXT    NOT NULL UNIQUE,
                game_name       TEXT    NOT NULL,
                tag_line        TEXT    NOT NULL,
                region          TEXT    NOT NULL,
                linked_at       INTEGER NOT NULL,
                name_checked_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tft_ladder_members (
                guild_id        INTEGER NOT NULL,
                discord_user_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, discord_user_id)
            );
            CREATE TABLE IF NOT EXISTS tft_matches (
                match_id      TEXT    PRIMARY KEY,
                region        TEXT    NOT NULL,
                game_datetime INTEGER,
                queue_id      INTEGER,
                game_version  TEXT,
                data          TEXT    NOT NULL
            );
            """
        )


# ---------- todos ----------

def add_todo(user_id: int, text: str) -> None:
    with _conn() as c:
        c.execute("INSERT INTO todos (user_id, text, created_at) VALUES (?, ?, ?)", (user_id, text, int(time.time())))


def list_todos(user_id: int) -> list[str]:
    with _conn() as c:
        rows = c.execute("SELECT text FROM todos WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    return [r["text"] for r in rows]


def remove_todo(user_id: int, position: int) -> str | None:
    """Remove the todo at 1-based `position` in the user's list. Returns its text, or None if there's no such item."""
    with _conn() as c:
        rows = c.execute("SELECT id, text FROM todos WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
        if not 1 <= position <= len(rows):
            return None
        row = rows[position - 1]
        c.execute("DELETE FROM todos WHERE id = ?", (row["id"],))
        return row["text"]


def clear_todos(user_id: int) -> int:
    with _conn() as c:
        return c.execute("DELETE FROM todos WHERE user_id = ?", (user_id,)).rowcount


# ---------- study time ----------

def log_study(user_id: int, guild_id: int, minutes: int) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO study_sessions (user_id, guild_id, minutes, ended_at) VALUES (?, ?, ?, ?)",
            (user_id, guild_id, minutes, int(time.time())),
        )


def study_stats(user_id: int, guild_id: int) -> dict:
    week_ago = int(time.time()) - 7 * 86400
    with _conn() as c:
        row = c.execute(
            """
            SELECT COALESCE(SUM(minutes), 0) AS total,
                   COUNT(*) AS sessions,
                   COALESCE(SUM(CASE WHEN ended_at >= ? THEN minutes END), 0) AS week
            FROM study_sessions WHERE user_id = ? AND guild_id = ?
            """,
            (week_ago, user_id, guild_id),
        ).fetchone()
    return dict(row)


def leaderboard(guild_id: int, days: int = 7, limit: int = 10) -> list[tuple[int, int]]:
    since = int(time.time()) - days * 86400
    with _conn() as c:
        rows = c.execute(
            """
            SELECT user_id, SUM(minutes) AS minutes FROM study_sessions
            WHERE guild_id = ? AND ended_at >= ?
            GROUP BY user_id ORDER BY minutes DESC LIMIT ?
            """,
            (guild_id, since, limit),
        ).fetchall()
    return [(r["user_id"], r["minutes"]) for r in rows]


# ---------- reminders ----------

def add_reminder(user_id: int, channel_id: int, due_at: int, text: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO reminders (user_id, channel_id, due_at, text) VALUES (?, ?, ?, ?)",
            (user_id, channel_id, due_at, text),
        )


def due_reminders(now: int) -> list[sqlite3.Row]:
    with _conn() as c:
        return c.execute("SELECT * FROM reminders WHERE due_at <= ? ORDER BY due_at", (now,)).fetchall()


def delete_reminder(reminder_id: int) -> None:
    with _conn() as c:
        c.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))


# ---------- TFT ----------


class AccountTaken(Exception):
    """That Riot account is already linked by another Discord user."""


def tft_get_link(user_id: int) -> sqlite3.Row | None:
    with _conn() as c:
        return c.execute("SELECT * FROM tft_links WHERE discord_user_id = ?", (user_id,)).fetchone()


def tft_save_link(user_id: int, puuid: str, game_name: str, tag_line: str, region: str) -> None:
    """Link (or re-link) a Discord user to a Riot account. Raises AccountTaken if someone else has it."""
    now = int(time.time())
    with _conn() as c:
        owner = c.execute("SELECT discord_user_id FROM tft_links WHERE puuid = ?", (puuid,)).fetchone()
        if owner and owner["discord_user_id"] != user_id:
            raise AccountTaken(puuid)
        c.execute(
            """
            INSERT INTO tft_links (discord_user_id, puuid, game_name, tag_line, region, linked_at, name_checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (discord_user_id) DO UPDATE SET
                puuid = excluded.puuid, game_name = excluded.game_name, tag_line = excluded.tag_line,
                region = excluded.region, linked_at = excluded.linked_at, name_checked_at = excluded.name_checked_at
            """,
            (user_id, puuid, game_name, tag_line, region, now, now),
        )


def tft_update_name(user_id: int, game_name: str, tag_line: str) -> None:
    """Save the player's current Riot ID (or just note that we checked it)."""
    with _conn() as c:
        c.execute(
            "UPDATE tft_links SET game_name = ?, tag_line = ?, name_checked_at = ? WHERE discord_user_id = ?",
            (game_name, tag_line, int(time.time()), user_id),
        )


def tft_join_ladder(guild_id: int, user_id: int) -> None:
    with _conn() as c:
        c.execute("INSERT OR IGNORE INTO tft_ladder_members (guild_id, discord_user_id) VALUES (?, ?)", (guild_id, user_id))


def tft_unlink(user_id: int) -> bool:
    """Remove the user's link and every ladder spot. Returns False if they had no link."""
    with _conn() as c:
        removed = c.execute("DELETE FROM tft_links WHERE discord_user_id = ?", (user_id,)).rowcount
        c.execute("DELETE FROM tft_ladder_members WHERE discord_user_id = ?", (user_id,))
        return removed > 0


def tft_ladder_links(guild_id: int) -> list[sqlite3.Row]:
    """Linked accounts of everyone on this server's ladder."""
    with _conn() as c:
        return c.execute(
            """
            SELECT l.* FROM tft_ladder_members m
            JOIN tft_links l ON l.discord_user_id = m.discord_user_id
            WHERE m.guild_id = ?
            """,
            (guild_id,),
        ).fetchall()


def tft_get_match(match_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data FROM tft_matches WHERE match_id = ?", (match_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def tft_save_match(match_id: str, region: str, match: dict) -> None:
    info = match.get("info", {})
    with _conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO tft_matches (match_id, region, game_datetime, queue_id, game_version, data) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (match_id, region, info.get("game_datetime"), info.get("queueId", info.get("queue_id")),
             info.get("game_version"), json.dumps(match, separators=(",", ":"))),
        )
