"""
oizysAE — Database Layer v1.3.0
Turso (libsql) di cloud — SQLite stdlib sebagai fallback lokal.

Env vars (set di HuggingFace / dashboard lainnya):
    TURSO_DATABASE_URL  — libsql://your-db.turso.io
    TURSO_AUTH_TOKEN    — token dari Turso dashboard
Kalau kedua var tidak ada → fallback ke SQLite lokal (local dev).
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Optional

# ── DETECT MODE ───────────────────────────────────────────────────
TURSO_URL   = os.getenv("TURSO_DATABASE_URL", "")
TURSO_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "")
USE_TURSO   = bool(TURSO_URL and TURSO_TOKEN)

# Detect cloud — tambah SPACE_ID untuk HuggingFace Spaces
_IS_CLOUD = any(os.getenv(v) for v in [
    "KOYEB_APP_NAME",       # Koyeb
    "RENDER",               # Render
    "RAILWAY_ENVIRONMENT",  # Railway
    "FLY_APP_NAME",         # Fly.io
    "SPACE_ID",             # HuggingFace Spaces ← fix bug kritis
])

# /tmp selalu writable di semua cloud platform termasuk HuggingFace
DB_PATH = Path("/tmp" if _IS_CLOUD else str(Path(__file__).parent)) / "oizysAE.db"


# ── CONNECTION ────────────────────────────────────────────────────

def _sqlite_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ── UNIFIED DB CONTEXT ────────────────────────────────────────────

class _DB:
    """Context manager yang menyatukan Turso dan SQLite."""

    def __enter__(self):
        if USE_TURSO:
            import libsql_client  # type: ignore
            self._client = libsql_client.create_client_sync(
                url=TURSO_URL, auth_token=TURSO_TOKEN
            )
            self._mode = "turso"
        else:
            self._client = _sqlite_conn()
            self._mode = "sqlite"
        return self

    def __exit__(self, *_):
        try:
            self._client.close()
        except Exception:
            pass

    def execute(self, sql: str, params: tuple = ()):
        if self._mode == "turso":
            result = self._client.execute(sql, list(params))
            return _TursoResult(result)
        else:
            cur = self._client.execute(sql, params)
            self._client.commit()
            return _SQLiteResult(cur)

    def executescript(self, sql: str):
        if self._mode == "turso":
            for stmt in sql.split(";"):
                stmt = stmt.strip()
                if stmt:
                    self._client.execute(stmt)
        else:
            self._client.executescript(sql)
            self._client.commit()


class _SQLiteResult:
    """Wrapper sqlite3.Cursor supaya interface sama dengan _TursoResult."""

    def __init__(self, cur: sqlite3.Cursor):
        self._cur = cur
        self.lastrowid = cur.lastrowid

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        return dict(row)

    def fetchall(self):
        return [dict(r) for r in self._cur.fetchall()]


class _TursoResult:
    """Adapter agar result Turso terasa seperti sqlite3.Cursor."""

    def __init__(self, result):
        self._result = result
        self.lastrowid = getattr(result, "last_insert_rowid", None)

    def fetchone(self):
        rows = self._result.rows
        if not rows:
            return None
        cols = [c.name for c in self._result.columns]
        return dict(zip(cols, rows[0]))

    def fetchall(self):
        cols = [c.name for c in self._result.columns]
        return [dict(zip(cols, row)) for row in self._result.rows]


# ── INIT DB ───────────────────────────────────────────────────────

def init_db():
    with _DB() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id         TEXT PRIMARY KEY,
                model      TEXT NOT NULL,
                label      TEXT,
                created_at INTEGER DEFAULT (strftime('%s','now'))
            );

            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                mode       TEXT DEFAULT 'generate',
                language   TEXT DEFAULT '',
                created_at INTEGER DEFAULT (strftime('%s','now'))
            );

            CREATE TABLE IF NOT EXISTS prompt_embeddings (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id       TEXT NOT NULL,
                prompt_hash      TEXT NOT NULL,
                prompt           TEXT NOT NULL,
                response_summary TEXT NOT NULL DEFAULT '',
                patterns_used    TEXT NOT NULL DEFAULT '[]',
                embedding        TEXT NOT NULL DEFAULT '[]',
                created_at       INTEGER DEFAULT (strftime('%s','now'))
            );

            CREATE INDEX IF NOT EXISTS idx_messages_session
                ON messages(session_id);
            CREATE INDEX IF NOT EXISTS idx_embeddings_session
                ON prompt_embeddings(session_id);
            CREATE INDEX IF NOT EXISTS idx_embeddings_hash
                ON prompt_embeddings(prompt_hash);
            CREATE INDEX IF NOT EXISTS idx_embeddings_created
                ON prompt_embeddings(created_at);
            CREATE INDEX IF NOT EXISTS idx_sessions_created
                ON sessions(created_at)
        """)
    mode = "Turso" if USE_TURSO else f"SQLite → {DB_PATH}"
    print(f"[DB] Initialized → {mode}")


