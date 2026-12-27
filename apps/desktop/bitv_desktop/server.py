from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .envfile import public_settings, save_sources, save_values
from .paths import BRAND_DIR, SESSION_PATH, STATIC_DIR, WEB_PORT, tv_apk_path
from .processes import PROCESSES
from .runtime import http_ok, port_open, tool_status
from .telegram_auth import AUTH
from .tvinfo import open_url, reveal_path, tv_payload

app = FastAPI(title="BiTV Desktop")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class SettingsPayload(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


class PhonePayload(BaseModel):
    phone: str


class CodePayload(BaseModel):
    code: str


class PasswordPayload(BaseModel):
    password: str


class SourcesPayload(BaseModel):
    sources: list[str]


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/brand/{name}")
async def brand(name: str) -> FileResponse:
    path = (BRAND_DIR / name).resolve()
    if path.parent != BRAND_DIR.resolve() or not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)


@app.get("/api/status")
async def status() -> dict[str, Any]:
    telegram: dict[str, Any]
    try:
        telegram = await AUTH.status(probe=not AUTH.status_known and not port_open(API_PORT))
    except Exception as exc:  # noqa: BLE001
        telegram = {"authorized": False, "ready": False, "error": str(exc)}
    return {
        "tools": tool_status(),
        "settings": public_settings(),
        "processes": PROCESSES.status(),
        "telegram": telegram,
        "urls": {
            "web": "http://127.0.0.1:3000",
            "api": "http://127.0.0.1:8090",
            "control": "http://127.0.0.1:18765",
        },
        "tv": tv_payload(),
    }


@app.get("/api/tv")
async def tv_info() -> dict[str, Any]:
    return tv_payload()


@app.get("/api/tv/apk")
async def tv_apk() -> FileResponse:
    apk = tv_apk_path()
    if apk is None:
        raise HTTPException(status_code=404, detail="קובץ ההתקנה לטלוויזיה עדיין לא נבנה")
    return FileResponse(
        apk,
        media_type="application/vnd.android.package-archive",
        filename="BiTV-TV.apk",
    )


@app.post("/api/tv/reveal")
async def reveal_tv_apk() -> dict[str, Any]:
    apk = tv_apk_path()
    if apk is None:
        raise HTTPException(status_code=404, detail="קובץ ההתקנה לטלוויזיה עדיין לא נבנה")
    reveal_path(apk)
    return {"ok": True, "apk_path": str(apk)}


@app.post("/api/open-web")
async def open_web() -> dict[str, Any]:
    try:
        if not http_ok("http://127.0.0.1:3000"):
            settings = public_settings()
            if not settings["ready"]:
                raise RuntimeError("חסרים מפתחות או מקורות טלגרם")
            if not SESSION_PATH.exists():
                raise RuntimeError("צריך להתחבר לטלגרם לפני פתיחת האתר")
            await AUTH.disconnect()
            PROCESSES.start_all()
        if not http_ok("http://127.0.0.1:3000", timeout=3):
            raise RuntimeError("האתר עדיין לא עלה. נסה שוב בעוד כמה שניות.")
        open_url("http://127.0.0.1:3000")
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "url": "http://127.0.0.1:3000"}


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return public_settings()


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload) -> dict[str, Any]:
    save_values(payload.values)
    if PROCESSES.api.running():
        PROCESSES.stop_api()
    return public_settings()


@app.post("/api/setup")
async def setup() -> dict[str, Any]:
    from .paths import API_DIR, DESKTOP_DIR
    from .runtime import ensure_venv, ensure_web_deps

    try:
        ensure_venv(DESKTOP_DIR / ".venv", DESKTOP_DIR / "requirements.txt")
        ensure_venv(API_DIR / ".venv", API_DIR / "requirements.txt")
        ensure_web_deps()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "tools": tool_status()}


@app.post("/api/processes/start")
async def start_all() -> dict[str, Any]:
    settings = public_settings()
    if not settings["ready"]:
        raise HTTPException(status_code=400, detail="חסרים מפתחות או מקורות טלגרם")
    processes = PROCESSES.status()
    if not (processes["api"]["running"] and AUTH.authorized):
        telegram = await AUTH.status(probe=True)
        if not telegram.get("authorized"):
            raise HTTPException(status_code=400, detail="צריך להתחבר לטלגרם לפני ההפעלה")
        await AUTH.disconnect()
    try:
        return PROCESSES.start_all()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/processes/stop")
async def stop_all() -> dict[str, Any]:
    return PROCESSES.stop_all()


@app.post("/api/processes/api/start")
async def start_api() -> dict[str, Any]:
    await AUTH.disconnect()
    try:
        return PROCESSES.start_api()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/processes/api/stop")
async def stop_api() -> dict[str, Any]:
    return PROCESSES.stop_api()


@app.post("/api/processes/web/start")
async def start_web() -> dict[str, Any]:
    try:
        return PROCESSES.start_web()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/processes/web/stop")
async def stop_web() -> dict[str, Any]:
    return PROCESSES.stop_web()


@app.get("/api/logs")
async def logs() -> dict[str, list[str]]:
    return PROCESSES.logs()


@app.post("/api/telegram/send-code")
async def send_code(payload: PhonePayload) -> dict[str, Any]:
    try:
        return await AUTH.send_code(payload.phone)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/telegram/code")
async def submit_code(payload: CodePayload) -> dict[str, Any]:
    try:
        return await AUTH.submit_code(payload.code)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/telegram/password")
async def submit_password(payload: PasswordPayload) -> dict[str, Any]:
    try:
        return await AUTH.submit_password(payload.password)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/telegram/logout")
async def logout() -> dict[str, Any]:
    try:
        return await AUTH.logout()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/telegram/sources")
async def list_sources() -> dict[str, Any]:
    try:
        items = await AUTH.list_sources()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    selected = str(public_settings()["public"].get("TELEGRAM_SOURCES", ""))
    selected_set = {part.strip() for part in selected.split(",") if part.strip()}
    for item in items:
        keys = {item["enter_as"], str(item["id"])}
        if item.get("username"):
            keys.add(item["username"])
        item["selected"] = bool(keys & selected_set)
    return {"count": len(items), "sources": items, "selected": sorted(selected_set)}


def _media_api(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    import json
    import urllib.error
    import urllib.request

    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:8090{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise HTTPException(status_code=503, detail="צריך להפעיל את השרת לפני המיפוי") from exc


@app.get("/api/channel-map")
async def read_channel_map() -> dict[str, Any]:
    return _media_api("GET", "/api/channel-map")


@app.get("/api/channel-map/files")
async def read_channel_map_files(q: str = "", status: str = "all", limit: int = 40, offset: int = 0) -> dict[str, Any]:
    from urllib.parse import urlencode

    query = urlencode({"q": q, "status": status, "limit": limit, "offset": offset})
    return _media_api("GET", f"/api/channel-map/files?{query}")


@app.put("/api/channel-map")
async def save_channel_map(payload: dict[str, Any]) -> dict[str, Any]:
    return _media_api("PUT", "/api/channel-map", payload)


@app.post("/api/channel-map/scan")
async def scan_channel_map(payload: dict[str, Any]) -> dict[str, Any]:
    return _media_api("POST", "/api/channel-map/scan", payload)


@app.post("/api/telegram/sources")
async def save_selected_sources(payload: SourcesPayload) -> dict[str, Any]:
    save_sources(payload.sources)
    if PROCESSES.api.running():
        PROCESSES.stop_api()
    return public_settings()


@app.on_event("shutdown")
async def shutdown() -> None:
    await AUTH.disconnect()
    PROCESSES.stop_all()
