from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS titles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    media_type TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    imdb_id TEXT,
    title TEXT NOT NULL,
    original_title TEXT,
    year INTEGER,
    overview TEXT,
    poster_path TEXT,
    backdrop_path TEXT,
    vote_average REAL,
    payload_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(media_type, tmdb_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS titles_imdb_id_uq
    ON titles(imdb_id)
    WHERE imdb_id IS NOT NULL AND imdb_id != '';
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_title(conn: sqlite3.Connection, record: dict[str, Any]) -> int:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO titles (
            media_type, tmdb_id, imdb_id, title, original_title, year,
            overview, poster_path, backdrop_path, vote_average, payload_json, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(media_type, tmdb_id) DO UPDATE SET
            imdb_id = excluded.imdb_id,
            title = excluded.title,
            original_title = excluded.original_title,
            year = excluded.year,
            overview = excluded.overview,
            poster_path = excluded.poster_path,
            backdrop_path = excluded.backdrop_path,
            vote_average = excluded.vote_average,
            payload_json = excluded.payload_json,
            fetched_at = excluded.fetched_at
        """,
        (
            record["media_type"],
            record["tmdb_id"],
            record.get("imdb_id"),
            record["title"],
            record.get("original_title"),
            record.get("year"),
            record.get("overview"),
            record.get("poster_path"),
            record.get("backdrop_path"),
            record.get("vote_average"),
            json.dumps(record["payload"], ensure_ascii=False),
            now,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM titles WHERE media_type = ? AND tmdb_id = ?",
        (record["media_type"], record["tmdb_id"]),
    ).fetchone()
    return int(row["id"])


def get_title_by_tmdb(
    conn: sqlite3.Connection, media_type: str, tmdb_id: int
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM titles WHERE media_type = ? AND tmdb_id = ?",
        (media_type, tmdb_id),
    ).fetchone()


def count_titles(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM titles").fetchone()
    return int(row["n"])
