import json
import sqlite3
import uuid
from datetime import datetime

from .config import settings


def now_iso():
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def get_connection():
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS profile (
            user_id TEXT PRIMARY KEY,
            profile_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS episodic_memory (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            text TEXT NOT NULL,
            summary TEXT,
            source TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS semantic_memory (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            text TEXT NOT NULL,
            source TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_episodic_user ON episodic_memory(user_id)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_semantic_user ON semantic_memory(user_id)"
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS episodic_memory_archive (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            text TEXT NOT NULL,
            summary TEXT,
            source TEXT,
            created_at TEXT NOT NULL,
            archived_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS semantic_memory_archive (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            text TEXT NOT NULL,
            source TEXT,
            created_at TEXT NOT NULL,
            archived_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS memory_summary (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            period TEXT NOT NULL,
            period_key TEXT NOT NULL,
            range_start TEXT NOT NULL,
            range_end TEXT NOT NULL,
            summary_text TEXT NOT NULL,
            created_at TEXT NOT NULL,
            episodic_count INTEGER NOT NULL,
            semantic_count INTEGER NOT NULL
        )
        """
    )

    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_summary_user ON memory_summary(user_id)"
    )
    cur.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_summary_user_period ON memory_summary(user_id, period_key)"
    )

    conn.commit()
    conn.close()


def ensure_user(user_id):
    conn = get_connection()
    cur = conn.cursor()
    now = now_iso()

    cur.execute(
        "INSERT OR IGNORE INTO users (user_id, created_at, updated_at) VALUES (?, ?, ?)",
        (user_id, now, now),
    )
    cur.execute("UPDATE users SET updated_at=? WHERE user_id=?", (now, user_id))

    conn.commit()
    conn.close()


def get_profile(user_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT profile_json FROM profile WHERE user_id=?", (user_id,))
    row = cur.fetchone()
    conn.close()

    if not row:
        return {}

    try:
        return json.loads(row["profile_json"])
    except json.JSONDecodeError:
        return {}


def upsert_profile(user_id, profile_dict):
    conn = get_connection()
    cur = conn.cursor()
    now = now_iso()
    profile_json = json.dumps(profile_dict, ensure_ascii=False)

    cur.execute(
        """
        INSERT INTO profile (user_id, profile_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            profile_json=excluded.profile_json,
            updated_at=excluded.updated_at
        """,
        (user_id, profile_json, now),
    )

    conn.commit()
    conn.close()


def insert_event(user_id, text, summary, source=None, created_at=None):
    conn = get_connection()
    cur = conn.cursor()
    event_id = uuid.uuid4().hex
    created_at = created_at or now_iso()

    cur.execute(
        """
        INSERT INTO episodic_memory (id, user_id, text, summary, source, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (event_id, user_id, text, summary, source, created_at),
    )

    conn.commit()
    conn.close()

    return event_id


def insert_semantic(user_id, text, source=None, created_at=None):
    conn = get_connection()
    cur = conn.cursor()
    semantic_id = uuid.uuid4().hex
    created_at = created_at or now_iso()

    cur.execute(
        """
        INSERT INTO semantic_memory (id, user_id, text, source, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (semantic_id, user_id, text, source, created_at),
    )

    conn.commit()
    conn.close()

    return semantic_id


def get_semantic_texts(user_id, limit=200):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT text FROM semantic_memory WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
        (user_id, limit),
    )
    rows = cur.fetchall()
    conn.close()
    return [row["text"] for row in rows]


def get_active_user_ids():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT DISTINCT user_id FROM episodic_memory
        UNION
        SELECT DISTINCT user_id FROM semantic_memory
        """
    )
    rows = cur.fetchall()
    conn.close()
    return [row["user_id"] for row in rows]


def get_memory_range(user_id, start_iso, end_iso, limit=None):
    conn = get_connection()
    cur = conn.cursor()

    episodic_sql = (
        "SELECT id, user_id, text, summary, source, created_at "
        "FROM episodic_memory WHERE user_id=? AND created_at>=? AND created_at<? "
        "ORDER BY created_at ASC"
    )
    semantic_sql = (
        "SELECT id, user_id, text, source, created_at "
        "FROM semantic_memory WHERE user_id=? AND created_at>=? AND created_at<? "
        "ORDER BY created_at ASC"
    )

    params = [user_id, start_iso, end_iso]
    if limit:
        episodic_sql += " LIMIT ?"
        semantic_sql += " LIMIT ?"
        params.append(limit)

    cur.execute(episodic_sql, params)
    episodic_rows = cur.fetchall()

    cur.execute(semantic_sql, params)
    semantic_rows = cur.fetchall()

    conn.close()
    return episodic_rows, semantic_rows


def insert_summary(
    user_id,
    period,
    period_key,
    range_start,
    range_end,
    summary_text,
    episodic_count,
    semantic_count,
):
    conn = get_connection()
    cur = conn.cursor()
    summary_id = uuid.uuid4().hex
    created_at = now_iso()

    cur.execute(
        """
        INSERT INTO memory_summary (
            id, user_id, period, period_key, range_start, range_end,
            summary_text, created_at, episodic_count, semantic_count
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            summary_id,
            user_id,
            period,
            period_key,
            range_start,
            range_end,
            summary_text,
            created_at,
            episodic_count,
            semantic_count,
        ),
    )

    conn.commit()
    conn.close()
    return summary_id


def summary_exists(user_id, period_key):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM memory_summary WHERE user_id=? AND period_key=? LIMIT 1",
        (user_id, period_key),
    )
    row = cur.fetchone()
    conn.close()
    return row is not None


def get_summaries(user_id, limit=4):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT period_key, range_start, range_end, summary_text, created_at
        FROM memory_summary
        WHERE user_id=?
        ORDER BY range_end DESC
        LIMIT ?
        """,
        (user_id, limit),
    )
    rows = cur.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def archive_memory_range(user_id, start_iso, end_iso):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT COUNT(*) as cnt FROM episodic_memory WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, start_iso, end_iso),
    )
    episodic_count = cur.fetchone()["cnt"]

    cur.execute(
        "SELECT COUNT(*) as cnt FROM semantic_memory WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, start_iso, end_iso),
    )
    semantic_count = cur.fetchone()["cnt"]

    archived_at = now_iso()

    cur.execute(
        """
        INSERT INTO episodic_memory_archive (
            id, user_id, text, summary, source, created_at, archived_at
        )
        SELECT id, user_id, text, summary, source, created_at, ?
        FROM episodic_memory
        WHERE user_id=? AND created_at>=? AND created_at<?
        """,
        (archived_at, user_id, start_iso, end_iso),
    )

    cur.execute(
        """
        INSERT INTO semantic_memory_archive (
            id, user_id, text, source, created_at, archived_at
        )
        SELECT id, user_id, text, source, created_at, ?
        FROM semantic_memory
        WHERE user_id=? AND created_at>=? AND created_at<?
        """,
        (archived_at, user_id, start_iso, end_iso),
    )

    cur.execute(
        "DELETE FROM episodic_memory WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, start_iso, end_iso),
    )
    cur.execute(
        "DELETE FROM semantic_memory WHERE user_id=? AND created_at>=? AND created_at<?",
        (user_id, start_iso, end_iso),
    )

    conn.commit()
    conn.close()

    return {"episodic": episodic_count, "semantic": semantic_count}


def get_user_counts(user_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) as cnt FROM users WHERE user_id=?", (user_id,))
    users_count = cur.fetchone()["cnt"]

    cur.execute(
        "SELECT COUNT(*) as cnt FROM episodic_memory WHERE user_id=?", (user_id,)
    )
    episodic_count = cur.fetchone()["cnt"]

    cur.execute(
        "SELECT COUNT(*) as cnt FROM semantic_memory WHERE user_id=?", (user_id,)
    )
    semantic_count = cur.fetchone()["cnt"]

    cur.execute("SELECT COUNT(*) as cnt FROM profile WHERE user_id=?", (user_id,))
    profile_count = cur.fetchone()["cnt"]

    conn.close()

    return {
        "users": users_count,
        "profile": profile_count,
        "episodic_memory": episodic_count,
        "semantic_memory": semantic_count,
    }


def delete_user_data(user_id):
    counts = get_user_counts(user_id)
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("DELETE FROM episodic_memory WHERE user_id=?", (user_id,))
    cur.execute("DELETE FROM semantic_memory WHERE user_id=?", (user_id,))
    cur.execute("DELETE FROM profile WHERE user_id=?", (user_id,))
    cur.execute("DELETE FROM users WHERE user_id=?", (user_id,))

    conn.commit()
    conn.close()

    return counts
