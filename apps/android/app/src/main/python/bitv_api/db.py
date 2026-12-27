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

CREATE TABLE IF NOT EXISTS seasons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tmdb_show_id INTEGER NOT NULL,
    season_number INTEGER NOT NULL,
    name TEXT,
    overview TEXT,
    poster_path TEXT,
    episode_count INTEGER,
    payload_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(tmdb_show_id, season_number)
);

CREATE TABLE IF NOT EXISTS file_matches (
    cache_key TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    matcher TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_cache (
    cache_key TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watch_progress (
    media_type TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    episode INTEGER NOT NULL,
    position_seconds REAL NOT NULL DEFAULT 0,
    duration_seconds REAL NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (media_type, tmdb_id, season, episode)
);

CREATE TABLE IF NOT EXISTS playback_bindings (
    media_type TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    episode INTEGER NOT NULL,
    parts_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (media_type, tmdb_id, season, episode)
);

CREATE TABLE IF NOT EXISTS subtitle_bindings (
    media_type TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    episode INTEGER NOT NULL,
    language TEXT NOT NULL,
    provider TEXT NOT NULL,
    subtitle_id TEXT NOT NULL,
    release_name TEXT,
    download_url TEXT,
    encoding TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (media_type, tmdb_id, season, episode, language)
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def upsert_title(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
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
            json.dumps(record.get("payload") or {}, ensure_ascii=False),
            _now(),
        ),
    )
    conn.commit()
    return get_title(conn, record["media_type"], record["tmdb_id"])  # type: ignore[return-value]


def row_to_title(row: sqlite3.Row) -> dict[str, Any]:
    payload = json.loads(row["payload_json"] or "{}")
    return {
        "id": row["id"],
        "media_type": row["media_type"],
        "tmdb_id": row["tmdb_id"],
        "imdb_id": row["imdb_id"],
        "title": row["title"],
        "original_title": row["original_title"],
        "year": row["year"],
        "overview": row["overview"],
        "poster_path": row["poster_path"],
        "backdrop_path": row["backdrop_path"],
        "vote_average": row["vote_average"],
        "payload": payload,
        "fetched_at": row["fetched_at"],
    }


def get_title(conn: sqlite3.Connection, media_type: str, tmdb_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM titles WHERE media_type = ? AND tmdb_id = ?",
        (media_type, tmdb_id),
    ).fetchone()
    return row_to_title(row) if row else None


def recent_titles(conn: sqlite3.Connection, limit: int = 18) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM titles ORDER BY fetched_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [row_to_title(row) for row in rows]


def upsert_season(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
    conn.execute(
        """
        INSERT INTO seasons (
            tmdb_show_id, season_number, name, overview, poster_path,
            episode_count, payload_json, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(tmdb_show_id, season_number) DO UPDATE SET
            name = excluded.name,
            overview = excluded.overview,
            poster_path = excluded.poster_path,
            episode_count = excluded.episode_count,
            payload_json = excluded.payload_json,
            fetched_at = excluded.fetched_at
        """,
        (
            record["tmdb_show_id"],
            record["season_number"],
            record.get("name"),
            record.get("overview"),
            record.get("poster_path"),
            record.get("episode_count"),
            json.dumps(record.get("payload") or {}, ensure_ascii=False),
            _now(),
        ),
    )
    conn.commit()
    return get_season(conn, record["tmdb_show_id"], record["season_number"])  # type: ignore[return-value]


def get_file_match(conn: sqlite3.Connection, cache_key: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT payload_json, matcher FROM file_matches WHERE cache_key = ?",
        (cache_key,),
    ).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload_json"] or "{}")
    payload["matcher"] = row["matcher"]
    return payload


def upsert_file_match(conn: sqlite3.Connection, cache_key: str, payload: dict[str, Any], matcher: str) -> None:
    conn.execute(
        """
        INSERT INTO file_matches (cache_key, payload_json, matcher, fetched_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            payload_json = excluded.payload_json,
            matcher = excluded.matcher,
            fetched_at = excluded.fetched_at
        """,
        (cache_key, json.dumps(payload, ensure_ascii=False), matcher, _now()),
    )
    conn.commit()


def source_cache_key(media_type: str, tmdb_id: int, season: int | None, episode: int | None) -> str:
    return f"{media_type}:{tmdb_id}:{season or 0}:{episode or 0}"


def get_source_cache(conn: sqlite3.Connection, cache_key: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT payload_json FROM source_cache WHERE cache_key = ?",
        (cache_key,),
    ).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload_json"] or "{}")
    if not payload.get("sources"):
        return None
    return payload


def upsert_source_cache(conn: sqlite3.Connection, cache_key: str, payload: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO source_cache (cache_key, payload_json, fetched_at)
        VALUES (?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            payload_json = excluded.payload_json,
            fetched_at = excluded.fetched_at
        """,
        (cache_key, json.dumps(payload, ensure_ascii=False), _now()),
    )
    conn.commit()


def list_recent_progress(conn: sqlite3.Connection, limit: int = 40) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT media_type, tmdb_id, season, episode, position_seconds, duration_seconds, completed, updated_at
        FROM watch_progress
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "media_type": row["media_type"],
            "tmdb_id": row["tmdb_id"],
            "season": row["season"],
            "episode": row["episode"],
            "position_seconds": row["position_seconds"],
            "duration_seconds": row["duration_seconds"],
            "completed": bool(row["completed"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def get_watch_progress(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int,
    episode: int,
) -> dict[str, Any] | None:
    for item in list_watch_progress(conn, media_type, tmdb_id):
        if int(item["season"]) == season and int(item["episode"]) == episode:
            return item
    return None


def list_watch_progress(conn: sqlite3.Connection, media_type: str, tmdb_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT media_type, tmdb_id, season, episode, position_seconds, duration_seconds, completed, updated_at
        FROM watch_progress
        WHERE media_type = ? AND tmdb_id = ?
        ORDER BY season, episode
        """,
        (media_type, tmdb_id),
    ).fetchall()
    return [
        {
            "media_type": row["media_type"],
            "tmdb_id": row["tmdb_id"],
            "season": row["season"],
            "episode": row["episode"],
            "position_seconds": row["position_seconds"],
            "duration_seconds": row["duration_seconds"],
            "completed": bool(row["completed"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def upsert_watch_progress(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
    duration = float(record.get("duration_seconds") or 0)
    position = float(record.get("position_seconds") or 0)
    completed = bool(record.get("completed")) or (duration > 0 and position / duration >= 0.9)
    conn.execute(
        """
        INSERT INTO watch_progress (
            media_type, tmdb_id, season, episode, position_seconds, duration_seconds, completed, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(media_type, tmdb_id, season, episode) DO UPDATE SET
            position_seconds = excluded.position_seconds,
            duration_seconds = excluded.duration_seconds,
            completed = MAX(watch_progress.completed, excluded.completed),
            updated_at = excluded.updated_at
        """,
        (
            record["media_type"],
            int(record["tmdb_id"]),
            int(record.get("season") or 0),
            int(record.get("episode") or 0),
            position,
            duration,
            1 if completed else 0,
            _now(),
        ),
    )
    conn.commit()
    items = list_watch_progress(conn, record["media_type"], int(record["tmdb_id"]))
    return next(
        item
        for item in items
        if item["season"] == int(record.get("season") or 0) and item["episode"] == int(record.get("episode") or 0)
    )


def get_playback_binding(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT media_type, tmdb_id, season, episode, parts_json, updated_at
        FROM playback_bindings
        WHERE media_type = ? AND tmdb_id = ? AND season = ? AND episode = ?
        """,
        (media_type, tmdb_id, season, episode),
    ).fetchone()
    if not row:
        return None
    parts = json.loads(row["parts_json"] or "[]")
    if not parts:
        return None
    return {
        "media_type": row["media_type"],
        "tmdb_id": row["tmdb_id"],
        "season": row["season"],
        "episode": row["episode"],
        "parts": parts,
        "updated_at": row["updated_at"],
    }


def upsert_playback_binding(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int,
    episode: int,
    parts: list[dict[str, Any]],
) -> dict[str, Any]:
    conn.execute(
        """
        INSERT INTO playback_bindings (media_type, tmdb_id, season, episode, parts_json, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(media_type, tmdb_id, season, episode) DO UPDATE SET
            parts_json = excluded.parts_json,
            updated_at = excluded.updated_at
        """,
        (media_type, tmdb_id, season, episode, json.dumps(parts, ensure_ascii=False), _now()),
    )
    conn.commit()
    saved = get_playback_binding(conn, media_type, tmdb_id, season, episode)
    if not saved:
        raise RuntimeError("Failed to save playback binding")
    return saved


def delete_playback_binding(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int = 0,
    episode: int = 0,
) -> None:
    conn.execute(
        """
        DELETE FROM playback_bindings
        WHERE media_type = ? AND tmdb_id = ? AND season = ? AND episode = ?
        """,
        (media_type, tmdb_id, season, episode),
    )
    conn.commit()


def get_subtitle_binding(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int,
    episode: int,
    language: str,
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT media_type, tmdb_id, season, episode, language, provider, subtitle_id,
               release_name, download_url, encoding, updated_at
        FROM subtitle_bindings
        WHERE media_type = ? AND tmdb_id = ? AND season = ? AND episode = ? AND language = ?
        """,
        (media_type, tmdb_id, season, episode, language),
    ).fetchone()
    if not row:
        return None
    return {
        "media_type": row["media_type"],
        "tmdb_id": row["tmdb_id"],
        "season": row["season"],
        "episode": row["episode"],
        "language": row["language"],
        "provider": row["provider"],
        "subtitle_id": row["subtitle_id"],
        "release_name": row["release_name"],
        "download_url": row["download_url"],
        "encoding": row["encoding"],
        "updated_at": row["updated_at"],
    }


def upsert_subtitle_binding(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
    conn.execute(
        """
        INSERT INTO subtitle_bindings (
            media_type, tmdb_id, season, episode, language, provider, subtitle_id,
            release_name, download_url, encoding, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(media_type, tmdb_id, season, episode, language) DO UPDATE SET
            provider = excluded.provider,
            subtitle_id = excluded.subtitle_id,
            release_name = excluded.release_name,
            download_url = excluded.download_url,
            encoding = excluded.encoding,
            updated_at = excluded.updated_at
        """,
        (
            record["media_type"],
            int(record["tmdb_id"]),
            int(record.get("season") or 0),
            int(record.get("episode") or 0),
            record["language"],
            record["provider"],
            str(record["subtitle_id"]),
            record.get("release_name"),
            record.get("download_url"),
            record.get("encoding"),
            _now(),
        ),
    )
    conn.commit()
    saved = get_subtitle_binding(
        conn,
        record["media_type"],
        int(record["tmdb_id"]),
        int(record.get("season") or 0),
        int(record.get("episode") or 0),
        record["language"],
    )
    if not saved:
        raise RuntimeError("Failed to save subtitle binding")
    return saved


def delete_subtitle_binding(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    season: int,
    episode: int,
    language: str,
) -> None:
    conn.execute(
        """
        DELETE FROM subtitle_bindings
        WHERE media_type = ? AND tmdb_id = ? AND season = ? AND episode = ? AND language = ?
        """,
        (media_type, tmdb_id, season, episode, language),
    )
    conn.commit()


def get_season(conn: sqlite3.Connection, tmdb_show_id: int, season_number: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM seasons WHERE tmdb_show_id = ? AND season_number = ?",
        (tmdb_show_id, season_number),
    ).fetchone()
    if not row:
        return None
    return {
        "tmdb_show_id": row["tmdb_show_id"],
        "season_number": row["season_number"],
        "name": row["name"],
        "overview": row["overview"],
        "poster_path": row["poster_path"],
        "episode_count": row["episode_count"],
        "payload": json.loads(row["payload_json"] or "{}"),
        "fetched_at": row["fetched_at"],
    }
