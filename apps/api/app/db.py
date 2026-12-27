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

CREATE TABLE IF NOT EXISTS channel_map_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    sources TEXT NOT NULL DEFAULT '',
    interval_hours INTEGER NOT NULL DEFAULT 6
);

CREATE TABLE IF NOT EXISTS channel_maps (
    source_ref TEXT PRIMARY KEY,
    peer_id INTEGER,
    title TEXT,
    status TEXT NOT NULL DEFAULT 'idle',
    scan_cursor INTEGER NOT NULL DEFAULT 0,
    last_message_id INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    mapped_count INTEGER NOT NULL DEFAULT 0,
    last_full_at TEXT,
    last_update_at TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS channel_files (
    peer_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    source_ref TEXT NOT NULL,
    document_id INTEGER,
    file_name TEXT,
    caption TEXT,
    mime_type TEXT,
    size_bytes INTEGER,
    duration INTEGER,
    width INTEGER,
    height INTEGER,
    message_date TEXT,
    parsed_title TEXT,
    episode_name TEXT,
    year INTEGER,
    season INTEGER,
    episode INTEGER,
    quality TEXT,
    kind TEXT,
    media_type TEXT,
    tmdb_id INTEGER,
    tmdb_title TEXT,
    belongs INTEGER NOT NULL DEFAULT 0,
    matcher TEXT,
    mapped_at TEXT,
    PRIMARY KEY (peer_id, message_id)
);

CREATE INDEX IF NOT EXISTS channel_files_lookup
    ON channel_files (media_type, tmdb_id, season, episode, belongs);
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


def get_channel_map_config(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT sources, interval_hours FROM channel_map_config WHERE id = 1").fetchone()
    if not row:
        return {"sources": [], "interval_hours": 6}
    sources = [part.strip() for part in str(row["sources"] or "").split(",") if part.strip()]
    return {"sources": sources, "interval_hours": int(row["interval_hours"] or 0)}


def save_channel_map_config(conn: sqlite3.Connection, sources: list[str], interval_hours: int) -> dict[str, Any]:
    cleaned = []
    seen: set[str] = set()
    for item in sources:
        value = str(item or "").strip()
        if value and value not in seen:
            seen.add(value)
            cleaned.append(value)
    hours = max(0, int(interval_hours))
    conn.execute(
        """
        INSERT INTO channel_map_config (id, sources, interval_hours)
        VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET sources = excluded.sources, interval_hours = excluded.interval_hours
        """,
        (",".join(cleaned), hours),
    )
    conn.commit()
    return {"sources": cleaned, "interval_hours": hours}


def list_channel_maps(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM channel_maps ORDER BY title, source_ref").fetchall()
    return [dict(row) for row in rows]


def upsert_channel_map(conn: sqlite3.Connection, record: dict[str, Any]) -> None:
    current = conn.execute("SELECT * FROM channel_maps WHERE source_ref = ?", (record["source_ref"],)).fetchone()
    merged = dict(current) if current else {}
    merged.update(record)
    conn.execute(
        """
        INSERT INTO channel_maps (
            source_ref, peer_id, title, status, scan_cursor, last_message_id,
            file_count, mapped_count, last_full_at, last_update_at, error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_ref) DO UPDATE SET
            peer_id = excluded.peer_id,
            title = excluded.title,
            status = excluded.status,
            scan_cursor = excluded.scan_cursor,
            last_message_id = excluded.last_message_id,
            file_count = excluded.file_count,
            mapped_count = excluded.mapped_count,
            last_full_at = excluded.last_full_at,
            last_update_at = excluded.last_update_at,
            error = excluded.error
        """,
        (
            merged["source_ref"],
            merged.get("peer_id"),
            merged.get("title"),
            merged.get("status") or "idle",
            int(merged.get("scan_cursor") or 0),
            int(merged.get("last_message_id") or 0),
            int(merged.get("file_count") or 0),
            int(merged.get("mapped_count") or 0),
            merged.get("last_full_at"),
            merged.get("last_update_at"),
            merged.get("error"),
        ),
    )
    conn.commit()


def upsert_channel_file(conn: sqlite3.Connection, record: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO channel_files (
            peer_id, message_id, source_ref, document_id, file_name, caption, mime_type,
            size_bytes, duration, width, height, message_date, parsed_title, episode_name,
            year, season, episode, quality, kind, media_type, tmdb_id, tmdb_title,
            belongs, matcher, mapped_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(peer_id, message_id) DO UPDATE SET
            source_ref = excluded.source_ref,
            document_id = excluded.document_id,
            file_name = excluded.file_name,
            caption = excluded.caption,
            mime_type = excluded.mime_type,
            size_bytes = excluded.size_bytes,
            duration = excluded.duration,
            width = excluded.width,
            height = excluded.height,
            message_date = excluded.message_date,
            parsed_title = COALESCE(excluded.parsed_title, channel_files.parsed_title),
            episode_name = COALESCE(excluded.episode_name, channel_files.episode_name),
            year = COALESCE(excluded.year, channel_files.year),
            season = COALESCE(excluded.season, channel_files.season),
            episode = COALESCE(excluded.episode, channel_files.episode),
            quality = COALESCE(excluded.quality, channel_files.quality),
            kind = COALESCE(excluded.kind, channel_files.kind),
            media_type = COALESCE(excluded.media_type, channel_files.media_type),
            tmdb_id = COALESCE(excluded.tmdb_id, channel_files.tmdb_id),
            tmdb_title = COALESCE(excluded.tmdb_title, channel_files.tmdb_title),
            belongs = CASE WHEN excluded.mapped_at IS NULL THEN channel_files.belongs ELSE excluded.belongs END,
            matcher = COALESCE(excluded.matcher, channel_files.matcher),
            mapped_at = COALESCE(excluded.mapped_at, channel_files.mapped_at)
        """,
        (
            int(record["peer_id"]),
            int(record["message_id"]),
            record["source_ref"],
            record.get("document_id"),
            record.get("file_name"),
            record.get("caption"),
            record.get("mime_type"),
            record.get("size_bytes"),
            record.get("duration"),
            record.get("width"),
            record.get("height"),
            record.get("message_date"),
            record.get("parsed_title"),
            record.get("episode_name"),
            record.get("year"),
            record.get("season"),
            record.get("episode"),
            record.get("quality"),
            record.get("kind"),
            record.get("media_type"),
            record.get("tmdb_id"),
            record.get("tmdb_title"),
            1 if record.get("belongs") else 0,
            record.get("matcher"),
            record.get("mapped_at"),
        ),
    )
    conn.commit()


def list_unmapped_channel_files(conn: sqlite3.Connection, peer_id: int, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM channel_files
        WHERE peer_id = ? AND mapped_at IS NULL
        ORDER BY message_id DESC
        LIMIT ?
        """,
        (peer_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def count_channel_files(conn: sqlite3.Connection, peer_id: int) -> tuple[int, int]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS file_count,
               SUM(CASE WHEN belongs = 1 THEN 1 ELSE 0 END) AS mapped_count
        FROM channel_files WHERE peer_id = ?
        """,
        (peer_id,),
    ).fetchone()
    return int(row["file_count"] or 0), int(row["mapped_count"] or 0)


def lookup_channel_files(
    conn: sqlite3.Connection,
    media_type: str,
    tmdb_id: int,
    peer_ids: list[int],
    season: int | None = None,
    episode: int | None = None,
) -> list[dict[str, Any]]:
    if not peer_ids:
        return []
    placeholders = ",".join("?" for _ in peer_ids)
    sql = f"""
        SELECT * FROM channel_files
        WHERE belongs = 1 AND media_type = ? AND tmdb_id = ? AND peer_id IN ({placeholders})
    """
    params: list[Any] = [media_type, tmdb_id, *peer_ids]
    if season is not None:
        sql += " AND (season = ? OR kind = 'extra')"
        params.append(season)
    if episode is not None:
        sql += " AND episode = ?"
        params.append(episode)
    rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def delete_missing_channel_files(conn: sqlite3.Connection, peer_id: int, seen_ids: set[int]) -> None:
    rows = conn.execute("SELECT message_id FROM channel_files WHERE peer_id = ?", (peer_id,)).fetchall()
    stale = [int(row["message_id"]) for row in rows if int(row["message_id"]) not in seen_ids]
    for message_id in stale:
        conn.execute("DELETE FROM channel_files WHERE peer_id = ? AND message_id = ?", (peer_id, message_id))
    conn.commit()


def clear_source_cache(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM source_cache")
    conn.commit()


def channel_map_counts(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS file_count,
               SUM(CASE WHEN belongs = 1 THEN 1 ELSE 0 END) AS mapped_count,
               SUM(CASE WHEN mapped_at IS NOT NULL AND belongs = 0 THEN 1 ELSE 0 END) AS rejected_count,
               SUM(CASE WHEN mapped_at IS NULL THEN 1 ELSE 0 END) AS pending_count
        FROM channel_files
        """
    ).fetchone()
    return {
        "file_count": int(row["file_count"] or 0),
        "mapped_count": int(row["mapped_count"] or 0),
        "rejected_count": int(row["rejected_count"] or 0),
        "pending_count": int(row["pending_count"] or 0),
    }


def list_channel_map_files(
    conn: sqlite3.Connection,
    query: str = "",
    status: str = "all",
    limit: int = 40,
    offset: int = 0,
) -> dict[str, Any]:
    clauses = ["1 = 1"]
    params: list[Any] = []
    if status == "mapped":
        clauses.append("belongs = 1")
    elif status == "rejected":
        clauses.append("mapped_at IS NOT NULL AND belongs = 0")
    elif status == "pending":
        clauses.append("mapped_at IS NULL")
    needle = (query or "").strip()
    if needle:
        clauses.append("(file_name LIKE ? OR caption LIKE ? OR tmdb_title LIKE ? OR parsed_title LIKE ? OR episode_name LIKE ?)")
        like = f"%{needle}%"
        params.extend([like, like, like, like, like])
    where = " AND ".join(clauses)
    total = conn.execute(f"SELECT COUNT(*) AS n FROM channel_files WHERE {where}", params).fetchone()["n"]
    rows = conn.execute(
        f"""
        SELECT peer_id, message_id, file_name, caption, parsed_title, episode_name, year,
               season, episode, quality, kind, media_type, tmdb_id, tmdb_title, belongs,
               matcher, mapped_at, size_bytes, duration
        FROM channel_files
        WHERE {where}
        ORDER BY belongs DESC, tmdb_title, season, episode, message_id DESC
        LIMIT ? OFFSET ?
        """,
        [*params, max(1, min(limit, 100)), max(0, offset)],
    ).fetchall()
    return {"total": int(total or 0), "items": [dict(row) for row in rows]}


def reset_channel_mapping(conn: sqlite3.Connection, peer_id: int) -> None:
    conn.execute(
        "UPDATE channel_files SET mapped_at = NULL, belongs = 0, tmdb_id = NULL WHERE peer_id = ?",
        (peer_id,),
    )
    conn.commit()