# ── SESSIONS ──────────────────────────────────────────────────────

def create_session(session_id: str, model: str, label: Optional[str] = None) -> dict:
    with _DB() as db:
        db.execute(
            "INSERT OR IGNORE INTO sessions (id, model, label) VALUES (?, ?, ?)",
            (session_id, model, label),
        )
    return get_session(session_id)


def get_session(session_id: str) -> dict:
    with _DB() as db:
        row = db.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return row if row else {}


def get_sessions(limit: int = 50) -> list[dict]:
    with _DB() as db:
        rows = db.execute(
            "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return rows


def delete_session(session_id: str):
    with _DB() as db:
        db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


# ── MESSAGES ──────────────────────────────────────────────────────

def save_message(session_id: str, role: str, content: str,
                 mode: str = "generate", language: str = "") -> int:
    with _DB() as db:
        result = db.execute(
            "INSERT INTO messages (session_id, role, content, mode, language) VALUES (?,?,?,?,?)",
            (session_id, role, content, mode, language),
        )
    return result.lastrowid or 0


def get_messages(session_id: str, limit: int = 20) -> list[dict]:
    with _DB() as db:
        rows = db.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return rows


# ── EMBEDDINGS ────────────────────────────────────────────────────

def save_embedding(
    session_id:       str,
    prompt_hash:      str,
    prompt_text:      str,
    embedding:        list[float],
    response_summary: str = "",
    patterns_used:    list[str] | None = None,
) -> None:
    with _DB() as db:
        db.execute(
            """INSERT INTO prompt_embeddings
               (session_id, prompt_hash, prompt, response_summary, patterns_used, embedding)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                prompt_hash,
                prompt_text,
                response_summary,
                json.dumps(patterns_used or []),
                json.dumps(embedding),
            ),
        )


def get_all_embeddings(session_id: str) -> list[dict]:
    with _DB() as db:
        rows = db.execute(
            """SELECT prompt_hash, prompt, embedding, response_summary, patterns_used
               FROM prompt_embeddings
               WHERE session_id = ?
               ORDER BY created_at DESC""",
            (session_id,),
        ).fetchall()
    return [
        {
            **r,
            "embedding":     json.loads(r["embedding"]),
            "patterns_used": json.loads(r.get("patterns_used") or "[]"),
        }
        for r in rows
    ]


def get_global_embeddings(limit: int = 200) -> list[dict]:
    with _DB() as db:
        rows = db.execute(
            """SELECT prompt_hash, prompt, embedding, response_summary, patterns_used
               FROM prompt_embeddings
               ORDER BY created_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return [
        {
            **r,
            "embedding":     json.loads(r["embedding"]),
            "patterns_used": json.loads(r.get("patterns_used") or "[]"),
        }
        for r in rows
    ]
