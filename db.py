"""Tiny SQLite storage for todos, study time and reminders. The data lives in bot.db next to this file."""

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
