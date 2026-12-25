from __future__ import annotations

from typing import Any

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.tl.types import Channel, Chat

from .config import Settings


class TelegramAuth:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: TelegramClient | None = None
        self.phone: str | None = None
        self.login_pending = False

    def update_settings(self, settings: Settings) -> None:
        self.settings = settings

    def _require_keys(self) -> tuple[int, str]:
        if not self.settings.telegram_api_id or not self.settings.telegram_api_hash:
            raise RuntimeError("חסרים TELEGRAM_API_ID או TELEGRAM_API_HASH")
        return self.settings.telegram_api_id, self.settings.telegram_api_hash

    async def ensure_client(self) -> TelegramClient | None:
        if not self.settings.telegram_api_id or not self.settings.telegram_api_hash:
            return None
        return await self.client_for_auth()

    async def client_for_auth(self) -> TelegramClient:
        api_id, api_hash = self._require_keys()
        self.settings.telegram_session_path.parent.mkdir(parents=True, exist_ok=True)
        if self.client is None:
            self.client = TelegramClient(
                str(self.settings.telegram_session_path),
                api_id,
                api_hash,
                timeout=20,
                request_retries=3,
                connection_retries=3,
            )
        if not self.client.is_connected():
            await self.client.connect()
        return self.client

    async def _persist_login(self, client: TelegramClient) -> None:
        save = getattr(client.session, "save", None)
        if callable(save):
            save()
        if not await client.is_user_authorized():
            raise RuntimeError("ההתחברות לטלגרם לא נשמרה. נסה שוב")

    async def disconnect(self) -> None:
        if self.client is not None:
            try:
                await self.client.disconnect()
            finally:
                self.client = None

    async def status(self) -> dict[str, Any]:
        session_exists = self.settings.telegram_session_path.exists()
        if not self.settings.telegram_api_id or not self.settings.telegram_api_hash:
            return {
                "authorized": False,
                "ready": False,
                "reason": "missing_keys",
                "session_exists": session_exists,
                "login_pending": False,
            }
        client = await self.client_for_auth()
        authorized = await client.is_user_authorized()
        payload: dict[str, Any] = {
            "authorized": authorized,
            "ready": True,
            "session_exists": session_exists,
            "needs_password": False,
            "login_pending": self.login_pending and not authorized,
        }
        if authorized:
            me = await client.get_me()
            payload["user"] = {
                "id": me.id,
                "username": getattr(me, "username", None),
                "first_name": getattr(me, "first_name", None),
                "phone": getattr(me, "phone", None),
            }
            self.login_pending = False
        return payload

    async def send_code(self, phone: str) -> dict[str, Any]:
        phone = phone.strip()
        if not phone:
            raise RuntimeError("צריך מספר טלפון בפורמט בינלאומי")
        client = await self.client_for_auth()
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
        self.login_pending = True
        return {"ok": True, "phone": phone, "code_sent": True, "authorized": False}

    async def submit_code(self, code: str) -> dict[str, Any]:
        if not self.phone:
            raise RuntimeError("קודם צריך לשלוח מספר טלפון")
        client = await self.client_for_auth()
        try:
            await client.sign_in(phone=self.phone, code=code.strip())
        except SessionPasswordNeededError:
            self.login_pending = True
            return {"ok": True, "needs_password": True, "authorized": False}
        except PhoneCodeInvalidError as exc:
            raise RuntimeError("קוד ההתחברות שגוי") from exc
        except PhoneCodeExpiredError as exc:
            raise RuntimeError("קוד ההתחברות פג. שלח קוד חדש") from exc
        me = await client.get_me()
        await self._persist_login(client)
        self.login_pending = False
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
        client = await self.client_for_auth()
        await client.sign_in(password=password)
        me = await client.get_me()
        await self._persist_login(client)
        self.login_pending = False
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
        client = await self.client_for_auth()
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
        if self.settings.telegram_api_id and self.settings.telegram_api_hash:
            client = await self.client_for_auth()
            if await client.is_user_authorized():
                await client.log_out()
            await self.disconnect()
        session = self.settings.telegram_session_path
        if session.exists():
            session.unlink()
        journal = session.with_name(session.name + "-journal")
        if journal.exists():
            journal.unlink()
        self.phone = None
        self.login_pending = False
        return {"ok": True, "authorized": False}


def _source_kind(entity: Any) -> str:
    if isinstance(entity, Channel):
        return "channel" if entity.broadcast else "supergroup"
    if isinstance(entity, Chat):
        return "group"
    return type(entity).__name__
