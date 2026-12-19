from __future__ import annotations

import asyncio
from typing import Any

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)

from .envfile import apply_to_environ, load_values
from .paths import API_PORT, SESSION_PATH
from .processes import PROCESSES
from .runtime import port_open


class TelegramAuth:
    def __init__(self) -> None:
        self.client: TelegramClient | None = None
        self.phone: str | None = None
        self.lock = asyncio.Lock()

    def _settings(self) -> tuple[int, str]:
        values = apply_to_environ()
        api_id = values.get("TELEGRAM_API_ID", "").strip()
        api_hash = values.get("TELEGRAM_API_HASH", "").strip()
        if not api_id or not api_hash:
            raise RuntimeError("חסרים TELEGRAM_API_ID או TELEGRAM_API_HASH")
        return int(api_id), api_hash

    async def _release_api_session(self) -> None:
        if PROCESSES.api.running() or port_open(API_PORT):
            PROCESSES.stop_api()
            for _ in range(25):
                if not port_open(API_PORT):
                    return
                await asyncio.sleep(0.2)
            raise RuntimeError("לא הצלחתי לעצור את ה-API כדי לגשת לסשן הטלגרם")

    async def _client(self) -> TelegramClient:
        api_id, api_hash = self._settings()
        SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
        if self.client is None:
            self.client = TelegramClient(str(SESSION_PATH), api_id, api_hash)
        if not self.client.is_connected():
            await self.client.connect()
        return self.client

    async def disconnect(self) -> None:
        if self.client is not None:
            try:
                await self.client.disconnect()
            finally:
                self.client = None

    async def status(self, *, probe: bool = False) -> dict[str, Any]:
        values = load_values()
        session_exists = SESSION_PATH.exists()
        if not values.get("TELEGRAM_API_ID") or not values.get("TELEGRAM_API_HASH"):
            return {"authorized": False, "ready": False, "reason": "missing_keys", "session_exists": session_exists}

        api_up = port_open(API_PORT)
        if not probe:
            return {
                "authorized": session_exists,
                "ready": True,
                "session_exists": session_exists,
                "held_by_api": api_up,
            }

        await self._release_api_session()

        async with self.lock:
            client = await self._client()
            authorized = await client.is_user_authorized()
            payload: dict[str, Any] = {
                "authorized": authorized,
                "ready": True,
                "session_exists": session_exists,
                "needs_password": False,
            }
            if authorized:
                me = await client.get_me()
                payload["user"] = {
                    "id": me.id,
                    "username": getattr(me, "username", None),
                    "first_name": getattr(me, "first_name", None),
                    "phone": getattr(me, "phone", None),
                }
            return payload

    async def send_code(self, phone: str) -> dict[str, Any]:
        phone = phone.strip()
        if not phone:
            raise RuntimeError("צריך מספר טלפון בפורמט בינלאומי")
        await self._release_api_session()
        async with self.lock:
            client = await self._client()
            if await client.is_user_authorized():
                me = await client.get_me()
                return {
                    "ok": True,
                    "authorized": True,
                    "user": {
                        "id": me.id,
                        "username": getattr(me, "username", None),
                        "first_name": getattr(me, "first_name", None),
                    },
                }
            try:
                await client.send_code_request(phone)
            except FloodWaitError as exc:
                raise RuntimeError(f"טלגרם ביקש להמתין {exc.seconds} שניות") from exc
            self.phone = phone
            return {"ok": True, "phone": phone, "code_sent": True}

    async def submit_code(self, code: str) -> dict[str, Any]:
        if not self.phone:
            raise RuntimeError("קודם צריך לשלוח מספר טלפון")
        code = code.strip()
        await self._release_api_session()
        async with self.lock:
            client = await self._client()
            try:
                await client.sign_in(phone=self.phone, code=code)
            except SessionPasswordNeededError:
                return {"ok": True, "needs_password": True}
            except PhoneCodeInvalidError as exc:
                raise RuntimeError("קוד ההתחברות שגוי") from exc
            except PhoneCodeExpiredError as exc:
                raise RuntimeError("קוד ההתחברות פג. שלח קוד חדש") from exc
            me = await client.get_me()
            return {
                "ok": True,
                "needs_password": False,
                "authorized": True,
                "user": {
                    "id": me.id,
                    "username": getattr(me, "username", None),
                    "first_name": getattr(me, "first_name", None),
                },
            }

    async def submit_password(self, password: str) -> dict[str, Any]:
        await self._release_api_session()
        async with self.lock:
            client = await self._client()
            await client.sign_in(password=password)
            me = await client.get_me()
            return {
                "ok": True,
                "authorized": True,
                "user": {
                    "id": me.id,
                    "username": getattr(me, "username", None),
                    "first_name": getattr(me, "first_name", None),
                },
            }

    async def list_sources(self) -> list[dict[str, Any]]:
        await self._release_api_session()
        async with self.lock:
            client = await self._client()
            if not await client.is_user_authorized():
                raise RuntimeError("צריך להתחבר לטלגרם קודם")
            items: list[dict[str, Any]] = []
            async for dialog in client.iter_dialogs():
                entity = dialog.entity
                kind = _source_kind(entity)
                if kind not in {"group", "supergroup", "channel"}:
                    continue
                username = getattr(entity, "username", None)
                peer_id = int(dialog.id)
                items.append(
                    {
                        "title": dialog.title,
                        "kind": kind,
                        "username": f"@{username}" if username else None,
                        "id": peer_id,
                        "enter_as": f"@{username}" if username else str(peer_id),
                        "noforwards": bool(getattr(entity, "noforwards", False)),
                    }
                )
            return items

    async def logout(self) -> dict[str, Any]:
        await self._release_api_session()
        async with self.lock:
            client = await self._client()
            if await client.is_user_authorized():
                await client.log_out()
            await self.disconnect()
        if SESSION_PATH.exists():
            SESSION_PATH.unlink()
        journal = SESSION_PATH.with_name(SESSION_PATH.name + "-journal")
        if journal.exists():
            journal.unlink()
        return {"ok": True, "authorized": False}


def _source_kind(entity: Any) -> str:
    name = type(entity).__name__
    if name == "Channel":
        return "channel" if getattr(entity, "broadcast", False) else "supergroup"
    if name == "Chat":
        return "group"
    return name


AUTH = TelegramAuth()
