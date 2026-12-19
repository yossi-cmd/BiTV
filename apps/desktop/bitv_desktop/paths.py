from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _detect_root() -> Path:
    env_root = os.environ.get("BITV_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parents[3]


ROOT = _detect_root()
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
RUNTIME_DIR = ROOT / "runtime"
RELEASES_DIR = ROOT / "releases"
TV_APK_CANDIDATES = (
    RELEASES_DIR / "BiTV-TV.apk",
    ROOT / "apps" / "google-tv" / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk",
)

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


def bundled_python() -> Path | None:
    candidates = []
    if is_windows():
        candidates.append(RUNTIME_DIR / "python" / "python.exe")
    else:
        candidates.extend(
            [
                RUNTIME_DIR / "python" / "bin" / "python3",
                RUNTIME_DIR / "python" / "bin" / "python3.12",
            ]
        )
    for path in candidates:
        if path.exists():
            return path
    return None


def bundled_node() -> Path | None:
    candidates = []
    if is_windows():
        candidates.append(RUNTIME_DIR / "node" / "node.exe")
    else:
        candidates.append(RUNTIME_DIR / "node" / "bin" / "node")
    for path in candidates:
        if path.exists():
            return path
    return None


def bundled_npm() -> Path | None:
    candidates = []
    if is_windows():
        candidates.extend(
            [
                RUNTIME_DIR / "node" / "npm.cmd",
                RUNTIME_DIR / "node" / "npm.exe",
            ]
        )
    else:
        candidates.append(RUNTIME_DIR / "node" / "bin" / "npm")
    for path in candidates:
        if path.exists():
            return path
    return None


def _packaged_runtime_roots() -> list[Path]:
    roots = [RUNTIME_DIR]
    if is_windows():
        roots.append(ROOT / "dist" / "BiTV-Windows" / "runtime")
    else:
        roots.append(ROOT / "dist" / "BiTV.app" / "Contents" / "Resources" / "payload" / "runtime")
    return roots


def find_system_python() -> str:
    bundled = bundled_python()
    if bundled:
        return str(bundled)
    for runtime in _packaged_runtime_roots():
        candidate = runtime / ("python/python.exe" if is_windows() else "python/bin/python3")
        if candidate.exists():
            return str(candidate)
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
        if path:
            return path
    return sys.executable


def find_npm() -> str | None:
    bundled = bundled_npm()
    if bundled:
        return str(bundled)
    for runtime in _packaged_runtime_roots():
        candidate = runtime / ("node/npm.cmd" if is_windows() else "node/bin/npm")
        if candidate.exists():
            return str(candidate)
    names = ["npm.cmd", "npm"] if is_windows() else ["npm"]
    for name in names:
        path = which(name)
        if path:
            return path
    return None


def find_node() -> str | None:
    bundled = bundled_node()
    if bundled:
        return str(bundled)
    for runtime in _packaged_runtime_roots():
        candidate = runtime / ("node/node.exe" if is_windows() else "node/bin/node")
        if candidate.exists():
            return str(candidate)
    names = ["node.exe", "node"] if is_windows() else ["node"]
    for name in names:
        path = which(name)
        if path:
            return path
    return None


def tv_apk_path() -> Path | None:
    for path in TV_APK_CANDIDATES:
        if path.exists():
            return path
    return None
