from __future__ import annotations

import os
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

from .paths import (
    API_DIR,
    DESKTOP_DIR,
    WEB_DIR,
    bundled_python,
    find_node,
    find_npm,
    find_system_python,
    is_windows,
    venv_python,
    which,
)


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def http_ok(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except Exception:
        return False


def run_checked(command: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    completed = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    if completed.returncode != 0:
        raise RuntimeError(output.strip() or f"Command failed: {' '.join(command)}")
    return output


def python_version(python_path: str) -> str:
    command = [python_path, "--version"]
    if Path(python_path).name == "py":
        command = [python_path, "-3.12", "--version"]
    try:
        output = run_checked(command)
        return output.strip()
    except Exception as exc:  # noqa: BLE001
        return str(exc)


def resolve_base_python() -> list[str]:
    path = find_system_python()
    if Path(path).name == "py":
        return [path, "-3.12"]
    return [path]


def api_python() -> Path:
    bundled = bundled_python()
    if bundled:
        return bundled
    return ensure_venv(API_DIR / ".venv", API_DIR / "requirements.txt")


def ensure_venv(venv_dir: Path, requirements: Path) -> Path:
    bundled = bundled_python()
    if bundled:
        return bundled
    python_path = venv_python(venv_dir)
    if not python_path.exists():
        venv_dir.parent.mkdir(parents=True, exist_ok=True)
        run_checked([*resolve_base_python(), "-m", "venv", str(venv_dir)])
    marker = venv_dir / ".bitv-requirements"
    wanted = requirements.read_text(encoding="utf-8") if requirements.exists() else ""
    current = marker.read_text(encoding="utf-8") if marker.exists() else ""
    if current != wanted or not python_path.exists():
        run_checked([str(python_path), "-m", "pip", "install", "--upgrade", "pip"])
        if requirements.exists():
            run_checked([str(python_path), "-m", "pip", "install", "-r", str(requirements)])
        marker.write_text(wanted, encoding="utf-8")
    return python_path


def web_is_built() -> bool:
    return (WEB_DIR / ".next" / "BUILD_ID").exists() and (WEB_DIR / "node_modules" / "next").exists()


def ensure_web_deps() -> None:
    if (WEB_DIR / "node_modules" / "next").exists():
        return
    npm = find_npm()
    if not npm:
        raise RuntimeError("Node.js חסר בחבילה. צריך לפתוח את BiTV מתוך האפליקציה הארוזה.")
    lockfile = WEB_DIR / "package-lock.json"
    command = [npm, "ci"] if lockfile.exists() else [npm, "install"]
    run_checked(command, cwd=WEB_DIR)


def ensure_web_build() -> None:
    ensure_web_deps()
    if web_is_built():
        return
    npm = find_npm()
    if not npm:
        raise RuntimeError("אי אפשר לבנות את האתר בלי Node.js.")
    run_checked([npm, "run", "build"], cwd=WEB_DIR)


def tool_status() -> dict[str, object]:
    python_cmd = resolve_base_python()
    python_path = python_cmd[0]
    node = find_node()
    npm = find_npm()
    bundled = bundled_python() is not None
    api_python_path = bundled_python() or venv_python(API_DIR / ".venv")
    desktop_python = bundled_python() or venv_python(DESKTOP_DIR / ".venv")
    return {
        "os": "windows" if is_windows() else sys.platform,
        "bundled": bundled,
        "python": {
            "ok": bool(Path(python_path).exists() or which(Path(python_path).name)),
            "path": python_path,
            "version": python_version(python_path) if python_path else "",
        },
        "node": {"ok": bool(node), "path": node or ""},
        "npm": {"ok": bool(npm), "path": npm or ""},
        "api_venv": Path(api_python_path).exists(),
        "desktop_venv": Path(desktop_python).exists() if desktop_python else False,
        "web_deps": (WEB_DIR / "node_modules" / "next").exists(),
        "web_built": web_is_built(),
    }


def merged_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    node = find_node()
    if node:
        node_dir = str(Path(node).parent)
        env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    return env
