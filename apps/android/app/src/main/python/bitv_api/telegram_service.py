from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, AsyncIterator

from telethon import TelegramClient, utils
from telethon.errors import FileMigrateError, FloodWaitError
from telethon.errors.rpcerrorlist import FileReferenceExpiredError, FilerefUpgradeNeededError
from telethon.tl.custom.message import Message
from telethon.tl.functions.upload import GetFileRequest
from telethon.tl.types import upload
from telethon.tl.types import (
    Channel,
    Chat,
    DocumentAttributeFilename,
    DocumentAttributeVideo,
    InputMessagesFilterDocument,
    InputMessagesFilterVideo,
)

from .config import Settings
from .parse import clean_title, normalize_text, parse_media_text


@dataclass
class SourceInfo:
    key: str
    title: str
    peer_id: int
    kind: str
    noforwards: bool
    username: str | None
    entity: Any


class TelegramService:
    def __init__(self, settings: Settings, auth: Any) -> None:
        self.settings = settings
        self.auth = auth
        self._sources: list[SourceInfo] | None = None
        self._lock = asyncio.Lock()
        self._search_lock = asyncio.Semaphore(2)
        self._messages: dict[tuple[str, int], tuple[float, SourceInfo, Message]] = {}

    @property
    def client(self) -> TelegramClient | None:
        return self.auth.client

    def reset_sources(self) -> None:
        self._sources = None

    async def start(self) -> None:
        client = await self.auth.ensure_client()
        if client is None:
            return
        if not await client.is_user_authorized():
            return
        if self.settings.telegram_sources:
            await self.ensure_sources()

    async def stop(self) -> None:
        # The auth flow owns the single Telegram client and its session file.
        return

    def _kind(self, entity: Any) -> str:
        if isinstance(entity, Channel):
            return "channel" if entity.broadcast else "supergroup"
        if isinstance(entity, Chat):
            return "group"
        return type(entity).__name__

    async def _resolve_entity(self, ref: str) -> Any:
        normalized: str | int = int(ref) if ref.lstrip("-").isdigit() else ref
        try:
            return await self.client.get_entity(normalized)
        except (ValueError, TypeError):
            async for dialog in self.client.iter_dialogs():
                entity = dialog.entity
                username = getattr(entity, "username", None)
                candidates = {str(dialog.id), str(getattr(entity, "id", "")), f"-100{getattr(entity, 'id', '')}"}
                if username:
                    candidates.update({username, f"@{username}"})
                if ref in candidates or str(normalized) in candidates:
                    return entity
            raise RuntimeError(f"Cannot resolve Telegram source {ref}")

    async def ensure_sources(self) -> list[SourceInfo]:
        async with self._lock:
            if self._sources is not None:
                return self._sources
            sources: list[SourceInfo] = []
            for index, ref in enumerate(self.settings.telegram_sources, start=1):
                entity = await self._resolve_entity(ref)
                sources.append(
                    SourceInfo(
                        key=f"source_{index}",
                        title=getattr(entity, "title", None) or str(getattr(entity, "id", ref)),
                        peer_id=int(getattr(entity, "id", 0)),
                        kind=self._kind(entity),
                        noforwards=bool(getattr(entity, "noforwards", False)),
                        username=getattr(entity, "username", None),
                        entity=entity,
                    )
                )
            self._sources = sources
            return sources

    def _filename(self, message: Message) -> str | None:
        document = getattr(message, "document", None)
        if not document:
            return None
        for attribute in document.attributes or []:
            if isinstance(attribute, DocumentAttributeFilename):
                return attribute.file_name
        return None

    def _is_media(self, message: Message) -> bool:
        if message.video:
            return True
        document = getattr(message, "document", None)
        if not document:
            return False
        mime = document.mime_type or ""
        if mime.startswith("video/"):
            return True
        return any(isinstance(attr, DocumentAttributeVideo) for attr in document.attributes or [])

    def _hit(self, source: SourceInfo, message: Message) -> dict[str, Any] | None:
        if not self._is_media(message):
            return None
        file_name = self._filename(message)
        text = message.message or ""
        parsed = parse_media_text(file_name, text)
        document = getattr(message, "document", None)
        return {
            "source_key": source.key,
            "source_title": source.title,
            "message_id": message.id,
            "date": message.date.isoformat() if message.date else None,
            "caption": text[:400],
            "file_name": file_name,
            "mime_type": getattr(document, "mime_type", None),
            "size_bytes": getattr(document, "size", None),
            "season": parsed.season,
            "episode": parsed.episode,
            "quality": parsed.quality,
            "year": parsed.year,
            "playback_path": f"/api/playback/{source.key}/{message.id}",
        }

    async def _search_source(self, source: SourceInfo, query: str, limit: int) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = []
        filters = [InputMessagesFilterDocument(), InputMessagesFilterVideo(), None]
        seen: set[int] = set()
        async with self._search_lock:
            for flt in filters:
                for attempt in range(3):
                    try:
                        async for message in self.client.iter_messages(
                            source.entity, search=query, filter=flt, limit=limit
                        ):
                            if message.id in seen:
                                continue
                            hit = self._hit(source, message)
                            if hit:
                                seen.add(message.id)
                                hits.append(hit)
                        break
                    except FloodWaitError as exc:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(min(int(exc.seconds), 20) + 1)
        return hits

    def _score(self, hit: dict[str, Any], titles: list[str], year: int | None, season: int | None, episode: int | None) -> int:
        haystack = normalize_text(" ".join(part for part in [hit.get("file_name"), hit.get("caption")] if part))
        score = 0
        for title in titles:
            needle = normalize_text(title)
            if needle and needle in haystack:
                score += 8
            else:
                tokens = [token for token in needle.split() if len(token) > 2]
                score += sum(1 for token in tokens if token in haystack)
        if year and hit.get("year") == year:
            score += 3
        if season is not None and hit.get("season") == season:
            score += 4
        if episode is not None and hit.get("episode") == episode:
            score += 4
        if hit.get("mime_type"):
            score += 1
        return score

    async def search_title(
        self,
        *,
        titles: list[str],
        year: int | None = None,
        season: int | None = None,
        episode: int | None = None,
        season_numbers: list[int] | None = None,
        limit: int = 250,
    ) -> list[dict[str, Any]]:
        sources = await self.ensure_sources()
        queries = []
        for title in titles:
            value = clean_title(title or "")
            if value and value not in queries:
                queries.append(value)
        if season is None and season_numbers:
            extra = []
            for title in list(queries):
                for number in season_numbers:
                    extra.extend([f"{title} ע{number}", f"{title} {number}-", f"{title} עונה {number}"])
            for query in extra:
                if query not in queries:
                    queries.append(query)
        if season is not None and episode is not None:
            extra = []
            for title in list(queries):
                extra.extend(
                    [
                        f"{title} ע{season}פ{episode}",
                        f"{title} S{season:02d}E{episode:02d}",
                        f"{title} עונה {season} פרק {episode}",
                    ]
                )
            for query in extra:
                if query not in queries:
                    queries.append(query)
        elif season is not None:
            extra = []
            for title in list(queries):
                extra.extend([f"{title} ע{season}", f"{title} עונה {season}"])
            for query in extra:
                if query not in queries:
                    queries.append(query)
        tasks = [
            self._search_source(source, query, limit)
            for source in sources
            for query in queries
        ]
        groups = await asyncio.gather(*tasks) if tasks else []
        merged: dict[tuple[str, int], dict[str, Any]] = {}
        for group in groups:
            for hit in group:
                key = (hit["source_key"], hit["message_id"])
                merged[key] = hit
        ranked = []
        for hit in merged.values():
            score = self._score(hit, titles, year, season, episode)
            ranked.append({**hit, "score": score})
        ranked.sort(key=lambda item: item["score"], reverse=True)
        return ranked

    async def get_message(self, source_key: str, message_id: int) -> tuple[SourceInfo, Message]:
        cached = self._messages.get((source_key, message_id))
        if cached and time.monotonic() - cached[0] < 90:
            return cached[1], cached[2]
        sources = await self.ensure_sources()
        source = next((item for item in sources if item.key == source_key), None)
        if source is None:
            raise RuntimeError("Unknown source")
        if source.noforwards:
            raise RuntimeError("Content protection is enabled for this source")
        message = await self.client.get_messages(source.entity, ids=message_id)
        if not message or not message.media:
            raise RuntimeError("Media message not found")
        self._messages[(source_key, message_id)] = (time.monotonic(), source, message)
        return source, message

    async def iter_media(self, message: Message, offset: int = 0) -> AsyncIterator[bytes]:
        # 512KB matches Telegram's direct download size. Two requests stay in
        # flight so the next chunk is already downloading while this one is sent.
        aligned = offset - (offset % 4096)
        skip = offset - aligned
        produced = False
        try:
            async for chunk in self._iter_pipelined(message, aligned):
                if skip:
                    if len(chunk) <= skip:
                        skip -= len(chunk)
                        continue
                    chunk = chunk[skip:]
                    skip = 0
                if not chunk:
                    continue
                produced = True
                yield chunk
        except Exception:
            self._messages.clear()
            if produced:
                raise
            async for chunk in self.client.iter_download(
                message.media,
                offset=offset,
                chunk_size=512 * 1024,
                request_size=512 * 1024,
            ):
                yield chunk

    async def _iter_pipelined(self, message: Message, offset: int) -> AsyncIterator[bytes]:
        client = self.client
        if client is None:
            raise RuntimeError("חסרים מפתחות טלגרם")
        _dc_id, location = utils.get_input_location(message)
        document = getattr(message, "document", None)
        file_size = int(getattr(document, "size", 0) or 0)
        chunk_size = 512 * 1024
        pending: dict[int, asyncio.Task[bytes]] = {}
        next_offset = offset
        expected = offset
        try:
            while True:
                while len(pending) < 2 and (file_size <= 0 or next_offset < file_size):
                    pending[next_offset] = asyncio.create_task(self._download_part(location, next_offset, chunk_size))
                    next_offset += chunk_size
                if expected not in pending:
                    break
                task = pending.pop(expected)
                data = await task
                if not data:
                    break
                yield data
                if len(data) < chunk_size:
                    break
                expected += chunk_size
        finally:
            for task in pending.values():
                task.cancel()
            if pending:
                await asyncio.gather(*pending.values(), return_exceptions=True)

    async def _download_part(self, location: Any, offset: int, limit: int) -> bytes:
        client = self.client
        if client is None:
            raise RuntimeError("חסרים מפתחות טלגרם")
        while True:
            try:
                result = await client(GetFileRequest(location, offset=offset, limit=limit))
            except FloodWaitError as exc:
                await asyncio.sleep(int(getattr(exc, "seconds", 1)) + 1)
                continue
            if isinstance(result, upload.FileCdnRedirect):
                raise RuntimeError("cdn redirect")
            return bytes(result.bytes or b"")
