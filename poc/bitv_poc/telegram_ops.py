from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Iterable

from telethon import TelegramClient
from telethon.errors import FloodWaitError, SessionPasswordNeededError
from telethon.tl.custom.message import Message
from telethon.tl.types import Channel, Chat, DocumentAttributeFilename, DocumentAttributeVideo

from .config import Settings
from .parse import parse_media_text


@dataclass
class SourceInfo:
    key: str
    title: str
    peer_id: int
    kind: str
    noforwards: bool
    username: str | None
    entity: Any


@dataclass
class MediaHit:
    source_key: str
    source_title: str
    message_id: int
    date: str
    text: str
    file_name: str | None
    mime_type: str | None
    size_bytes: int | None
    is_video: bool
    title_guess: str
    year: int | None
    season: int | None
    episode: int | None
    quality: str | None


def build_client(settings: Settings) -> TelegramClient:
    return TelegramClient(
        str(settings.telegram_session_path),
        settings.telegram_api_id,
        settings.telegram_api_hash,
    )


async def login_interactive(settings: Settings) -> str:
    client = build_client(settings)
    await client.connect()
    try:
        if await client.is_user_authorized():
            me = await client.get_me()
            return f"Already authorized as {getattr(me, 'username', None) or me.id}"

        phone = input("Telegram phone number in international format: ").strip()
        await client.send_code_request(phone)
        code = input("Login code from Telegram: ").strip()
        try:
            await client.sign_in(phone=phone, code=code)
        except SessionPasswordNeededError:
            password = input("Two-step verification password: ").strip()
            await client.sign_in(password=password)
        me = await client.get_me()
        return f"Authorized as {getattr(me, 'username', None) or me.id}"
    finally:
        await client.disconnect()


async def list_accessible_sources(client: TelegramClient) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    async for dialog in client.iter_dialogs():
        entity = dialog.entity
        kind = _source_kind(entity)
        if kind not in {"group", "supergroup", "channel"}:
            continue
        username = getattr(entity, "username", None)
        peer_id = int(dialog.id)
        items.append(
            {
                "title": dialog.title,
                "kind": kind,
                "username": f"@{username}" if username else None,
                "id": peer_id,
                "enter_as": f"@{username}" if username else str(peer_id),
                "noforwards": bool(getattr(entity, "noforwards", False)),
            }
        )
    return items


def _source_kind(entity: Any) -> str:
    if isinstance(entity, Channel):
        return "channel" if entity.broadcast else "supergroup"
    if isinstance(entity, Chat):
        return "group"
    return type(entity).__name__


async def resolve_sources(client: TelegramClient, refs: tuple[str, ...] | list[str]) -> list[SourceInfo]:
    sources: list[SourceInfo] = []
    for index, ref in enumerate(refs, start=1):
        sources.append(await resolve_source(client, f"source_{index}", ref))
    return sources


def _normalize_ref(ref: str) -> str | int:
    value = ref.strip()
    if value.lstrip("-").isdigit():
        return int(value)
    return value


async def _resolve_entity(client: TelegramClient, ref: str) -> Any:
    normalized = _normalize_ref(ref)
    try:
        return await client.get_entity(normalized)
    except (ValueError, TypeError):
        async for dialog in client.iter_dialogs():
            entity = dialog.entity
            username = getattr(entity, "username", None)
            candidates = {
                str(dialog.id),
                str(getattr(entity, "id", "")),
                f"-100{getattr(entity, 'id', '')}",
            }
            if username:
                candidates.add(username)
                candidates.add(f"@{username}")
            if str(ref).strip() in candidates or str(normalized) in candidates:
                return entity
        raise RuntimeError(
            f"Cannot resolve Telegram source {ref}. Run python -m bitv_poc sources and copy enter_as."
        )


