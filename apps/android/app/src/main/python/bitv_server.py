from __future__ import annotations

import asyncio
import json
import queue
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from bitv_api.ai_matcher import FileMatcher
from bitv_api.channel_map import ChannelMapper
from bitv_api.catalog import CatalogService
from bitv_api.config import DATA_DIR, load_raw, load_settings, parse_source_refs, public_settings, save_raw
from bitv_api.db import (
    connect,
    delete_playback_binding,
    delete_subtitle_binding,
    get_playback_binding,
    get_source_cache,
    get_subtitle_binding,
    list_recent_progress,
    get_watch_progress,
    list_watch_progress,
    source_cache_key,
    upsert_playback_binding,
    upsert_source_cache,
    upsert_subtitle_binding,
    upsert_watch_progress,
)
from bitv_api.setup import TelegramAuth
from bitv_api.subtitles import SubtitleService, cache_path
from bitv_api.telegram_service import TelegramService
from bitv_api.tmdb import TmdbClient, TmdbError

LOOP = asyncio.new_event_loop()
RUNTIME: "Runtime | None" = None
SERVER: ThreadingHTTPServer | None = None


def _start_loop() -> None:
    asyncio.set_event_loop(LOOP)
    LOOP.run_forever()


threading.Thread(target=_start_loop, name="bitv-asyncio", daemon=True).start()


def run_coro(coro, timeout: float | None = 180):
    future = asyncio.run_coroutine_threadsafe(coro, LOOP)
    return future.result(timeout=timeout)


class ApiError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class Runtime:
    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.settings = load_settings()
        self.conn = connect(self.settings.db_path)
        self.tmdb = TmdbClient(self.settings.tmdb_read_token)
        self.catalog = CatalogService(self.tmdb, self.conn)
        self.auth = TelegramAuth(self.settings)
        self.telegram = TelegramService(self.settings, self.auth)
        self.matcher = FileMatcher(self.settings, self.conn)
        self.subtitles = SubtitleService(self.settings)
        self.channel_map = ChannelMapper(self.settings, self.conn, self.telegram, self.tmdb, self.catalog)
        self._map_scheduler: asyncio.Task | None = None

    async def start(self) -> None:
        try:
            await self.telegram.start()
        except Exception:
            traceback.print_exc()
        if self._map_scheduler is None or self._map_scheduler.done():
            self._map_scheduler = asyncio.create_task(self.channel_map.scheduler())

    async def close_clients(self) -> None:
        try:
            await self.telegram.stop()
        except Exception:
            pass
        try:
            await self.auth.disconnect()
        except Exception:
            pass
        try:
            await self.tmdb.aclose()
        except Exception:
            pass
        try:
            await self.matcher.aclose()
        except Exception:
            pass
        try:
            await self.subtitles.aclose()
        except Exception:
            pass
        try:
            await self.channel_map.aclose()
        except Exception:
            pass
        if self._map_scheduler:
            self._map_scheduler.cancel()
            self._map_scheduler = None

    async def reload(self) -> None:
        async with self.lock:
            await self.close_clients()
            self.settings = load_settings()
            self.tmdb = TmdbClient(self.settings.tmdb_read_token)
            self.catalog = CatalogService(self.tmdb, self.conn)
            self.auth = TelegramAuth(self.settings)
            self.telegram = TelegramService(self.settings, self.auth)
            self.matcher = FileMatcher(self.settings, self.conn)
            self.subtitles = SubtitleService(self.settings)
            self.channel_map = ChannelMapper(self.settings, self.conn, self.telegram, self.tmdb, self.catalog)
            await self.start()

    def require_tmdb(self) -> None:
        if not self.settings.tmdb_read_token:
            raise ApiError(400, "חסר TMDB_READ_TOKEN")

    async def require_telegram(self) -> None:
        if not self.settings.telegram_api_id or not self.settings.telegram_api_hash:
            raise ApiError(400, "חסרים מפתחות טלגרם")
        if not self.settings.telegram_sources:
            raise ApiError(400, "צריך לבחור קבוצות וערוצים")
        await self.telegram.start()
        if self.telegram.client is None:
            raise ApiError(400, "חסרים מפתחות טלגרם")
        if not await self.telegram.client.is_user_authorized():
            raise ApiError(401, "צריך להתחבר לטלגרם")


def _write_playback_log(message: str) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path = DATA_DIR / "playback.log"
        previous = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text((previous + message + "\n")[-12000:], encoding="utf-8")
    except Exception:
        traceback.print_exc()


def runtime() -> Runtime:
    if RUNTIME is None:
        raise ApiError(503, "השרת עדיין עולה")
    return RUNTIME


def _parse_byte_range(range_header: str, file_size: int) -> tuple[int, int] | None:
    units, _, range_spec = range_header.partition("=")
    if units.strip().lower() != "bytes" or file_size <= 0:
        return None
    start_str, _, end_str = range_spec.strip().partition("-")
    try:
        if not start_str and end_str:
            suffix = int(end_str)
            if suffix <= 0:
                return None
            start = max(file_size - suffix, 0)
            end = file_size - 1
        else:
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
    except ValueError:
        return None
    if start < 0 or end < start or start >= file_size:
        return None
    return start, min(end, file_size - 1)


