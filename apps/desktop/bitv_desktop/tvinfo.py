from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

from .paths import API_PORT, ROOT, is_windows, tv_apk_path


def lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def tv_payload() -> dict[str, object]:
    apk = tv_apk_path()
    ip = lan_ip()
    api_url = f"http://{ip}:{API_PORT}"
    download_url = f"{api_url}/api/app/tv.apk"
    return {
        "apk_exists": bool(apk),
        "apk_path": str(apk) if apk else "",
        "apk_name": apk.name if apk else "BiTV-TV.apk",
        "apk_size": apk.stat().st_size if apk else 0,
        "lan_ip": ip,
        "api_url": api_url,
        "download_url": download_url,
        "web_url": "http://127.0.0.1:3000",
        "project_root": str(ROOT),
    }


def open_url(url: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", url], check=False)
        return
    if is_windows():
        os.startfile(url)  # type: ignore[attr-defined]
        return
    subprocess.run(["xdg-open", url], check=False)


def reveal_path(path: Path) -> None:
    if not path.exists():
        raise RuntimeError("הקובץ לא נמצא")
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", str(path)], check=False)
        return
    if is_windows():
        subprocess.run(["explorer", f"/select,{path}"], check=False)
        return
    subprocess.run(["xdg-open", str(path.parent)], check=False)
