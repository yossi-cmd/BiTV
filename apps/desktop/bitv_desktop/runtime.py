from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

from .paths import (
    API_DIR,
    DESKTOP_DIR,
    WEB_DIR,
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


def ensure_venv(venv_dir: Path, requirements: Path) -> Path:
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


def ensure_web_deps() -> None:
    npm = find_npm()
    if not npm:
        raise RuntimeError("Node.js / npm is missing. Install Node.js LTS and try again.")
    node_modules = WEB_DIR / "node_modules"
    lockfile = WEB_DIR / "package-lock.json"
    if node_modules.exists() and (WEB_DIR / "node_modules" / "next").exists():
        return
    command = [npm, "install"]
    if lockfile.exists():
        command = [npm, "ci"] if not node_modules.exists() else [npm, "install"]
    run_checked(command, cwd=WEB_DIR)


def tool_status() -> dict[str, object]:
    python_cmd = resolve_base_python()
    python_path = python_cmd[0]
    node = find_node()
    npm = find_npm()
    api_python = venv_python(API_DIR / ".venv")
    desktop_python = venv_python(DESKTOP_DIR / ".venv")
    return {
        "os": "windows" if is_windows() else sys.platform,
        "python": {
            "ok": bool(which(Path(python_path).name) or Path(python_path).exists()),
            "path": python_path,
            "version": python_version(python_path) if python_path else "",
        },
        "node": {"ok": bool(node), "path": node or ""},
        "npm": {"ok": bool(npm), "path": npm or ""},
        "api_venv": api_python.exists(),
        "desktop_venv": desktop_python.exists(),
        "web_deps": (WEB_DIR / "node_modules" / "next").exists(),
    }


def merged_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    return env