def _json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    payload = json.loads(raw.decode("utf-8"))
    return payload if isinstance(payload, dict) else {}


def _query(parsed) -> dict[str, str]:
    values = parse_qs(parsed.query)
    return {key: items[-1] for key, items in values.items() if items}


def _int(value: str | None, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    return int(value)


async def _continue_item(progress: dict[str, Any]) -> dict[str, Any] | None:
    rt = runtime()
    media_type = progress["media_type"]
    tmdb_id = int(progress["tmdb_id"])
    title = await rt.catalog.get_title(media_type, tmdb_id, hydrate=False)
    if media_type == "movie":
        if progress.get("completed"):
            return None
        return {
            "media_type": "movie",
            "tmdb_id": tmdb_id,
            "title": title.get("title"),
            "poster_url": title.get("poster_url"),
            "backdrop_url": title.get("backdrop_url"),
            "season": 0,
            "episode": 0,
            "label": "המשך צפייה",
            "position_seconds": progress.get("position_seconds") or 0,
        }
    season = int(progress.get("season") or 0)
    episode = int(progress.get("episode") or 0)
    if season <= 0 or episode <= 0:
        return None
    next_season, next_episode = season, episode
    label = f"עונה {season} פרק {episode}"
    position = float(progress.get("position_seconds") or 0)
    if progress.get("completed"):
        catalog_payload = await rt.catalog.show_catalog(tmdb_id)
        episodes: list[tuple[int, int]] = []
        for season_item in catalog_payload["seasons"]:
            season_number = int(season_item.get("season_number") or 0)
            for episode_item in season_item.get("episodes") or []:
                episode_number = int(episode_item.get("episode_number") or 0)
                if season_number > 0 and episode_number > 0:
                    episodes.append((season_number, episode_number))
        following = next((item for item in episodes if item > (season, episode)), None)
        if not following:
            return None
        next_season, next_episode = following
        label = f"עונה {next_season} פרק {next_episode}"
        position = 0
    return {
        "media_type": "tv",
        "tmdb_id": tmdb_id,
        "title": title.get("title"),
        "poster_url": title.get("poster_url"),
        "backdrop_url": title.get("backdrop_url"),
        "season": next_season,
        "episode": next_episode,
        "label": label,
        "position_seconds": position,
    }


def _binding_scope(media_type: str, season: int | None, episode: int | None) -> tuple[int, int]:
    if media_type == "movie":
        return 0, 0
    return int(season or 0), int(episode or 0)


def _source_ref(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_key": item.get("source_key"),
        "source_title": item.get("source_title"),
        "message_id": item.get("message_id"),
        "file_name": item.get("file_name"),
        "mime_type": item.get("mime_type"),
        "size_bytes": item.get("size_bytes"),
        "season": item.get("season"),
        "episode": item.get("episode"),
        "quality": item.get("quality"),
        "kind": item.get("kind"),
        "playback_path": item.get("playback_path")
        or f"/api/playback/{item.get('source_key')}/{item.get('message_id')}",
        "caption": item.get("caption"),
    }


def _best_auto_source(sources: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not sources:
        return None
    ranked = sorted(sources, key=lambda item: item.get("size_bytes") or 0, reverse=True)
    return ranked[0]


async def _resolve_playback(
    media_type: str,
    tmdb_id: int,
    sources: list[dict[str, Any]],
    season: int | None = None,
    episode: int | None = None,
) -> dict[str, Any]:
    rt = runtime()
    scope_season, scope_episode = _binding_scope(media_type, season, episode)
    binding = get_playback_binding(rt.conn, media_type, tmdb_id, scope_season, scope_episode)
    if binding:
        parts = [_source_ref(part) for part in binding["parts"] if part.get("source_key") and part.get("message_id")]
        if parts:
            return {"bound": True, "parts": parts}
    auto = _best_auto_source(sources)
    return {"bound": False, "parts": [_source_ref(auto)] if auto else []}


async def _sources_for_title(title: dict[str, Any], season: int | None = None, episode: int | None = None) -> dict[str, Any]:
    rt = runtime()
    await rt.require_telegram()
    titles = [
        title.get("title") or "",
        title.get("original_title") or "",
        title.get("english_title") or "",
        (title.get("payload") or {}).get("english_title") or "",
    ]
    seasons: list[dict[str, Any]] = []
    if title.get("media_type") == "tv":
        catalog_payload = await rt.catalog.show_catalog(int(title["tmdb_id"]))
        seasons = catalog_payload["seasons"]
    candidates = await rt.telegram.search_title(
        titles=titles,
        year=title.get("year"),
        season=season,
        episode=episode,
        season_numbers=[int(item["season_number"]) for item in seasons if item.get("season_number")],
    )
    matched = await rt.matcher.match(title=title, files=candidates, seasons=seasons)
    files = matched["files"]
    if season is not None:
        files = [item for item in files if item.get("season") == season or item.get("kind") == "extra"]
        files = [item for item in files if item.get("kind") != "extra" or item.get("season") in {None, season}]
    if episode is not None:
        files = [item for item in files if item.get("episode") == episode]
    if title.get("media_type") == "tv":
        files = [item for item in files if item.get("kind") != "movie"]
    if title.get("media_type") == "movie":
        files = [item for item in files if item.get("kind") in {"movie", "extra"} or item.get("belongs")]
        files = [item for item in files if item.get("kind") != "episode"]
    groups = rt.matcher.group(files, seasons)
    return {"sources": files, "groups": groups, "matcher": matched["matcher"]}


async def _sources_payload(
    media_type: str,
    tmdb_id: int,
    season: int | None = None,
    episode: int | None = None,
) -> dict[str, Any]:
    rt = runtime()
    title = await rt.catalog.get_title(media_type, tmdb_id)
    mapped = await rt.channel_map.lookup(media_type, tmdb_id, season, episode)
    if mapped:
        seasons = []
        if media_type == "tv":
            seasons = (await rt.catalog.show_catalog(tmdb_id))["seasons"]
        payload = {
            "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
            "sources": mapped,
            "groups": rt.matcher.group(mapped, seasons),
            "matcher": "channel-map",
        }
        payload["playback"] = await _resolve_playback(
            media_type, tmdb_id, payload["sources"], season=season, episode=episode
        )
        payload["binding"] = get_playback_binding(
            rt.conn, media_type, tmdb_id, *_binding_scope(media_type, season, episode)
        )
        return payload
    cache_key = source_cache_key(media_type, tmdb_id, season, episode)
    cached = get_source_cache(rt.conn, cache_key)
    if cached:
        payload = {
            "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
            "sources": cached.get("sources") or [],
            "groups": cached.get("groups") or [],
            "matcher": "source-cache",
        }
    else:
        matched = await _sources_for_title(title, season=season, episode=episode)
        payload = {
            "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
            "sources": matched["sources"],
            "groups": matched["groups"],
            "matcher": matched["matcher"],
        }
        if payload["sources"]:
            upsert_source_cache(rt.conn, cache_key, payload)
    payload["playback"] = await _resolve_playback(
        media_type, tmdb_id, payload["sources"], season=season, episode=episode
    )
    payload["binding"] = get_playback_binding(
        rt.conn, media_type, tmdb_id, *_binding_scope(media_type, season, episode)
    )
    return payload


async def _show_episodes(tmdb_id: int) -> list[dict[str, Any]]:
    rt = runtime()
    catalog_payload = await rt.catalog.show_catalog(tmdb_id)
    episodes: list[dict[str, Any]] = []
    for season in catalog_payload["seasons"]:
        season_number = int(season.get("season_number") or 0)
        if season_number <= 0:
            continue
        for episode in season.get("episodes") or []:
            episode_number = int(episode.get("episode_number") or 0)
            if episode_number <= 0:
                continue
            episodes.append(
                {
                    "season": season_number,
                    "episode": episode_number,
                    "name": episode.get("name"),
                }
            )
    return episodes


def _progress_map(tmdb_id: int) -> dict[tuple[int, int], dict[str, Any]]:
    rt = runtime()
    return {
        (item["season"], item["episode"]): item
        for item in list_watch_progress(rt.conn, "tv", tmdb_id)
        if item["season"] > 0 and item["episode"] > 0
    }


def _subtitle_scope(media_type: str, season: int, episode: int) -> tuple[int, int]:
    if media_type == "movie":
        return 0, 0
    return season, episode


async def _title_subtitle_kwargs(media_type: str, tmdb_id: int, language: str, season: int, episode: int) -> dict[str, Any]:
    rt = runtime()
    title = await rt.catalog.get_title(media_type, tmdb_id)
    scope_season, scope_episode = _subtitle_scope(media_type, season, episode)
    return {
        "media_type": media_type,
        "tmdb_id": tmdb_id,
        "imdb_id": title.get("imdb_id"),
        "title": title.get("title") or "",
        "english_title": title.get("english_title") or title.get("original_title"),
        "year": title.get("year"),
        "runtime": (title.get("payload") or {}).get("runtime"),
        "season": scope_season,
        "episode": scope_episode,
        "language": (language or "he").lower(),
    }


async def handle_api(method: str, path: str, query: dict[str, str], body: dict[str, Any], range_header: str | None):
    rt = runtime()
    parts = [unquote(part) for part in path.split("/") if part]

    if method == "GET" and path == "/api/health":
        telegram_sources = [
            {"key": f"source_{index}", "title": ref, "kind": "source", "noforwards": False}
            for index, ref in enumerate(rt.settings.telegram_sources, start=1)
        ]
        provider = await rt.matcher.active_provider()
        setup = public_settings()
        try:
            telegram = await rt.auth.status()
        except Exception:
            telegram = {"authorized": False, "ready": False}
        return 200, {
            "ok": True,
            "telegram_sources": telegram_sources,
            "ai_provider": provider,
            "ai_ready": provider != "fallback",
            "subtitle_providers": rt.subtitles.providers(),
            "setup_ready": setup["ready"] and telegram.get("authorized") and bool(setup["telegram_sources"]),
            "settings": setup,
            "telegram": telegram,
        }

    if method == "GET" and path == "/api/setup":
        try:
            telegram = await rt.auth.status()
        except Exception as exc:
            telegram = {"authorized": False, "ready": False, "error": str(exc)}
        return 200, {"settings": public_settings(), "telegram": telegram}

    if method == "PUT" and path == "/api/setup/keys":
        save_raw({key: str(body.get(key) or "") for key in body})
        if "TELEGRAM_SOURCES" in body:
            save_raw({"TELEGRAM_SOURCES": str(body.get("TELEGRAM_SOURCES") or "")})
        await rt.reload()
        telegram = await rt.auth.status()
        return 200, {"ok": True, "settings": public_settings(), "telegram": telegram}

    if method == "POST" and path == "/api/setup/telegram/phone":
        try:
            return 200, await rt.auth.send_code(str(body.get("phone") or ""))
        except RuntimeError as exc:
            raise ApiError(400, str(exc)) from exc

    if method == "POST" and path == "/api/setup/telegram/code":
        try:
            result = await rt.auth.submit_code(str(body.get("code") or ""))
        except RuntimeError as exc:
            raise ApiError(400, str(exc)) from exc
        return 200, result

    if method == "POST" and path == "/api/setup/telegram/password":
        try:
            result = await rt.auth.submit_password(str(body.get("password") or ""))
        except Exception as exc:
            raise ApiError(400, str(exc)) from exc
        return 200, result

    if method == "POST" and path == "/api/setup/telegram/logout":
        result = await rt.auth.logout()
        return 200, result

    if method == "GET" and path == "/api/setup/sources":
        try:
            items = await rt.auth.list_sources()
        except RuntimeError as exc:
            raise ApiError(400, str(exc)) from exc
        selected = set(parse_source_refs(load_raw().get("TELEGRAM_SOURCES", "")))
        return 200, {"items": items, "selected": list(selected)}

    if method == "PUT" and path == "/api/setup/sources":
        sources = body.get("sources") or []
        if not isinstance(sources, list):
            raise ApiError(400, "רשימת מקורות לא תקינה")
        save_raw({"TELEGRAM_SOURCES": ",".join(str(item).strip() for item in sources if str(item).strip())})
        await rt.reload()
        return 200, {"ok": True, "settings": public_settings()}

    if method == "GET" and path == "/api/channel-map":
        return 200, rt.channel_map.status()

    if method == "GET" and path == "/api/channel-map/files":
        return 200, rt.channel_map.files(
            query=query.get("q") or "",
            status=query.get("status") or "all",
            limit=_int(query.get("limit"), 40) or 40,
            offset=_int(query.get("offset"), 0) or 0,
        )

    if method == "PUT" and path == "/api/channel-map":
        sources = body.get("sources") or []
        if not isinstance(sources, list):
            raise ApiError(400, "רשימת ערוצים למיפוי לא תקינה")
        interval = int(body.get("interval_hours") if body.get("interval_hours") is not None else 6)
        return 200, rt.channel_map.save([str(item) for item in sources], interval)

    if method == "POST" and path == "/api/channel-map/scan":
        await rt.require_telegram()
        full = bool(body.get("full"))
        return 200, rt.channel_map.start(full=full)

    if method == "GET" and path == "/api/continue":
        rt.require_tmdb()
        seen: set[tuple[str, int]] = set()
        items: list[dict[str, Any]] = []
        for progress in list_recent_progress(rt.conn):
            key = (progress["media_type"], int(progress["tmdb_id"]))
            if key in seen:
                continue
            seen.add(key)
            item = await _continue_item(progress)
            if item:
                items.append(item)
            if len(items) >= 18:
                break
        return 200, {"items": items}

    if method == "GET" and len(parts) == 3 and parts[0] == "api" and parts[1] == "people":
        rt.require_tmdb()
        person_id = int(parts[2])
        try:
            details = await rt.tmdb.person(person_id)
        except TmdbError as exc:
            raise ApiError(502, str(exc)) from exc
        english = details.get("_english") or {}
        credits = []
        for item in (details.get("combined_credits") or {}).get("cast") or []:
            media_type = item.get("media_type")
            if media_type not in {"movie", "tv"}:
                continue
            credits.append(
                {
                    "media_type": media_type,
                    "tmdb_id": item.get("id"),
                    "title": item.get("title") or item.get("name"),
                    "character": item.get("character"),
                    "poster_url": f"https://image.tmdb.org/t/p/w342{item['poster_path']}" if item.get("poster_path") else None,
                    "backdrop_url": f"https://image.tmdb.org/t/p/w1280{item['backdrop_path']}" if item.get("backdrop_path") else None,
                }
            )
        credits.sort(key=lambda item: item.get("title") or "")
        return 200, {
            "id": person_id,
            "name": details.get("name") or english.get("name"),
            "biography": details.get("biography") or english.get("biography"),
            "profile_url": f"https://image.tmdb.org/t/p/w342{details['profile_path']}" if details.get("profile_path") else None,
            "credits": credits[:24],
        }

    if method == "GET" and path == "/api/home":
        rt.require_tmdb()
        try:
            return 200, await rt.catalog.home()
        except TmdbError as exc:
            raise ApiError(502, str(exc)) from exc

    if method == "GET" and path == "/api/search":
        rt.require_tmdb()
        q = (query.get("q") or "").strip()
        if not q:
            raise ApiError(400, "חסר חיפוש")
        try:
            results = await rt.catalog.search(q)
        except TmdbError as exc:
            raise ApiError(502, str(exc)) from exc
        return 200, {"query": q, "mode": query.get("mode") or "fast", "results": results, "sources": [], "groups": []}

    if method == "GET" and len(parts) == 4 and parts[:2] == ["api", "titles"] and parts[2] in {"movie", "tv"}:
        rt.require_tmdb()
        try:
            return 200, await rt.catalog.get_title(parts[2], int(parts[3]))
        except TmdbError as exc:
            raise ApiError(502, str(exc)) from exc

    if method == "GET" and len(parts) == 6 and parts[:3] == ["api", "titles", "tv"] and parts[4] == "seasons":
        rt.require_tmdb()
        tmdb_id = int(parts[3])
        season_number = int(parts[5])
        try:
            show = await rt.catalog.get_title("tv", tmdb_id)
            season = await rt.catalog.get_season(tmdb_id, season_number)
            return 200, {"show": show, "season": season}
        except TmdbError as exc:
            raise ApiError(502, str(exc)) from exc

    if method == "POST" and path == "/api/progress":
        media_type = str(body.get("media_type") or "")
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        saved = upsert_watch_progress(
            rt.conn,
            {
                "media_type": media_type,
                "tmdb_id": int(body.get("tmdb_id") or 0),
                "season": int(body.get("season") or 0),
                "episode": int(body.get("episode") or 0),
                "position_seconds": float(body.get("position_seconds") or 0),
                "duration_seconds": float(body.get("duration_seconds") or 0),
                "completed": bool(body.get("completed")),
            },
        )
        return 200, {"ok": True, "progress": saved}

    if method == "GET" and path == "/api/progress":
        media_type = query.get("media_type") or ""
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        saved = get_watch_progress(
            rt.conn,
            media_type,
            int(query.get("tmdb_id") or 0),
            int(query.get("season") or 0),
            int(query.get("episode") or 0),
        )
        return 200, {"progress": saved}

    if method == "GET" and path == "/api/playback-log":
        log_path = DATA_DIR / "playback.log"
        text = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        return 200, {"log": text[-8000:]}

    if method == "GET" and len(parts) == 5 and parts[:2] == ["api", "titles"] and parts[4] == "sources":
        media_type = parts[2]
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        rt.require_tmdb()
        return 200, await _sources_payload(
            media_type,
            int(parts[3]),
            season=_int(query.get("season")),
            episode=_int(query.get("episode")),
        )

    if method == "GET" and len(parts) == 5 and parts[:3] == ["api", "titles", "tv"] and parts[4] == "bindings":
        tmdb_id = int(parts[3])
        season = _int(query.get("season"))
        rows = rt.conn.execute(
            """
            SELECT media_type, tmdb_id, season, episode, parts_json, updated_at
            FROM playback_bindings
            WHERE media_type = 'tv' AND tmdb_id = ?
            ORDER BY season, episode
            """,
            (tmdb_id,),
        ).fetchall()
        items = []
        for row in rows:
            if season is not None and int(row["season"]) != season:
                continue
            binding_parts = json.loads(row["parts_json"] or "[]")
            if not binding_parts:
                continue
            items.append(
                {
                    "media_type": "tv",
                    "tmdb_id": tmdb_id,
                    "season": row["season"],
                    "episode": row["episode"],
                    "parts": binding_parts,
                    "updated_at": row["updated_at"],
                }
            )
        return 200, {"items": items}

    if len(parts) == 5 and parts[:2] == ["api", "titles"] and parts[4] == "binding":
        media_type = parts[2]
        tmdb_id = int(parts[3])
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        if method == "GET":
            scope_season, scope_episode = _binding_scope(media_type, _int(query.get("season"), 0), _int(query.get("episode"), 0))
            return 200, {"binding": get_playback_binding(rt.conn, media_type, tmdb_id, scope_season, scope_episode)}
        if method == "DELETE":
            scope_season, scope_episode = _binding_scope(media_type, _int(query.get("season"), 0), _int(query.get("episode"), 0))
            delete_playback_binding(rt.conn, media_type, tmdb_id, scope_season, scope_episode)
            return 200, {"ok": True, "binding": None}
        if method == "PUT":
            season = int(body.get("season") or 0)
            episode = int(body.get("episode") or 0)
            parts_in = body.get("parts") or []
            if media_type == "tv" and (season <= 0 or episode <= 0):
                raise ApiError(400, "Episode binding requires season and episode")
            if not parts_in:
                raise ApiError(400, "צריך לבחור לפחות מקור אחד")
            await rt.require_telegram()
            saved_parts = []
            for part in parts_in:
                try:
                    await rt.telegram.get_message(str(part.get("source_key")), int(part.get("message_id")))
                except RuntimeError as exc:
                    raise ApiError(404, str(exc)) from exc
                saved_parts.append(
                    _source_ref(
                        {
                            **part,
                            "playback_path": f"/api/playback/{part.get('source_key')}/{part.get('message_id')}",
                        }
                    )
                )
            scope_season, scope_episode = _binding_scope(media_type, season, episode)
            binding = upsert_playback_binding(rt.conn, media_type, tmdb_id, scope_season, scope_episode, saved_parts)
            return 200, {"ok": True, "binding": binding}

    if method == "GET" and len(parts) == 5 and parts[:2] == ["api", "titles"] and parts[4] == "source-options":
        media_type = parts[2]
        tmdb_id = int(parts[3])
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        rt.require_tmdb()
        season = _int(query.get("season"))
        episode = _int(query.get("episode"))
        q = query.get("q")
        title = await rt.catalog.get_title(media_type, tmdb_id)
        matched = await _sources_payload(media_type, tmdb_id, season=season, episode=episode)
        titles = [
            title.get("title") or "",
            title.get("original_title") or "",
            title.get("english_title") or "",
            (title.get("payload") or {}).get("english_title") or "",
        ]
        if q and q.strip():
            titles = [q.strip(), *titles]
        await rt.require_telegram()
        candidates = await rt.telegram.search_title(
            titles=titles,
            year=title.get("year"),
            season=season,
            episode=episode,
        )
        options: dict[tuple[str, int], dict[str, Any]] = {}
        for item in matched.get("sources") or []:
            options[(item["source_key"], int(item["message_id"]))] = {**_source_ref(item), "matched": True}
        for item in candidates:
            key = (item["source_key"], int(item["message_id"]))
            if key not in options:
                options[key] = {**_source_ref(item), "matched": False}
        if media_type == "movie":
            options = {
                key: item
                for key, item in options.items()
                if not item.get("season") and not item.get("episode")
            }
            year = title.get("year")
            if year:
                year_text = str(year)
                year_matches = {
                    key: item
                    for key, item in options.items()
                    if year_text in f"{item.get('file_name') or ''} {item.get('caption') or ''}"
                }
                if year_matches:
                    options = year_matches
        elif season is not None and episode is not None:
            options = {
                key: item
                for key, item in options.items()
                if item.get("matched")
                or (item.get("season") == season and item.get("episode") == episode)
                or bool(q and q.strip())
            }
        ranked = sorted(
            options.values(),
            key=lambda item: (not item.get("matched"), -(item.get("size_bytes") or 0)),
        )
        return 200, {
            "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
            "options": ranked,
            "binding": matched.get("binding"),
            "playback": matched.get("playback"),
        }

    if method == "GET" and len(parts) == 5 and parts[:3] == ["api", "titles", "tv"] and parts[4] == "following":
        tmdb_id = int(parts[3])
        season = int(query.get("season") or 0)
        episode = int(query.get("episode") or 0)
        episodes = await _show_episodes(tmdb_id)
        if not episodes:
            raise ApiError(404, "No episodes found")
        following = next(
            (item for item in episodes if (item["season"], item["episode"]) > (season, episode)),
            None,
        )
        if following is None:
            return 200, {
                "tmdb_id": tmdb_id,
                "season": season,
                "episode": episode,
                "name": None,
                "series_completed": True,
            }
        return 200, {
            "tmdb_id": tmdb_id,
            "season": following["season"],
            "episode": following["episode"],
            "name": following.get("name"),
            "series_completed": False,
        }

    if method == "GET" and len(parts) == 5 and parts[:3] == ["api", "titles", "tv"] and parts[4] == "next":
        tmdb_id = int(parts[3])
        episodes = await _show_episodes(tmdb_id)
        if not episodes:
            raise ApiError(404, "No episodes found")
        progress = _progress_map(tmdb_id)
        latest = max(progress.values(), key=lambda item: item.get("updated_at") or "", default=None)
        if latest is None:
            chosen = episodes[0]
        elif not latest.get("completed"):
            chosen = next(
                (
                    item
                    for item in episodes
                    if item["season"] == latest["season"] and item["episode"] == latest["episode"]
                ),
                episodes[0],
            )
        else:
            chosen = next(
                (
                    item
                    for item in episodes
                    if (item["season"], item["episode"]) > (latest["season"], latest["episode"])
                ),
                episodes[-1],
            )
        series_completed = bool(
            latest
            and latest.get("completed")
            and chosen == episodes[-1]
            and progress.get((chosen["season"], chosen["episode"]), {}).get("completed")
        )
        current = progress.get((chosen["season"], chosen["episode"]))
        return 200, {
            "tmdb_id": tmdb_id,
            "season": chosen["season"],
            "episode": chosen["episode"],
            "name": chosen.get("name"),
            "series_completed": series_completed,
            "started": bool(progress),
            "progress": current,
        }

    if method == "GET" and path == "/api/subtitles":
        media_type = query.get("media_type") or ""
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        rt.require_tmdb()
        kwargs = await _title_subtitle_kwargs(
            media_type,
            int(query.get("tmdb_id") or 0),
            query.get("language") or "he",
            int(query.get("season") or 0),
            int(query.get("episode") or 0),
        )
        binding = get_subtitle_binding(
            rt.conn,
            media_type,
            kwargs["tmdb_id"],
            kwargs["season"],
            kwargs["episode"],
            kwargs["language"],
        )
        try:
            if binding:
                subtitle_file = cache_path(media_type, kwargs["tmdb_id"], kwargs["season"], kwargs["episode"], kwargs["language"])
                if subtitle_file.exists():
                    vtt = subtitle_file.read_text(encoding="utf-8")
                else:
                    vtt = await rt.subtitles.download_choice(binding)
                    subtitle_file.write_text(vtt, encoding="utf-8")
            else:
                vtt = await rt.subtitles.get_vtt(**kwargs)
        except RuntimeError as exc:
            raise ApiError(404, str(exc)) from exc
        return 200, vtt, "text/vtt; charset=utf-8"

    if method == "GET" and path == "/api/subtitles/options":
        media_type = query.get("media_type") or ""
        if media_type not in {"movie", "tv"}:
            raise ApiError(400, "Unsupported media type")
        rt.require_tmdb()
        kwargs = await _title_subtitle_kwargs(
            media_type,
            int(query.get("tmdb_id") or 0),
            query.get("language") or "he",
            int(query.get("season") or 0),
            int(query.get("episode") or 0),
        )
        items = await rt.subtitles.list_options(**kwargs)
        binding = get_subtitle_binding(
            rt.conn,
            media_type,
            kwargs["tmdb_id"],
            kwargs["season"],
            kwargs["episode"],
            kwargs["language"],
        )
        public_items = [
            {
                "id": item["id"],
                "provider": item["provider"],
                "subtitle_id": item["subtitle_id"],
                "release_name": item.get("release_name"),
                "duration_s": item.get("duration_s"),
                "matched": item.get("matched"),
                "automatic": item.get("automatic"),
            }
            for item in items
        ]
        selected = None
        if binding:
            selected = next(
                (
                    item
                    for item in public_items
                    if item["provider"] == binding["provider"] and item["subtitle_id"] == binding["subtitle_id"]
                ),
                {
                    "id": f"{binding['provider']}:{binding['subtitle_id']}",
                    "provider": binding["provider"],
                    "subtitle_id": binding["subtitle_id"],
                    "release_name": binding.get("release_name"),
                },
            )
        automatic = next((item for item in public_items if item.get("automatic")), None)
        return 200, {"items": public_items, "selected": selected, "automatic": automatic}

    if path == "/api/subtitles/binding":
        if method == "PUT":
            media_type = str(body.get("media_type") or "")
            if media_type not in {"movie", "tv"}:
                raise ApiError(400, "Unsupported media type")
            kwargs = await _title_subtitle_kwargs(
                media_type,
                int(body.get("tmdb_id") or 0),
                str(body.get("language") or "he"),
                int(body.get("season") or 0),
                int(body.get("episode") or 0),
            )
            items = await rt.subtitles.list_options(**kwargs)
            chosen = next(
                (
                    item
                    for item in items
                    if item["provider"] == body.get("provider") and item["subtitle_id"] == str(body.get("subtitle_id"))
                ),
                None,
            )
            if not chosen:
                raise ApiError(404, "Subtitle file not found")
            try:
                vtt = await rt.subtitles.download_choice(chosen)
            except Exception as exc:
                raise ApiError(502, str(exc)) from exc
            binding = upsert_subtitle_binding(
                rt.conn,
                {
                    **kwargs,
                    "provider": chosen["provider"],
                    "subtitle_id": chosen["subtitle_id"],
                    "release_name": chosen.get("release_name"),
                    "download_url": chosen.get("download_url"),
                    "encoding": chosen.get("encoding"),
                },
            )
            subtitle_file = cache_path(media_type, kwargs["tmdb_id"], kwargs["season"], kwargs["episode"], kwargs["language"])
            subtitle_file.write_text(vtt, encoding="utf-8")
            return 200, {"ok": True, "binding": binding}
        if method == "DELETE":
            media_type = query.get("media_type") or ""
            if media_type not in {"movie", "tv"}:
                raise ApiError(400, "Unsupported media type")
            tmdb_id = int(query.get("tmdb_id") or 0)
            language = (query.get("language") or "he").lower()
            scope_season, scope_episode = _subtitle_scope(media_type, int(query.get("season") or 0), int(query.get("episode") or 0))
            delete_subtitle_binding(rt.conn, media_type, tmdb_id, scope_season, scope_episode, language)
            subtitle_file = cache_path(media_type, tmdb_id, scope_season, scope_episode, language)
            if subtitle_file.exists():
                subtitle_file.unlink()
            return 200, {"ok": True, "binding": None}

    if method == "GET" and len(parts) == 4 and parts[:2] == ["api", "playback"]:
        await rt.require_telegram()
        source_key = parts[2]
        message_id = int(parts[3])
        try:
            _, message = await rt.telegram.get_message(source_key, message_id)
        except RuntimeError as exc:
            raise ApiError(404, str(exc)) from exc
        document = getattr(message, "document", None)
        file_size = int(getattr(document, "size", 0) or 0)
        mime = getattr(document, "mime_type", None) or "application/octet-stream"
        start = 0
        end = file_size - 1 if file_size else None
        status_code = 200
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Type": mime,
            "Cache-Control": "no-store",
        }
        if range_header and file_size:
            parsed_range = _parse_byte_range(range_header, file_size)
            if parsed_range is None:
                raise ApiError(416, "Invalid range")
            start, end = parsed_range
            status_code = 206
            headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            headers["Content-Length"] = str(end - start + 1)
        elif file_size:
            headers["Content-Length"] = str(file_size)
        return ("stream", status_code, headers, message, start, end)

    raise ApiError(404, "Not found")


class BitvHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        print("[bitv]", format % args)

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PUT,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        try:
            body = _json_body(self) if method in {"POST", "PUT"} else {}
            result = run_coro(
                handle_api(method, parsed.path, _query(parsed), body, self.headers.get("Range")),
                timeout=300 if parsed.path.startswith("/api/playback/") else 180,
            )
            if isinstance(result, tuple) and result and result[0] == "stream":
                _, status, headers, message, start, end = result
                self._stream(status, headers, message, start, end)
                return
            if len(result) == 3:
                status, payload, content_type = result
                data = payload.encode("utf-8") if isinstance(payload, str) else payload
                self._send(status, data, content_type)
                return
            status, payload = result
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(status, data, "application/json; charset=utf-8")
        except ApiError as exc:
            data = json.dumps({"detail": exc.detail}, ensure_ascii=False).encode("utf-8")
            self._send(exc.status, data, "application/json; charset=utf-8")
        except Exception as exc:
            traceback.print_exc()
            data = json.dumps({"detail": str(exc)}, ensure_ascii=False).encode("utf-8")
            self._send(500, data, "application/json; charset=utf-8")

    def _send(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _stream(self, status: int, headers: dict[str, str], message: Any, start: int, end: int | None) -> None:
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        chunks: queue.Queue[bytes | None] = queue.Queue(maxsize=6)

        async def enqueue(item: bytes | None) -> None:
            # A blocking put would freeze the asyncio loop, and ExoPlayer opens a
            # second range request while the first stream is still connected.
            while True:
                try:
                    chunks.put_nowait(item)
                    return
                except queue.Full:
                    await asyncio.sleep(0.01)

        async def produce() -> None:
            sent = 0
            try:
                async for chunk in runtime().telegram.iter_media(message, offset=start):
                    if end is not None:
                        remaining = (end - start + 1) - sent
                        if remaining <= 0:
                            break
                        if len(chunk) > remaining:
                            chunk = chunk[:remaining]
                    sent += len(chunk)
                    await enqueue(chunk)
                    if end is not None and sent >= (end - start + 1):
                        break
            finally:
                await enqueue(None)

        future = asyncio.run_coroutine_threadsafe(produce(), LOOP)
        try:
            while True:
                try:
                    chunk = chunks.get(timeout=1)
                except queue.Empty:
                    if future.done():
                        break
                    continue
                if chunk is None:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except BrokenPipeError:
            future.cancel()
        finally:
            try:
                future.result(timeout=5)
            except Exception as exc:
                _write_playback_log(f"stream failed start={start} end={end}: {exc}\n{traceback.format_exc()}")


async def _boot() -> None:
    global RUNTIME
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME = Runtime()
    await RUNTIME.start()


def start_server(data_dir: str, port: int) -> int:
    import os

    os.environ["BITV_DATA_DIR"] = data_dir
    os.environ["HOME"] = data_dir
    os.environ["BITV_API_PORT"] = str(port)
    run_coro(_boot(), timeout=60)
    global SERVER
    SERVER = ThreadingHTTPServer(("127.0.0.1", int(port)), BitvHandler)
    thread = threading.Thread(target=SERVER.serve_forever, name="bitv-http", daemon=True)
    thread.start()
    return int(port)
