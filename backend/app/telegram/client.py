"""Telegram Bot API için ince httpx istemcisi.

Token URL'nin parçası olduğundan hata mesajları ve günlükler `redact` ile temizlenir;
`main.py` ayrıca httpx'in istek URL'lerini yazan INFO günlüğünü kapatır.
"""

from typing import Any

import httpx

API_BASE = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096


class TelegramApiError(Exception):
    """Bot API'nin `ok: false` yanıtı ya da ağ hatası.

    `status_code` Telegram'ın `error_code` değeridir (ağ hatasında `None`).
    """

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class TelegramClient:
    def __init__(self, token: str, *, timeout: float = 15.0) -> None:
        self._token = token.strip()
        self._timeout = timeout
        self._client = httpx.AsyncClient(base_url=f"{API_BASE}/bot{self._token}/")

    def redact(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    async def aclose(self) -> None:
        await self._client.aclose()

    async def call(
        self, method: str, payload: dict[str, Any] | None = None, *, timeout: float | None = None
    ) -> Any:
        try:
            response = await self._client.post(
                method, json=payload or {}, timeout=timeout or self._timeout
            )
        except httpx.HTTPError as exc:
            raise TelegramApiError(f"{type(exc).__name__}: {self.redact(str(exc))}") from None

        try:
            data = response.json()
        except ValueError:
            raise TelegramApiError(
                f"Gecersiz yanit (HTTP {response.status_code})", response.status_code
            ) from None

        if not data.get("ok"):
            raise TelegramApiError(
                self.redact(str(data.get("description", "bilinmeyen hata"))),
                data.get("error_code", response.status_code),
            )
        return data.get("result")

    async def get_me(self) -> dict[str, Any]:
        return await self.call("getMe")

    async def get_updates(self, offset: int | None, poll_timeout: int) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"timeout": poll_timeout, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        # HTTP zaman aşımı long-polling süresinden uzun olmalı.
        return await self.call("getUpdates", payload, timeout=poll_timeout + 10)

    async def send_message(self, chat_id: int, text: str) -> None:
        if len(text) > MAX_MESSAGE_LENGTH:
            text = text[: MAX_MESSAGE_LENGTH - 1] + "…"
        await self.call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True},
            },
        )

    async def set_my_commands(self, commands: list[tuple[str, str]]) -> None:
        await self.call(
            "setMyCommands",
            {"commands": [{"command": name, "description": desc} for name, desc in commands]},
        )
