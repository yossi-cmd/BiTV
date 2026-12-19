from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

POC_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = POC_ROOT / "data"


def _load_env() -> None:
    load_dotenv(POC_ROOT / ".env")
    load_dotenv(POC_ROOT.parent / ".env")


def parse_source_refs(*chunks: str) -> tuple[str, ...]:
    refs: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        for part in chunk.replace("\n", ",").replace(";", ",").split(","):
            value = part.strip()
            if value and value not in seen:
                seen.add(value)
                refs.append(value)
    return tuple(refs)


@dataclass(frozen=True)
class Settings:
    telegram_api_id: int
    telegram_api_hash: str
    telegram_session_path: Path
    telegram_sources: tuple[str, ...]
    tmdb_read_token: str
    poc_query: str
    db_path: Path


def load_settings(
    *,
    require_telegram_auth: bool = True,
    require_sources: bool = True,
    require_tmdb: bool = True,
) -> Settings:
    _load_env()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    session_raw = os.getenv("TELEGRAM_SESSION_PATH", "./data/bitv.session").strip()
    session_path = Path(session_raw)
    if not session_path.is_absolute():
        session_path = (POC_ROOT / session_path).resolve()
    session_path.parent.mkdir(parents=True, exist_ok=True)

    api_id_raw = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    sources = parse_source_refs(
        os.getenv("TELEGRAM_SOURCES", ""),
        os.getenv("TELEGRAM_GROUP", ""),
        os.getenv("TELEGRAM_CHANNEL", ""),
    )
    tmdb_token = os.getenv("TMDB_READ_TOKEN", "").strip()

    if require_telegram_auth and (not api_id_raw or not api_hash):
        raise RuntimeError(
            "Missing TELEGRAM_API_ID or TELEGRAM_API_HASH. Fill poc/.env locally."
        )
    if require_sources and not sources:
        raise RuntimeError(
            "Missing Telegram sources. Fill TELEGRAM_SOURCES in poc/.env locally."
        )
    if require_tmdb and not tmdb_token:
        raise RuntimeError("Missing TMDB_READ_TOKEN. Fill poc/.env locally.")

    return Settings(
        telegram_api_id=int(api_id_raw) if api_id_raw else 0,
        telegram_api_hash=api_hash,
        telegram_session_path=session_path,
        telegram_sources=sources,
        tmdb_read_token=tmdb_token,
        poc_query=os.getenv("POC_QUERY", "Breaking Bad").strip() or "Breaking Bad",
        db_path=DATA_DIR / "bitv-poc.db",
    )


def missing_keys() -> list[str]:
    _load_env()
    missing: list[str] = []
    for key in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TMDB_READ_TOKEN"):
        if not os.getenv(key, "").strip():
            missing.append(key)
    sources = parse_source_refs(
        os.getenv("TELEGRAM_SOURCES", ""),
        os.getenv("TELEGRAM_GROUP", ""),
        os.getenv("TELEGRAM_CHANNEL", ""),
    )
    if not sources:
        missing.append("TELEGRAM_SOURCES")
    return missing
