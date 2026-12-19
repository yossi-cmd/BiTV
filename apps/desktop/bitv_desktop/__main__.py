from __future__ import annotations

import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from .paths import CONTROL_HOST, CONTROL_PORT


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((CONTROL_HOST, port)) == 0


def _control_ready() -> bool:
    url = f"http://{CONTROL_HOST}:{CONTROL_PORT}/api/settings"
    try:
        with urllib.request.urlopen(url, timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def _wait_until_up(timeout: float = 20) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _control_ready():
            return
        time.sleep(0.2)
    raise RuntimeError("חלון השליטה לא עלה בזמן")


def _run_server() -> None:
    import uvicorn

    uvicorn.run(
        "bitv_desktop.server:app",
        host=CONTROL_HOST,
        port=CONTROL_PORT,
        reload=False,
        log_level="warning",
    )


def _autostart() -> None:
    import asyncio

    from .envfile import public_settings
    from .processes import PROCESSES
    from .telegram_auth import AUTH

    settings = public_settings()
    try:
        async def _check() -> dict:
            telegram_status = await AUTH.status(probe=True)
            await AUTH.disconnect()
            return telegram_status

        telegram = asyncio.run(_check())
    except Exception as exc:  # noqa: BLE001
        print(f"BiTV telegram check failed: {exc}")
        telegram = {"authorized": False}
    if settings.get("ready") and telegram.get("authorized"):
        try:
            PROCESSES.start_all()
        except Exception as exc:  # noqa: BLE001
            print(f"BiTV autostart failed: {exc}")


def _open_window() -> None:
    url = f"http://{CONTROL_HOST}:{CONTROL_PORT}"
    try:
        import webview

        try:
            webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        except Exception:
            pass
        webview.create_window("BiTV", url, width=1180, height=820, min_size=(900, 680))
        webview.start()
        return
    except Exception:
        webbrowser.open(url)
        print(f"BiTV control panel: {url}")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return


def main() -> None:
    already_running = _control_ready()
    if _port_open(CONTROL_PORT) and not already_running:
        raise RuntimeError(f"Port {CONTROL_PORT} is already used by another program")
    if not already_running:
        thread = threading.Thread(target=_run_server, daemon=True)
        thread.start()
        _wait_until_up()
    _autostart()
    if "--server-only" in sys.argv:
        if already_running:
            return
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return
        return
    _open_window()


if __name__ == "__main__":
    main()
