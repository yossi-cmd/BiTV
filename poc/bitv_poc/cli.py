from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict

from .config import load_settings, missing_keys
from .db import connect, count_titles, get_title_by_tmdb, upsert_title
from .telegram_ops import (
    SourceInfo,
    build_client,
    list_accessible_sources,
    login_interactive,
    probe_partial_download,
    resolve_sources,
    search_both,
)
from .tmdb import fetch_details, normalize_details, search_multi


def source_to_dict(source: SourceInfo) -> dict:
    return {
        "key": source.key,
        "title": source.title,
        "peer_id": source.peer_id,
        "kind": source.kind,
        "noforwards": source.noforwards,
        "username": source.username,
    }


def _print(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


async def cmd_doctor() -> int:
    missing = missing_keys()
    _print(
        {
            "ok": not missing,
            "missing_keys": missing,
            "note": "Fill poc/.env locally. Do not paste secrets into chat.",
        }
    )
    return 0 if not missing else 1


async def cmd_login() -> int:
    settings = load_settings(require_sources=False, require_tmdb=False)
    status = await login_interactive(settings)
    _print({"status": status, "session_path": str(settings.telegram_session_path)})
    return 0


async def cmd_sources() -> int:
    settings = load_settings(require_sources=False, require_tmdb=False)
    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run: python -m bitv_poc login")
        items = await list_accessible_sources(client)
        _print(
            {
                "count": len(items),
                "hint": "Copy enter_as values into TELEGRAM_SOURCES, separated by commas.",
                "sources": items,
            }
        )
        return 0
    finally:
        await client.disconnect()


async def cmd_inspect() -> int:
    settings = load_settings(require_tmdb=False)
    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run: python -m bitv_poc login")
        sources = await resolve_sources(client, settings.telegram_sources)
        _print({"source_count": len(sources), "sources": [source_to_dict(source) for source in sources]})
        if any(source.noforwards for source in sources):
            return 2
        return 0
    finally:
        await client.disconnect()


async def cmd_search(query: str, limit: int) -> int:
    settings = load_settings(require_tmdb=False)
    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run: python -m bitv_poc login")
        sources = await resolve_sources(client, settings.telegram_sources)
        hits = await search_both(client, sources, query, limit=limit)
        _print(
            {
                "query": query,
                "sources": [source_to_dict(source) for source in sources],
                "hit_count": len(hits),
                "hits": [asdict(hit) for hit in hits],
            }
        )
        return 0
    finally:
        await client.disconnect()


async def cmd_metadata(query: str) -> int:
    settings = load_settings(require_telegram_auth=False, require_sources=False)
    results = search_multi(settings.tmdb_read_token, query)
    if not results:
        _print({"query": query, "results": []})
        return 1
    top = results[0]
    media_type = top["media_type"]
    tmdb_id = int(top["id"])
    conn = connect(settings.db_path)
    cached = get_title_by_tmdb(conn, media_type, tmdb_id)
    if cached:
        _print(
            {
                "query": query,
                "cache": "hit",
                "title": dict(cached),
                "stored_titles": count_titles(conn),
            }
        )
        return 0
    details = fetch_details(settings.tmdb_read_token, media_type, tmdb_id)
    record = normalize_details(media_type, details)
    row_id = upsert_title(conn, record)
    _print(
        {
            "query": query,
            "cache": "miss",
            "saved_id": row_id,
            "record": record,
            "stored_titles": count_titles(conn),
        }
    )
    return 0


async def cmd_probe(query: str) -> int:
    settings = load_settings(require_tmdb=False)
    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run: python -m bitv_poc login")
        sources = await resolve_sources(client, settings.telegram_sources)
        source_map = {source.key: source for source in sources}
        hits = await search_both(client, sources, query, limit=20)
        media_hits = [hit for hit in hits if hit.is_video or hit.file_name]
        if not media_hits:
            _print({"query": query, "error": "No media hits found", "hits": [asdict(hit) for hit in hits]})
            return 1
        chosen = media_hits[0]
        probe = await probe_partial_download(
            client,
            source_map[chosen.source_key],
            chosen.message_id,
        )
        _print({"query": query, "chosen": asdict(chosen), "probe": probe})
        return 0 if probe["partial_download_ok"] else 1
    finally:
        await client.disconnect()


async def cmd_run(query: str | None) -> int:
    settings = load_settings()
    query = query or settings.poc_query
    report: dict[str, object] = {"query": query, "steps": {}}

    metadata_status = await cmd_metadata(query)
    report["steps"]["metadata"] = "ok" if metadata_status == 0 else "failed"

    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized. Run: python -m bitv_poc login")
        sources = await resolve_sources(client, settings.telegram_sources)
        report["steps"]["sources"] = [source_to_dict(source) for source in sources]
        hits = await search_both(client, sources, query, limit=20)
        report["steps"]["search_hit_count"] = len(hits)
        report["steps"]["search_hits"] = [asdict(hit) for hit in hits[:10]]
        media_hits = [hit for hit in hits if hit.is_video or hit.file_name]
        if media_hits:
            chosen = media_hits[0]
            source = next(item for item in sources if item.key == chosen.source_key)
            report["steps"]["media_probe"] = await probe_partial_download(
                client, source, chosen.message_id
            )
        else:
            report["steps"]["media_probe"] = {"skipped": "no media hits"}
    finally:
        await client.disconnect()

    conn = connect(settings.db_path)
    report["stored_titles"] = count_titles(conn)
    _print(report)
    return 0 if metadata_status == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BiTV local proof of concept")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check local env keys without printing secrets")
    sub.add_parser("login", help="Interactive Telegram user login")
    sub.add_parser("sources", help="List groups and channels this account can access")
    sub.add_parser("inspect", help="Verify access to every configured Telegram source")
    search = sub.add_parser("search", help="Search historical messages in all configured sources")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=20)
    metadata = sub.add_parser("metadata", help="Fetch TMDB metadata and store it locally")
    metadata.add_argument("query")
    probe = sub.add_parser("probe", help="Partially download one matching media file")
    probe.add_argument("query")
    run = sub.add_parser("run", help="Run the full PoC flow")
    run.add_argument("query", nargs="?")
    return parser


async def dispatch(args: argparse.Namespace) -> int:
    if args.command == "doctor":
        return await cmd_doctor()
    if args.command == "login":
        return await cmd_login()
    if args.command == "sources":
        return await cmd_sources()
    if args.command == "inspect":
        return await cmd_inspect()
    if args.command == "search":
        return await cmd_search(args.query, args.limit)
    if args.command == "metadata":
        return await cmd_metadata(args.query)
    if args.command == "probe":
        return await cmd_probe(args.query)
    if args.command == "run":
        return await cmd_run(args.query)
    raise RuntimeError(f"Unknown command: {args.command}")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        raise SystemExit(asyncio.run(dispatch(args)))
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        _print({"ok": False, "error": str(exc)})
        raise SystemExit(1)
