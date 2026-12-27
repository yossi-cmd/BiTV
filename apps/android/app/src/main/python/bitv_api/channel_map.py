from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from telethon.errors import FloodWaitError
from telethon.tl.types import DocumentAttributeVideo

from .ai_matcher import SOURCE_PREFIXES, infer_quality
from .db import (
    channel_map_counts,
    clear_source_cache,
    count_channel_files,
    delete_missing_channel_files,
    reset_channel_mapping,
    get_channel_map_config,
    list_channel_map_files,
    list_channel_maps,
    list_unmapped_channel_files,
    lookup_channel_files,
    save_channel_map_config,
    upsert_channel_file,
    upsert_channel_map,
)
from .parse import (
    BARE_SE_RE,
    HEBREW_SHORT_SE_RE,
    QUALITY_RE,
    SEASON_EPISODE_RE,
    YEAR_RE,
    clean_title,
    normalize_text,
    parse_media_text,
)

MAP_BATCH = 20


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def release_parts(file_name: str | None, caption: str | None) -> dict[str, Any]:
    parsed = parse_media_text(file_name, caption)
    raw = clean_title(file_name or "") or clean_title(caption or "")
    text = re.sub(r"_+", " ", raw)
    text = QUALITY_RE.sub(" ", text)
    text = re.sub(r"\.(mkv|mp4|avi|m4v|mov)$", " ", text, flags=re.IGNORECASE)
    marker = SEASON_EPISODE_RE.search(text) or HEBREW_SHORT_SE_RE.search(text) or BARE_SE_RE.search(text)
    if marker:
        title = text[: marker.start()]
        episode_name = text[marker.end() :]
        kind = "episode"
    else:
        title = text
        episode_name = ""
        kind = "movie"
    title = YEAR_RE.sub(" ", title)
    title = re.sub(r"(?<!\d)(?:2160p|1080p|900p|720p|480p)(?!\d)", " ", title, flags=re.IGNORECASE)
    title = _strip_prefix(re.sub(r"[._\-]+", " ", title))
    title = re.sub(r"\s+", " ", title).strip(" -_.")
    episode_name = YEAR_RE.sub(" ", episode_name)
    episode_name = QUALITY_RE.sub(" ", episode_name)
    episode_name = re.sub(r"(?<!\d)(?:2160p|1080p|900p|720p|480p)(?!\d)", " ", episode_name, flags=re.IGNORECASE)
    episode_name = re.sub(r"[._\-]+", " ", episode_name)
    episode_name = re.sub(r"\s+", " ", episode_name).strip(" -_.")
    if episode_name.lower() in {"mp4", "mkv", "avi"}:
        episode_name = ""
    return {
        "parsed_title": title or parsed.title_guess,
        "episode_name": episode_name or None,
        "year": parsed.year,
        "season": parsed.season,
        "episode": parsed.episode,
        "quality": infer_quality(file_name, caption, None, parsed.quality),
        "kind": kind,
        "media_type": "tv" if kind == "episode" else "movie",
    }


def _strip_prefix(value: str) -> str:
    text = value.strip()
    lowered = normalize_text(text)
    for prefix in SOURCE_PREFIXES:
        needle = normalize_text(prefix)
        if lowered.startswith(needle):
            return text[len(prefix) :].strip(" -_") if text.lower().startswith(prefix.lower()) else text
    # Prefixes in filenames are often joined with underscores, already turned into spaces.
    for prefix in SOURCE_PREFIXES:
        if lowered.startswith(normalize_text(prefix)):
            parts = text.split()
            drop = len(normalize_text(prefix).split())
            return " ".join(parts[drop:]).strip()
    return text


def _year_of(item: dict[str, Any]) -> int | None:
    raw = item.get("release_date") or item.get("first_air_date") or ""
    if isinstance(raw, str) and len(raw) >= 4 and raw[:4].isdigit():
        return int(raw[:4])
    return None


def _names(item: dict[str, Any]) -> list[str]:
    values = [
        item.get("title"),
        item.get("name"),
        item.get("original_title"),
        item.get("original_name"),
    ]
    return [normalize_text(str(value)) for value in values if value]


