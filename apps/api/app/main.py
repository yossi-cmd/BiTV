from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from .ai_matcher import FileMatcher
from .channel_map import ChannelMapper
from .apk_info import apk_version
from .catalog import CatalogService
from .config import ROOT, load_settings
from .db import (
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
from .subtitles import SubtitleService, cache_path
from .telegram_service import TelegramService
from .tmdb import TmdbClient, TmdbError

settings = load_settings()
conn = connect(settings.db_path)
tmdb = TmdbClient(settings.tmdb_read_token)
catalog = CatalogService(tmdb, conn)
telegram = TelegramService(settings)
matcher = FileMatcher(settings, conn)
subtitles = SubtitleService(settings)
channel_map = ChannelMapper(settings, conn, telegram, tmdb, catalog)
map_scheduler: asyncio.Task | None = None
TV_APK_DIR = ROOT / "apps" / "google-tv" / "app" / "build" / "outputs" / "apk" / "debug"
TV_APK_RELEASE = ROOT / "releases" / "BiTV-TV.apk"


def _tv_apk_file():
    if TV_APK_RELEASE.exists():
        return TV_APK_RELEASE
    built = TV_APK_DIR / "app-debug.apk"
    return built if built.exists() else None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global map_scheduler
    await telegram.start()
    map_scheduler = asyncio.create_task(channel_map.scheduler())
    yield
    if map_scheduler:
        map_scheduler.cancel()
    await channel_map.aclose()
    await telegram.stop()
    await tmdb.aclose()
    await matcher.aclose()
    await subtitles.aclose()
    conn.close()


app = FastAPI(title="BiTV API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    sources = await telegram.ensure_sources()
    provider = await matcher.active_provider()
    return {
        "ok": True,
        "telegram_sources": [
            {"key": source.key, "title": source.title, "kind": source.kind, "noforwards": source.noforwards}
            for source in sources
        ],
        "ai_provider": provider,
        "ai_ready": provider != "fallback",
        "subtitle_providers": subtitles.providers(),
    }


def _tv_release() -> dict[str, Any] | None:
    apk = _tv_apk_file()
    if apk is None:
        return None
    parsed = apk_version(apk)
    if parsed is None:
        return None
    version_code, version_name = parsed
    return {
        "available": True,
        "version_code": version_code,
        "version_name": version_name,
        "size": apk.stat().st_size,
        "apk_path": "/api/app/tv.apk",
    }


@app.get("/api/app/tv")
async def tv_app_info() -> dict[str, Any]:
    return _tv_release() or {"available": False}


@app.get("/api/app/tv.apk")
async def tv_app_apk() -> FileResponse:
    apk = _tv_apk_file()
    if apk is None:
        raise HTTPException(status_code=404, detail="TV APK is not built yet")
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename="bitv.apk",
    )


async def _continue_item(progress: dict[str, Any]) -> dict[str, Any] | None:
    media_type = progress["media_type"]
    tmdb_id = int(progress["tmdb_id"])
    title = await catalog.get_title(media_type, tmdb_id, hydrate=False)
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
        catalog_payload = await catalog.show_catalog(tmdb_id)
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


@app.get("/api/continue")
async def continue_watching() -> dict[str, Any]:
    seen: set[tuple[str, int]] = set()
    items: list[dict[str, Any]] = []
    for progress in list_recent_progress(conn):
        key = (progress["media_type"], int(progress["tmdb_id"]))
        if key in seen:
            continue
        seen.add(key)
        item = await _continue_item(progress)
        if item:
            items.append(item)
        if len(items) >= 18:
            break
    return {"items": items}


@app.get("/api/people/{person_id}")
async def person_details(person_id: int) -> dict[str, Any]:
    try:
        details = await tmdb.person(person_id)
    except TmdbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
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
    return {
        "id": person_id,
        "name": details.get("name") or english.get("name"),
        "biography": details.get("biography") or english.get("biography"),
        "profile_url": f"https://image.tmdb.org/t/p/w342{details['profile_path']}" if details.get("profile_path") else None,
        "credits": credits[:24],
    }


@app.get("/api/home")
async def home() -> dict[str, Any]:
    try:
        return await catalog.home()
    except TmdbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/search")
async def search(q: str = Query(min_length=1), mode: str = "fast") -> dict[str, Any]:
    try:
        results = await catalog.search(q)
    except TmdbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    payload: dict[str, Any] = {"query": q, "mode": mode, "results": results, "sources": [], "groups": []}
    if mode == "full" and results:
        top = await catalog.get_title(results[0]["media_type"], results[0]["tmdb_id"])
        matched = await _sources_for_title(top)
        payload["sources"] = matched["sources"]
        payload["groups"] = matched["groups"]
        payload["matcher"] = matched["matcher"]
        payload["matched_title"] = {
            "media_type": top["media_type"],
            "tmdb_id": top["tmdb_id"],
            "title": top["title"],
        }
    return payload


@app.get("/api/titles/{media_type}/{tmdb_id}")
async def title_details(media_type: str, tmdb_id: int) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    try:
        return await catalog.get_title(media_type, tmdb_id)
    except TmdbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/titles/tv/{tmdb_id}/seasons/{season_number}")
async def season_details(tmdb_id: int, season_number: int) -> dict[str, Any]:
    try:
        show = await catalog.get_title("tv", tmdb_id)
        season = await catalog.get_season(tmdb_id, season_number)
        return {"show": show, "season": season}
    except TmdbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


class ProgressUpdate(BaseModel):
    media_type: str
    tmdb_id: int
    season: int = 0
    episode: int = 0
    position_seconds: float = Field(ge=0)
    duration_seconds: float = Field(ge=0)
    completed: bool = False


async def _show_episodes(tmdb_id: int) -> list[dict[str, Any]]:
    catalog_payload = await catalog.show_catalog(tmdb_id)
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
    return {
        (item["season"], item["episode"]): item
        for item in list_watch_progress(conn, "tv", tmdb_id)
        if item["season"] > 0 and item["episode"] > 0
    }


@app.get("/api/titles/tv/{tmdb_id}/following")
async def following_episode(tmdb_id: int, season: int, episode: int) -> dict[str, Any]:
    episodes = await _show_episodes(tmdb_id)
    if not episodes:
        raise HTTPException(status_code=404, detail="No episodes found")
    following = next(
        (item for item in episodes if (item["season"], item["episode"]) > (season, episode)),
        None,
    )
    if following is None:
        return {
            "tmdb_id": tmdb_id,
            "season": season,
            "episode": episode,
            "name": None,
            "series_completed": True,
        }
    return {
        "tmdb_id": tmdb_id,
        "season": following["season"],
        "episode": following["episode"],
        "name": following.get("name"),
        "series_completed": False,
    }


@app.get("/api/titles/tv/{tmdb_id}/next")
async def next_episode(tmdb_id: int) -> dict[str, Any]:
    episodes = await _show_episodes(tmdb_id)
    if not episodes:
        raise HTTPException(status_code=404, detail="No episodes found")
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
    series_completed = bool(latest and latest.get("completed") and chosen == episodes[-1] and progress.get((chosen["season"], chosen["episode"]), {}).get("completed"))
    current = progress.get((chosen["season"], chosen["episode"]))
    return {
        "tmdb_id": tmdb_id,
        "season": chosen["season"],
        "episode": chosen["episode"],
        "name": chosen.get("name"),
        "series_completed": series_completed,
        "started": bool(progress),
        "progress": current,
    }


@app.post("/api/progress")
async def save_progress(update: ProgressUpdate) -> dict[str, Any]:
    if update.media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    saved = upsert_watch_progress(conn, update.model_dump())
    return {"ok": True, "progress": saved}


@app.get("/api/progress")
async def read_progress(
    media_type: str,
    tmdb_id: int,
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    return {"progress": get_watch_progress(conn, media_type, tmdb_id, season, episode)}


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
    scope_season, scope_episode = _binding_scope(media_type, season, episode)
    binding = get_playback_binding(conn, media_type, tmdb_id, scope_season, scope_episode)
    if binding:
        parts = [_source_ref(part) for part in binding["parts"] if part.get("source_key") and part.get("message_id")]
        if parts:
            return {"bound": True, "parts": parts}
    auto = _best_auto_source(sources)
    return {"bound": False, "parts": [_source_ref(auto)] if auto else []}


async def _sources_payload(
    media_type: str,
    tmdb_id: int,
    season: int | None = None,
    episode: int | None = None,
) -> dict[str, Any]:
    title = await catalog.get_title(media_type, tmdb_id)
    mapped = await channel_map.lookup(media_type, tmdb_id, season, episode)
    if mapped:
        seasons = []
        if media_type == "tv":
            seasons = (await catalog.show_catalog(tmdb_id))["seasons"]
        payload = {
            "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
            "sources": mapped,
            "groups": matcher.group(mapped, seasons),
            "matcher": "channel-map",
        }
        payload["playback"] = await _resolve_playback(
            media_type, tmdb_id, payload["sources"], season=season, episode=episode
        )
        payload["binding"] = get_playback_binding(
            conn, media_type, tmdb_id, *_binding_scope(media_type, season, episode)
        )
        return payload
    cache_key = source_cache_key(media_type, tmdb_id, season, episode)
    cached = get_source_cache(conn, cache_key)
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
            upsert_source_cache(conn, cache_key, payload)
    payload["playback"] = await _resolve_playback(
        media_type, tmdb_id, payload["sources"], season=season, episode=episode
    )
    payload["binding"] = get_playback_binding(
        conn, media_type, tmdb_id, *_binding_scope(media_type, season, episode)
    )
    return payload


class ChannelMapPayload(BaseModel):
    sources: list[str] = Field(default_factory=list)
    interval_hours: int = 6


class ChannelMapScanPayload(BaseModel):
    full: bool = False


@app.get("/api/channel-map")
async def read_channel_map() -> dict[str, Any]:
    return channel_map.status()


@app.get("/api/channel-map/files")
async def read_channel_map_files(
    q: str = "",
    status: str = "all",
    limit: int = 40,
    offset: int = 0,
) -> dict[str, Any]:
    return channel_map.files(query=q, status=status, limit=limit, offset=offset)


@app.put("/api/channel-map")
async def save_channel_map(payload: ChannelMapPayload) -> dict[str, Any]:
    return channel_map.save(payload.sources, payload.interval_hours)


@app.post("/api/channel-map/scan")
async def scan_channel_map(payload: ChannelMapScanPayload) -> dict[str, Any]:
    return channel_map.start(full=payload.full)


@app.get("/api/titles/{media_type}/{tmdb_id}/sources")
async def title_sources(
    media_type: str,
    tmdb_id: int,
    season: int | None = None,
    episode: int | None = None,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    return await _sources_payload(media_type, tmdb_id, season=season, episode=episode)


class BindingPart(BaseModel):
    source_key: str
    message_id: int
    source_title: str | None = None
    file_name: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    quality: str | None = None
    caption: str | None = None


class BindingUpdate(BaseModel):
    season: int = 0
    episode: int = 0
    parts: list[BindingPart] = Field(min_length=1)


@app.get("/api/titles/tv/{tmdb_id}/bindings")
async def list_bindings(tmdb_id: int, season: int | None = None) -> dict[str, Any]:
    rows = conn.execute(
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
        parts = json.loads(row["parts_json"] or "[]")
        if not parts:
            continue
        items.append(
            {
                "media_type": "tv",
                "tmdb_id": tmdb_id,
                "season": row["season"],
                "episode": row["episode"],
                "parts": parts,
                "updated_at": row["updated_at"],
            }
        )
    return {"items": items}


@app.get("/api/titles/{media_type}/{tmdb_id}/binding")
async def get_binding(
    media_type: str,
    tmdb_id: int,
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    scope_season, scope_episode = _binding_scope(media_type, season, episode)
    binding = get_playback_binding(conn, media_type, tmdb_id, scope_season, scope_episode)
    return {"binding": binding}


@app.put("/api/titles/{media_type}/{tmdb_id}/binding")
async def save_binding(media_type: str, tmdb_id: int, update: BindingUpdate) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    if media_type == "tv" and (update.season <= 0 or update.episode <= 0):
        raise HTTPException(status_code=400, detail="Episode binding requires season and episode")
    scope_season, scope_episode = _binding_scope(media_type, update.season, update.episode)
    parts = []
    for part in update.parts:
        try:
            await telegram.get_message(part.source_key, part.message_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        parts.append(
            _source_ref(
                {
                    **part.model_dump(),
                    "playback_path": f"/api/playback/{part.source_key}/{part.message_id}",
                }
            )
        )
    binding = upsert_playback_binding(conn, media_type, tmdb_id, scope_season, scope_episode, parts)
    return {"ok": True, "binding": binding}


@app.delete("/api/titles/{media_type}/{tmdb_id}/binding")
async def clear_binding(
    media_type: str,
    tmdb_id: int,
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    scope_season, scope_episode = _binding_scope(media_type, season, episode)
    delete_playback_binding(conn, media_type, tmdb_id, scope_season, scope_episode)
    return {"ok": True, "binding": None}


@app.get("/api/titles/{media_type}/{tmdb_id}/source-options")
async def source_options(
    media_type: str,
    tmdb_id: int,
    season: int | None = None,
    episode: int | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    title = await catalog.get_title(media_type, tmdb_id)
    matched = await _sources_payload(media_type, tmdb_id, season=season, episode=episode)
    titles = [
        title.get("title") or "",
        title.get("original_title") or "",
        title.get("english_title") or "",
        (title.get("payload") or {}).get("english_title") or "",
    ]
    if q and q.strip():
        titles = [q.strip(), *titles]
    candidates = await telegram.search_title(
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
    return {
        "title": {"media_type": media_type, "tmdb_id": tmdb_id, "title": title["title"]},
        "options": ranked,
        "binding": matched.get("binding"),
        "playback": matched.get("playback"),
    }


async def _sources_for_title(title: dict[str, Any], season: int | None = None, episode: int | None = None) -> dict[str, Any]:
    titles = [
        title.get("title") or "",
        title.get("original_title") or "",
        title.get("english_title") or "",
        (title.get("payload") or {}).get("english_title") or "",
    ]
    seasons: list[dict[str, Any]] = []
    if title.get("media_type") == "tv":
        catalog_payload = await catalog.show_catalog(int(title["tmdb_id"]))
        seasons = catalog_payload["seasons"]
    candidates = await telegram.search_title(
        titles=titles,
        year=title.get("year"),
        season=season,
        episode=episode,
        season_numbers=[int(item["season_number"]) for item in seasons if item.get("season_number")],
    )
    matched = await matcher.match(title=title, files=candidates, seasons=seasons)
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
    groups = matcher.group(files, seasons)
    return {"sources": files, "groups": groups, "matcher": matched["matcher"]}


def _subtitle_scope(media_type: str, season: int, episode: int) -> tuple[int, int]:
    if media_type == "movie":
        return 0, 0
    return season, episode


async def _title_subtitle_kwargs(media_type: str, tmdb_id: int, language: str, season: int, episode: int) -> dict[str, Any]:
    title = await catalog.get_title(media_type, tmdb_id)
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


@app.get("/api/subtitles")
async def subtitle_track(
    media_type: str,
    tmdb_id: int,
    language: str = "he",
    season: int = 0,
    episode: int = 0,
):
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    kwargs = await _title_subtitle_kwargs(media_type, tmdb_id, language, season, episode)
    binding = get_subtitle_binding(
        conn,
        media_type,
        tmdb_id,
        kwargs["season"],
        kwargs["episode"],
        kwargs["language"],
    )
    try:
        if binding:
            path = cache_path(media_type, tmdb_id, kwargs["season"], kwargs["episode"], kwargs["language"])
            if path.exists():
                vtt = path.read_text(encoding="utf-8")
            else:
                vtt = await subtitles.download_choice(binding)
                path.write_text(vtt, encoding="utf-8")
        else:
            vtt = await subtitles.get_vtt(**kwargs)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PlainTextResponse(vtt, media_type="text/vtt; charset=utf-8")


@app.get("/api/subtitles/options")
async def subtitle_options(
    media_type: str,
    tmdb_id: int,
    language: str = "he",
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    kwargs = await _title_subtitle_kwargs(media_type, tmdb_id, language, season, episode)
    items = await subtitles.list_options(**kwargs)
    binding = get_subtitle_binding(
        conn,
        media_type,
        tmdb_id,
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
    return {
        "items": public_items,
        "selected": selected,
        "automatic": automatic,
    }


class SubtitleBindingUpdate(BaseModel):
    media_type: str
    tmdb_id: int
    season: int = 0
    episode: int = 0
    language: str = "he"
    provider: str
    subtitle_id: str


@app.put("/api/subtitles/binding")
async def save_subtitle_binding(update: SubtitleBindingUpdate) -> dict[str, Any]:
    if update.media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    kwargs = await _title_subtitle_kwargs(
        update.media_type,
        update.tmdb_id,
        update.language,
        update.season,
        update.episode,
    )
    items = await subtitles.list_options(**kwargs)
    chosen = next(
        (
            item
            for item in items
            if item["provider"] == update.provider and item["subtitle_id"] == update.subtitle_id
        ),
        None,
    )
    if not chosen:
        raise HTTPException(status_code=404, detail="Subtitle file not found")
    try:
        vtt = await subtitles.download_choice(chosen)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    binding = upsert_subtitle_binding(
        conn,
        {
            **kwargs,
            "provider": chosen["provider"],
            "subtitle_id": chosen["subtitle_id"],
            "release_name": chosen.get("release_name"),
            "download_url": chosen.get("download_url"),
            "encoding": chosen.get("encoding"),
        },
    )
    path = cache_path(
        update.media_type,
        update.tmdb_id,
        kwargs["season"],
        kwargs["episode"],
        kwargs["language"],
    )
    path.write_text(vtt, encoding="utf-8")
    return {"ok": True, "binding": binding}


@app.delete("/api/subtitles/binding")
async def clear_subtitle_binding(
    media_type: str,
    tmdb_id: int,
    language: str = "he",
    season: int = 0,
    episode: int = 0,
) -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise HTTPException(status_code=400, detail="Unsupported media type")
    scope_season, scope_episode = _subtitle_scope(media_type, season, episode)
    language = (language or "he").lower()
    delete_subtitle_binding(conn, media_type, tmdb_id, scope_season, scope_episode, language)
    path = cache_path(media_type, tmdb_id, scope_season, scope_episode, language)
    if path.exists():
        path.unlink()
    return {"ok": True, "binding": None}


@app.get("/api/playback/{source_key}/{message_id}")
async def playback(source_key: str, message_id: int, request: Request):
    try:
        _, message = await telegram.get_message(source_key, message_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    document = getattr(message, "document", None)
    file_size = int(getattr(document, "size", 0) or 0)
    mime = getattr(document, "mime_type", None) or "application/octet-stream"
    range_header = request.headers.get("range")
    start = 0
    end = file_size - 1 if file_size else None
    status_code = 200
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": mime,
        "Cache-Control": "no-store",
    }
    if range_header and file_size:
        units, _, range_spec = range_header.partition("=")
        if units == "bytes":
            start_str, _, end_str = range_spec.partition("-")
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
            end = min(end, file_size - 1)
            status_code = 206
            headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            headers["Content-Length"] = str(end - start + 1)
    elif file_size:
        headers["Content-Length"] = str(file_size)

    async def stream():
        sent = 0
        async for chunk in telegram.iter_media(message, offset=start):
            if end is not None:
                remaining = (end - start + 1) - sent
                if remaining <= 0:
                    break
                if len(chunk) > remaining:
                    chunk = chunk[:remaining]
            sent += len(chunk)
            yield chunk

    return StreamingResponse(stream(), status_code=status_code, headers=headers, media_type=mime)
