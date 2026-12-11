"""Telegram bağlantısı API sözleşmeleri."""

from datetime import datetime

from sqlmodel import SQLModel


class TelegramStatus(SQLModel):
    configured: bool
    bot_username: str | None = None
    linked: bool = False
    telegram_username: str | None = None
    notifications_enabled: bool = True
    linked_at: datetime | None = None


class TelegramLinkCode(SQLModel):
    code: str
    expires_at: datetime
    start_command: str
    deep_link: str | None = None


class TelegramSettingsUpdate(SQLModel):
    notifications_enabled: bool
