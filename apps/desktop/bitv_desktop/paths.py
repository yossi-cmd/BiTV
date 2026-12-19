from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DESKTOP_DIR = ROOT / "apps" / "desktop"
API_DIR = ROOT / "apps" / "api"
WEB_DIR = ROOT / "apps" / "web"
POC_DIR = ROOT / "poc"
DATA_DIR = ROOT / "data"
LOG_DIR = DATA_DIR / "logs"
ENV_PATH = ROOT / ".env"
POC_ENV_PATH = POC_DIR / ".env"
ENV_EXAMPLE_PATH = ROOT / ".env.example"
SESSION_PATH = POC_DIR / "data" / "bitv.session"
BRAND_DIR = WEB_DIR / "public" / "brand"
STATIC_DIR = Path(__file__).resolve().parent / "static"

CONTROL_HOST = "127.0.0.1"
CONTROL_PORT = 18765
API_PORT = 8090
WEB_PORT = 3000


def is_windows() -> bool:
    return os.name == "nt"


def venv_python(venv_dir: Path) -> Path:
    if is_windows():
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def which(name: str) -> str | None:
    return shutil.which(name)


def find_system_python() -> str:
    candidates: list[str] = []
    if is_windows():
        candidates.extend(["py", "python", "python3"])
    candidates.extend(["python3.12", "python3", "python"])
    seen: set[str] = set()
    for name in candidates:
        if name in seen:
            continue
        seen.add(name)
        path = which(name)
        if not path:
            continue
        if name == "py":
            return path
        return path
    return sys.executable


def find_npm() -> str | None:
    names = ["npm.cmd", "npm"] if is_windows() else ["npm"]
    for name in names:
        path = which(name)
        if path:
            return path
    return None


def find_node() -> str | None:
    names = ["node.exe", "node"] if is_windows() else ["node"]
    for name in names:
        path = which(name)
        if path:
            return path
    return None
