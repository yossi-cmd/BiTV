from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

from .paths import ENV_EXAMPLE_PATH, ENV_PATH, POC_ENV_PATH, SESSION_PATH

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
    "TELEGRAM_SESSION_PATH",
    "TELEGRAM_SOURCES",
    "TELEGRAM_GROUP",
    "TELEGRAM_CHANNEL",
    "API_HOST",
    "API_PORT",
    "WEB_ORIGIN",
    "AI_PROVIDER",
    "GEMINI_MODEL",
    "POC_QUERY",
)

ALL_KEYS = SECRET_KEYS + PUBLIC_KEYS

DEFAULTS = {
    "TELEGRAM_SESSION_PATH": "./poc/data/bitv.session",
    "API_HOST": "0.0.0.0",
    "API_PORT": "8090",
    "WEB_ORIGIN": "http://127.0.0.1:3000",
    "AI_PROVIDER": "gemini",
    "GEMINI_MODEL": "gemini-3.5-flash-lite",
    "POC_QUERY": "Breaking Bad",
}

REQUIRED_TO_START = ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TMDB_READ_TOKEN", "TELEGRAM_SOURCES")


def _read_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values = dotenv_values(path)
    return {key: (value or "").strip() for key, value in values.items() if key}


def load_values() -> dict[str, str]:
    merged = dict(DEFAULTS)
    merged.update(_read_file(ENV_EXAMPLE_PATH))
    merged.update(_read_file(POC_ENV_PATH))
    merged.update(_read_file(ENV_PATH))
    for key, value in DEFAULTS.items():
        merged.setdefault(key, value)
        if not merged.get(key):
            merged[key] = value
    return merged


def apply_to_environ(values: dict[str, str] | None = None) -> dict[str, str]:
    current = values or load_values()
    for key, value in current.items():
        if value:
            os.environ[key] = value
    return current


def public_settings() -> dict[str, object]:
    values = load_values()
    secrets = {
        key: {
            "set": bool(values.get(key, "").strip()),
        }
        for key in SECRET_KEYS
    }
    public = {key: values.get(key, "") for key in PUBLIC_KEYS}
    missing = missing_start_keys(values)
    return {
        "secrets": secrets,
        "public": public,
        "missing": missing,
        "ready": not missing,
        "session_exists": SESSION_PATH.exists(),
    }


def missing_start_keys(values: dict[str, str] | None = None) -> list[str]:
    current = values or load_values()
    missing: list[str] = []
    for key in REQUIRED_TO_START:
        if not current.get(key, "").strip():
            missing.append(key)
    return missing


def _quote(value: str) -> str:
    if value == "":
        return ""
    if any(char in value for char in ' \n#"\'\\'):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _render(values: dict[str, str], session_path: str) -> str:
    lines = [
        "# Local BiTV settings. Do not commit this file.",
        "# Never paste these values into chat.",
        "",
        f"TELEGRAM_API_ID={_quote(values.get('TELEGRAM_API_ID', ''))}",
        f"TELEGRAM_API_HASH={_quote(values.get('TELEGRAM_API_HASH', ''))}",
        f"TELEGRAM_SESSION_PATH={session_path}",
        "",
        "# Comma-separated usernames, invite links, or numeric ids.",
        f"TELEGRAM_SOURCES={_quote(values.get('TELEGRAM_SOURCES', ''))}",
        f"TELEGRAM_GROUP={_quote(values.get('TELEGRAM_GROUP', ''))}",
        f"TELEGRAM_CHANNEL={_quote(values.get('TELEGRAM_CHANNEL', ''))}",
        "",
        f"TMDB_READ_TOKEN={_quote(values.get('TMDB_READ_TOKEN', ''))}",
        f"POC_QUERY={_quote(values.get('POC_QUERY', DEFAULTS['POC_QUERY']))}",
        "",
        f"API_HOST={_quote(values.get('API_HOST', DEFAULTS['API_HOST']))}",
        f"API_PORT={_quote(values.get('API_PORT', DEFAULTS['API_PORT']))}",
        f"WEB_ORIGIN={_quote(values.get('WEB_ORIGIN', DEFAULTS['WEB_ORIGIN']))}",
        f"AI_PROVIDER={_quote(values.get('AI_PROVIDER', DEFAULTS['AI_PROVIDER']))}",
        f"GEMINI_API_KEY={_quote(values.get('GEMINI_API_KEY', ''))}",
        f"GEMINI_MODEL={_quote(values.get('GEMINI_MODEL', DEFAULTS['GEMINI_MODEL']))}",
        f"OPENSUBTITLES_API_KEY={_quote(values.get('OPENSUBTITLES_API_KEY', ''))}",
        f"SUBDL_API_KEY={_quote(values.get('SUBDL_API_KEY', ''))}",
        f"WYZIE_API_KEY={_quote(values.get('WYZIE_API_KEY', ''))}",
        "",
    ]
    return "\n".join(lines)


def save_values(updates: dict[str, str], *, keep_blank_secrets: bool = True) -> dict[str, str]:
    current = load_values()
    for key, raw in updates.items():
        if key not in ALL_KEYS:
            continue
        value = "" if raw is None else str(raw).strip()
        if keep_blank_secrets and key in SECRET_KEYS and value == "":
            continue
        current[key] = value

    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    POC_ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)

    ENV_PATH.write_text(_render(current, "./poc/data/bitv.session"), encoding="utf-8")
    POC_ENV_PATH.write_text(_render(current, "./data/bitv.session"), encoding="utf-8")
    apply_to_environ(current)
    return current


def save_sources(sources: list[str]) -> dict[str, str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in sources:
        value = item.strip()
        if value and value not in seen:
            seen.add(value)
            cleaned.append(value)
    return save_values({"TELEGRAM_SOURCES": ",".join(cleaned)}, keep_blank_secrets=True)
