from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SECRET_KEYS = (
    "TELEGRAM_API_ID",
    "TELEGRAM_API_HASH",
    "TMDB_READ_TOKEN",
    "GEMINI_API_KEY",
    "OPENSUBTITLES_API_KEY",
    "SUBDL_API_KEY",
    "WYZIE_API_KEY",
)

PUBLIC_KEYS = (
    "GEMINI_MODEL",
    "AI_PROVIDER",
    "TELEGRAM_SOURCES",
)

ALL_KEYS = SECRET_KEYS + PUBLIC_KEYS

DEFAULTS = {
    "GEMINI_MODEL": "gemini-3.5-flash-lite",
    "AI_PROVIDER": "gemini",
    "TELEGRAM_SOURCES": "",
}


def data_dir() -> Path:
    raw = os.environ.get("BITV_DATA_DIR") or os.environ.get("HOME") or "."
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = data_dir()


def settings_path() -> Path:
    return DATA_DIR / "settings.json"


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


def load_raw() -> dict[str, str]:
    path = settings_path()
    values = {key: DEFAULTS.get(key, "") for key in ALL_KEYS}
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        if isinstance(payload, dict):
            for key in ALL_KEYS:
                if key in payload and payload[key] is not None:
                    values[key] = str(payload[key]).strip()
    return values


def save_raw(values: dict[str, str]) -> dict[str, str]:
    current = load_raw()
    for key in ALL_KEYS:
        if key not in values:
            continue
        incoming = str(values.get(key) or "").strip()
        if key in SECRET_KEYS and not incoming:
            continue
        current[key] = incoming
    settings_path().write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def public_settings() -> dict[str, Any]:
    values = load_raw()
    secrets = {key: bool(values.get(key)) for key in SECRET_KEYS}
    ready = bool(values.get("TELEGRAM_API_ID") and values.get("TELEGRAM_API_HASH") and values.get("TMDB_READ_TOKEN"))
    return {
        "ready": ready,
        "secrets": secrets,
        "gemini_model": values.get("GEMINI_MODEL") or DEFAULTS["GEMINI_MODEL"],
        "ai_provider": values.get("AI_PROVIDER") or DEFAULTS["AI_PROVIDER"],
        "telegram_sources": list(parse_source_refs(values.get("TELEGRAM_SOURCES", ""))),
    }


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
    values = load_raw()
    api_id = values.get("TELEGRAM_API_ID", "").strip()
    session_path = DATA_DIR / "bitv.session"
    return Settings(
        telegram_api_id=int(api_id) if api_id.isdigit() else 0,
        telegram_api_hash=values.get("TELEGRAM_API_HASH", "").strip(),
        telegram_session_path=session_path,
        telegram_sources=parse_source_refs(values.get("TELEGRAM_SOURCES", "")),
        tmdb_read_token=values.get("TMDB_READ_TOKEN", "").strip(),
        db_path=DATA_DIR / "bitv.db",
        api_host="127.0.0.1",
        api_port=int(os.environ.get("BITV_API_PORT", "18090")),
        web_origin="http://127.0.0.1",
        gemini_api_key=values.get("GEMINI_API_KEY", "").strip(),
        gemini_model=values.get("GEMINI_MODEL", "").strip() or DEFAULTS["GEMINI_MODEL"],
        ai_provider=values.get("AI_PROVIDER", "").strip().lower() or DEFAULTS["AI_PROVIDER"],
        opensubtitles_api_key=values.get("OPENSUBTITLES_API_KEY", "").strip(),
        subdl_api_key=values.get("SUBDL_API_KEY", "").strip(),
        wyzie_api_key=values.get("WYZIE_API_KEY", "").strip(),
    )