async def resolve_source(client: TelegramClient, key: str, ref: str) -> SourceInfo:
    entity = await _resolve_entity(client, ref)
    noforwards = bool(getattr(entity, "noforwards", False))
    return SourceInfo(
        key=key,
        title=getattr(entity, "title", None) or str(getattr(entity, "id", ref)),
        peer_id=int(entity.id),
        kind=_source_kind(entity),
        noforwards=noforwards,
        username=getattr(entity, "username", None),
        entity=entity,
    )


def _document_filename(message: Message) -> str | None:
    document = getattr(message, "document", None)
    if not document:
        return None
    for attribute in document.attributes or []:
        if isinstance(attribute, DocumentAttributeFilename):
            return attribute.file_name
    return None


def _is_video(message: Message) -> bool:
    if message.video:
        return True
    document = getattr(message, "document", None)
    if not document:
        return False
    if (document.mime_type or "").startswith("video/"):
        return True
    return any(isinstance(attribute, DocumentAttributeVideo) for attribute in document.attributes or [])


def message_to_hit(source: SourceInfo, message: Message) -> MediaHit | None:
    file_name = _document_filename(message)
    text = message.message or ""
    if not (message.media or file_name or text):
        return None
    parsed = parse_media_text(file_name, text)
    document = getattr(message, "document", None)
    size = getattr(document, "size", None) if document else None
    mime = getattr(document, "mime_type", None) if document else None
    return MediaHit(
        source_key=source.key,
        source_title=source.title,
        message_id=message.id,
        date=message.date.isoformat() if message.date else "",
        text=text[:500],
        file_name=file_name,
        mime_type=mime,
        size_bytes=size,
        is_video=_is_video(message),
        title_guess=parsed.title_guess,
        year=parsed.year,
        season=parsed.season,
        episode=parsed.episode,
        quality=parsed.quality,
    )


async def search_source(
    client: TelegramClient,
    source: SourceInfo,
    query: str,
    limit: int = 20,
) -> list[MediaHit]:
    hits: list[MediaHit] = []
    try:
        async for message in client.iter_messages(source.entity, search=query, limit=limit):
            hit = message_to_hit(source, message)
            if hit:
                hits.append(hit)
    except FloodWaitError as exc:
        await asyncio.sleep(exc.seconds + 1)
        async for message in client.iter_messages(source.entity, search=query, limit=limit):
            hit = message_to_hit(source, message)
            if hit:
                hits.append(hit)
    return hits


async def search_both(
    client: TelegramClient,
    sources: Iterable[SourceInfo],
    query: str,
    limit: int = 20,
) -> list[MediaHit]:
    tasks = [search_source(client, source, query, limit=limit) for source in sources]
    results = await asyncio.gather(*tasks)
    merged: list[MediaHit] = []
    seen: set[tuple[str, int]] = set()
    for group in results:
        for hit in group:
            key = (hit.source_key, hit.message_id)
            if key in seen:
                continue
            seen.add(key)
            merged.append(hit)
    return merged


async def probe_partial_download(
    client: TelegramClient,
    source: SourceInfo,
    message_id: int,
    sample_bytes: int = 256 * 1024,
) -> dict[str, Any]:
    if source.noforwards:
        raise RuntimeError(
            f"Source {source.title} has content protection enabled; media download is not allowed."
        )
    message = await client.get_messages(source.entity, ids=message_id)
    if not message or not message.media:
        raise RuntimeError(f"Message {message_id} has no media.")

    downloaded = 0
    async for chunk in client.iter_download(message.media, chunk_size=64 * 1024):
        downloaded += len(chunk)
        if downloaded >= sample_bytes:
            break

    document = getattr(message, "document", None)
    return {
        "message_id": message_id,
        "source": source.title,
        "requested_sample_bytes": sample_bytes,
        "downloaded_bytes": downloaded,
        "file_size": getattr(document, "size", None),
        "mime_type": getattr(document, "mime_type", None),
        "partial_download_ok": downloaded > 0,
        "full_file_saved": False,
    }
