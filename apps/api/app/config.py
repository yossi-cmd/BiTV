from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT / "data"


def _load_env() -> None:
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / "poc" / ".env")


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
    db_path: Path
    api_host: str
    api_port: int
    web_origin: str
    gemini_api_key: str
    gemini_model: str
    ai_provider: str
    opensubtitles_api_key: str
    subdl_api_key: str
    wyzie_api_key: str


def load_settings() -> Settings:
    _load_env()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    session_raw = os.getenv("TELEGRAM_SESSION_PATH", "./poc/data/bitv.session").strip()
    session_path = Path(session_raw)
    if not session_path.is_absolute():
        session_path = (ROOT / session_path).resolve()

    api_id = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    token = os.getenv("TMDB_READ_TOKEN", "").strip()
    if not api_id or not api_hash:
        raise RuntimeError("Missing TELEGRAM_API_ID or TELEGRAM_API_HASH")
    if not token:
        raise RuntimeError("Missing TMDB_READ_TOKEN")

    return Settings(
        telegram_api_id=int(api_id),
        telegram_api_hash=api_hash,
        telegram_session_path=session_path,
        telegram_sources=parse_source_refs(
            os.getenv("TELEGRAM_SOURCES", ""),
            os.getenv("TELEGRAM_GROUP", ""),
            os.getenv("TELEGRAM_CHANNEL", ""),
        ),
        tmdb_read_token=token,
        db_path=DATA_DIR / "bitv.db",
        api_host=os.getenv("API_HOST", "0.0.0.0"),
        api_port=int(os.getenv("API_PORT", "8090")),
        web_origin=os.getenv("WEB_ORIGIN", "http://127.0.0.1:3000"),
        gemini_api_key=(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        ai_provider=os.getenv("AI_PROVIDER", "gemini").strip().lower() or "gemini",
        opensubtitles_api_key=os.getenv("OPENSUBTITLES_API_KEY", "").strip(),
        subdl_api_key=os.getenv("SUBDL_API_KEY", "").strip(),
        wyzie_api_key=os.getenv("WYZIE_API_KEY", "").strip(),
    )