def pick_tmdb(query: str, year: int | None, media_type: str, results: list[dict[str, Any]]) -> dict[str, Any] | None:
    needle = normalize_text(query)
    if not needle:
        return None
    ranked: list[tuple[int, dict[str, Any]]] = []
    for item in results:
        score = 0
        names = _names(item)
        if any(name == needle for name in names):
            score += 8
        elif any(needle in name or name in needle for name in names if name):
            score += 4
        else:
            tokens = [token for token in needle.split() if len(token) > 2]
            score += sum(1 for token in tokens if any(token in name for name in names))
        if item.get("media_type") == media_type:
            score += 3
        item_year = _year_of(item)
        if year and item_year == year:
            score += 3
        if score >= 4:
            ranked.append((score, item))
    if not ranked:
        return None
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return ranked[0][1]


class ChannelMapper:
    def __init__(self, settings: Any, conn: Any, telegram: Any, tmdb: Any, catalog: Any) -> None:
        self.settings = settings
        self.conn = conn
        self.telegram = telegram
        self.tmdb = tmdb
        self.catalog = catalog
        self._job: asyncio.Task[None] | None = None
        self._http = httpx.AsyncClient(timeout=60.0)
        self._tmdb_cache: dict[str, list[dict[str, Any]]] = {}

    def status(self) -> dict[str, Any]:
        config = get_channel_map_config(self.conn)
        maps = list_channel_maps(self.conn)
        running = bool(self._job and not self._job.done())
        return {
            "sources": config["sources"],
            "interval_hours": config["interval_hours"],
            "running": running,
            "channels": maps,
            "counts": channel_map_counts(self.conn),
        }

    def files(self, query: str = "", status: str = "all", limit: int = 40, offset: int = 0) -> dict[str, Any]:
        payload = list_channel_map_files(self.conn, query=query, status=status, limit=limit, offset=offset)
        for item in payload["items"]:
            item["belongs"] = bool(item.get("belongs"))
        payload["counts"] = channel_map_counts(self.conn)
        return payload

    def save(self, sources: list[str], interval_hours: int) -> dict[str, Any]:
        save_channel_map_config(self.conn, sources, interval_hours)
        return self.status()

    def start(self, full: bool = False) -> dict[str, Any]:
        if self._job and not self._job.done():
            return self.status()
        self._job = asyncio.create_task(self._run(full=full))
        return self.status()

    async def scheduler(self) -> None:
        while True:
            try:
                config = get_channel_map_config(self.conn)
                if config["sources"] and config["interval_hours"] > 0 and not (self._job and not self._job.done()):
                    if self._update_due(config["interval_hours"]):
                        self.start(full=False)
            except Exception:
                pass
            await asyncio.sleep(60)

    def _update_due(self, interval_hours: int) -> bool:
        maps = {item["source_ref"]: item for item in list_channel_maps(self.conn)}
        config = get_channel_map_config(self.conn)
        now = datetime.now(timezone.utc)
        for source_ref in config["sources"]:
            item = maps.get(source_ref)
            stamp = (item or {}).get("last_update_at") or (item or {}).get("last_full_at")
            if not stamp:
                return True
            try:
                previous = datetime.fromisoformat(stamp)
            except ValueError:
                return True
            if (now - previous).total_seconds() >= interval_hours * 3600:
                return True
        return False

    async def lookup(
        self,
        media_type: str,
        tmdb_id: int,
        season: int | None,
        episode: int | None,
    ) -> list[dict[str, Any]]:
        config = get_channel_map_config(self.conn)
        if not config["sources"]:
            return []
        sources = await self.telegram.ensure_sources()
        selected = []
        for source in sources:
            if self._source_selected(source, config["sources"]):
                selected.append(source)
        if not selected:
            return []
        rows = lookup_channel_files(
            self.conn,
            media_type,
            tmdb_id,
            [source.peer_id for source in selected],
            season=season,
            episode=episode,
        )
        by_peer = {source.peer_id: source for source in selected}
        hits = []
        for row in rows:
            source = by_peer.get(int(row["peer_id"]))
            if source is None:
                continue
            hits.append(
                {
                    "source_key": source.key,
                    "source_title": source.title,
                    "message_id": row["message_id"],
                    "date": row.get("message_date"),
                    "caption": row.get("caption"),
                    "file_name": row.get("file_name"),
                    "mime_type": row.get("mime_type"),
                    "size_bytes": row.get("size_bytes"),
                    "duration": row.get("duration"),
                    "width": row.get("width"),
                    "height": row.get("height"),
                    "season": row.get("season"),
                    "episode": row.get("episode"),
                    "episode_name": row.get("episode_name"),
                    "quality": row.get("quality") or "unknown",
                    "year": row.get("year"),
                    "kind": row.get("kind") or ("movie" if media_type == "movie" else "episode"),
                    "belongs": True,
                    "playback_path": f"/api/playback/{source.key}/{row['message_id']}",
                }
            )
        return hits

    def _source_selected(self, source: Any, refs: list[str]) -> bool:
        candidates = {str(source.peer_id), f"-100{source.peer_id}"}
        if source.username:
            candidates.update({source.username, f"@{source.username}"})
        return any(ref in candidates for ref in refs)

    async def _run(self, full: bool) -> None:
        config = get_channel_map_config(self.conn)
        try:
            sources = await self.telegram.ensure_sources()
        except Exception as exc:
            for source_ref in config["sources"]:
                upsert_channel_map(self.conn, {"source_ref": source_ref, "status": "error", "error": str(exc)})
            return
        for source_ref in config["sources"]:
            source = next((item for item in sources if self._source_selected(item, [source_ref])), None)
            if source is None:
                upsert_channel_map(
                    self.conn,
                    {"source_ref": source_ref, "status": "error", "error": "הערוץ לא נמצא ברשימת המקורות השמורה"},
                )
                continue
            try:
                await self._scan_source(source, source_ref, full=full)
                await self._map_pending(source.peer_id)
                file_count, mapped_count = count_channel_files(self.conn, source.peer_id)
                current = next(item for item in list_channel_maps(self.conn) if item["source_ref"] == source_ref)
                upsert_channel_map(
                    self.conn,
                    {
                        "source_ref": source_ref,
                        "peer_id": source.peer_id,
                        "title": source.title,
                        "status": "ready",
                        "scan_cursor": 0,
                        "file_count": file_count,
                        "mapped_count": mapped_count,
                        "last_update_at": _now(),
                        "last_full_at": _now() if full or not current.get("last_full_at") else current.get("last_full_at"),
                        "error": None,
                    },
                )
            except Exception as exc:
                upsert_channel_map(
                    self.conn,
                    {"source_ref": source_ref, "status": "error", "error": str(exc), "title": source.title, "peer_id": source.peer_id},
                )
        clear_source_cache(self.conn)

    async def _scan_source(self, source: Any, source_ref: str, full: bool) -> None:
        client = self.telegram.client
        if client is None:
            raise RuntimeError("חסרים מפתחות טלגרם")
        current = next((item for item in list_channel_maps(self.conn) if item["source_ref"] == source_ref), None)
        resume = bool(current and current.get("status") == "scanning" and int(current.get("scan_cursor") or 0) > 0)
        incremental = bool(current and current.get("last_full_at") and not full and not resume)
        upsert_channel_map(
            self.conn,
            {
                "source_ref": source_ref,
                "peer_id": source.peer_id,
                "title": source.title,
                "status": "updating" if incremental else "scanning",
                "error": None,
            },
        )
        seen: set[int] = set()
        kwargs: dict[str, Any] = {}
        if incremental:
            kwargs["min_id"] = int(current.get("last_message_id") or 0)
        elif resume:
            kwargs["offset_id"] = int(current.get("scan_cursor") or 0)
        max_id = int((current or {}).get("last_message_id") or 0)
        while True:
            try:
                async for message in client.iter_messages(source.entity, **kwargs):
                    max_id = max(max_id, int(message.id))
                    record = self._video_record(source, source_ref, message)
                    if record:
                        seen.add(int(message.id))
                        upsert_channel_file(self.conn, record)
                    if not incremental:
                        upsert_channel_map(
                            self.conn,
                            {
                                "source_ref": source_ref,
                                "scan_cursor": int(message.id),
                                "last_message_id": max_id,
                                "file_count": count_channel_files(self.conn, source.peer_id)[0],
                            },
                        )
                break
            except FloodWaitError as exc:
                await asyncio.sleep(min(int(exc.seconds), 30) + 1)
        upsert_channel_map(self.conn, {"source_ref": source_ref, "last_message_id": max_id, "scan_cursor": 0})
        if not incremental and not resume:
            delete_missing_channel_files(self.conn, source.peer_id, seen)
            if full:
                reset_channel_mapping(self.conn, source.peer_id)
        elif resume:
            # A resumed scan only saw the tail. Keep earlier rows and finish without deleting.
            pass

    def _video_record(self, source: Any, source_ref: str, message: Any) -> dict[str, Any] | None:
        if not self.telegram._is_media(message):
            return None
        document = getattr(message, "document", None)
        video = None
        for attribute in getattr(document, "attributes", None) or []:
            if isinstance(attribute, DocumentAttributeVideo):
                video = attribute
                break
        file_name = self.telegram._filename(message)
        caption = (message.message or "")[:400]
        parts = release_parts(file_name, caption)
        parts["quality"] = infer_quality(file_name, caption, getattr(document, "size", None), parts.get("quality"))
        return {
            "peer_id": source.peer_id,
            "message_id": message.id,
            "source_ref": source_ref,
            "document_id": getattr(document, "id", None),
            "file_name": file_name,
            "caption": caption,
            "mime_type": getattr(document, "mime_type", None),
            "size_bytes": getattr(document, "size", None),
            "duration": getattr(video, "duration", None),
            "width": getattr(video, "w", None),
            "height": getattr(video, "h", None),
            "message_date": message.date.isoformat() if message.date else None,
            **parts,
        }

    async def _map_pending(self, peer_id: int) -> None:
        upsert_channel_map(
            self.conn,
            {"source_ref": self._ref_for_peer(peer_id), "status": "mapping"},
        )
        while True:
            batch = list_unmapped_channel_files(self.conn, peer_id, MAP_BATCH)
            if not batch:
                return
            prepared = []
            for row in batch:
                prepared.append(await self._heuristic_map(row))
            reviewed = await self._review_with_ai(prepared)
            for item in reviewed:
                item["mapped_at"] = _now()
                upsert_channel_file(self.conn, item)

    def _ref_for_peer(self, peer_id: int) -> str:
        for item in list_channel_maps(self.conn):
            if int(item.get("peer_id") or 0) == int(peer_id):
                return item["source_ref"]
        return str(peer_id)

    async def _heuristic_map(self, row: dict[str, Any]) -> dict[str, Any]:
        query = row.get("parsed_title") or ""
        results = await self._search(query)
        chosen = pick_tmdb(query, row.get("year"), row.get("media_type") or "movie", results)
        mapped = dict(row)
        mapped["candidates"] = [
            {
                "tmdb_id": item.get("id"),
                "media_type": item.get("media_type"),
                "title": item.get("title") or item.get("name"),
                "year": _year_of(item),
            }
            for item in results[:5]
        ]
        if chosen:
            mapped["belongs"] = True
            mapped["tmdb_id"] = chosen.get("id")
            mapped["media_type"] = chosen.get("media_type") or mapped.get("media_type")
            mapped["tmdb_title"] = chosen.get("title") or chosen.get("name")
            mapped["kind"] = "movie" if mapped["media_type"] == "movie" else "episode"
            mapped["matcher"] = "fallback"
            if mapped["kind"] == "episode" and mapped.get("tmdb_id") and mapped.get("season") and mapped.get("episode"):
                mapped["episode_name"] = await self._episode_name(
                    int(mapped["tmdb_id"]), int(mapped["season"]), int(mapped["episode"]), mapped.get("episode_name")
                )
        else:
            mapped["belongs"] = False
            mapped["matcher"] = "fallback"
        return mapped

    async def _episode_name(self, tmdb_id: int, season: int, episode: int, fallback: str | None) -> str | None:
        try:
            details = await self.catalog.get_season(tmdb_id, season)
        except Exception:
            return fallback
        for item in (details.get("payload") or {}).get("episodes") or []:
            if int(item.get("episode_number") or 0) == episode:
                return item.get("name") or fallback
        return fallback

    async def _search(self, query: str) -> list[dict[str, Any]]:
        key = normalize_text(query)
        if not key:
            return []
        if key not in self._tmdb_cache:
            try:
                self._tmdb_cache[key] = await self.tmdb.search_multi(query)
            except Exception:
                self._tmdb_cache[key] = []
        return self._tmdb_cache[key]

    async def _review_with_ai(self, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.settings.gemini_api_key or (self.settings.ai_provider or "gemini") == "fallback":
            return batch
        prompt = self._prompt(batch)
        try:
            payload = await self._gemini(prompt)
        except Exception:
            return batch
        by_id = {str(item.get("id")): item for item in payload.get("files") or []}
        reviewed = []
        for row in batch:
            ai = by_id.get(f"{row['peer_id']}:{row['message_id']}")
            reviewed.append(await self._apply_ai(row, ai) if ai else row)
        return reviewed

    def _prompt(self, batch: list[dict[str, Any]]) -> str:
        files = []
        for row in batch:
            files.append(
                {
                    "id": f"{row['peer_id']}:{row['message_id']}",
                    "file_name": row.get("file_name"),
                    "caption": row.get("caption"),
                    "parsed_title": row.get("parsed_title"),
                    "episode_name": row.get("episode_name"),
                    "year": row.get("year"),
                    "season": row.get("season"),
                    "episode": row.get("episode"),
                    "quality": row.get("quality"),
                    "kind": row.get("kind"),
                    "candidates": row.get("candidates") or [],
                }
            )
        return (
            "You map Telegram video filenames to TMDB. "
            "Return JSON only: "
            '{"files":[{"id":"...","belongs":true,"media_type":"movie|tv","tmdb_id":1,"title":"...","year":2020,'
            '"season":1,"episode":2,"episode_name":"...","quality":"1080p","kind":"movie|episode|extra|other"}]}. '
            "belongs is true only when one candidate is the same movie or series. "
            "Use the candidate tmdb_id when it matches. If none match, belongs is false and tmdb_id is null. "
            "Hebrew names like ע33_2027פ2 mean season 33 episode 2. 2027 can be a broadcast year placed between season and episode. "
            "quality must be one of 2160p, 1080p, 900p, 720p, 480p, sd, unknown. "
            "A trailer or sample is kind extra.\n"
            f"FILES:\n{json.dumps(files, ensure_ascii=False)}"
        )

    async def _apply_ai(self, row: dict[str, Any], ai: dict[str, Any]) -> dict[str, Any]:
        mapped = dict(row)
        belongs = bool(ai.get("belongs"))
        tmdb_id = ai.get("tmdb_id")
        media_type = ai.get("media_type") or mapped.get("media_type")
        if belongs and not tmdb_id and ai.get("title"):
            results = await self._search(str(ai.get("title")))
            chosen = pick_tmdb(str(ai.get("title")), ai.get("year") or mapped.get("year"), media_type, results)
            if chosen:
                tmdb_id = chosen.get("id")
                media_type = chosen.get("media_type") or media_type
                mapped["tmdb_title"] = chosen.get("title") or chosen.get("name")
        if belongs and tmdb_id:
            mapped["belongs"] = True
            mapped["tmdb_id"] = int(tmdb_id)
            mapped["media_type"] = media_type
            mapped["kind"] = ai.get("kind") or ("movie" if media_type == "movie" else "episode")
            mapped["season"] = ai.get("season") if media_type == "tv" else None
            mapped["episode"] = ai.get("episode") if media_type == "tv" else None
            mapped["year"] = ai.get("year") or mapped.get("year")
            mapped["quality"] = ai.get("quality") or mapped.get("quality")
            mapped["episode_name"] = ai.get("episode_name") or mapped.get("episode_name")
            mapped["tmdb_title"] = ai.get("title") or mapped.get("tmdb_title")
            mapped["matcher"] = "gemini"
            if mapped["kind"] == "episode" and mapped.get("season") and mapped.get("episode"):
                mapped["episode_name"] = await self._episode_name(
                    int(mapped["tmdb_id"]), int(mapped["season"]), int(mapped["episode"]), mapped.get("episode_name")
                )
        else:
            mapped["belongs"] = False
            mapped["tmdb_id"] = None
            mapped["matcher"] = "gemini"
            mapped["kind"] = "other"
        return mapped

    async def _gemini(self, prompt: str) -> dict[str, Any]:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        response = await self._http.post(
            url,
            headers={"x-goog-api-key": self.settings.gemini_api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
            },
        )
        response.raise_for_status()
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
            cleaned = re.sub(r"```$", "", cleaned).strip()
        payload = json.loads(cleaned)
        return payload if isinstance(payload, dict) else {"files": payload}

    async def aclose(self) -> None:
        await self._http.aclose()
