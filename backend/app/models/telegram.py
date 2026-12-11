"""Kullanıcı hesabı ↔ Telegram sohbeti bağlantısı."""

from datetime import datetime

from sqlalchemy import BigInteger, Column
from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class TelegramLink(SQLModel, table=True):
    """Bir kullanıcının Telegram bağlantısı.

    `link_code` dolu ve `chat_id` boşken bağlantı bekleniyor demektir; bot `/start <kod>`
    mesajını alınca `chat_id` yazılır ve kod silinir. `last_notification_id` bildirim
    teslim imlecidir: bu kimliğe kadar olan bildirimler Telegram'a gönderilmiş sayılır.
    """

    __tablename__ = "telegramlink"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", unique=True, index=True)
    # Telegram sohbet kimlikleri 32 bit sınırını aşabilir.
    chat_id: int | None = Field(
        default=None, sa_column=Column(BigInteger, unique=True, nullable=True)
    )
    telegram_username: str | None = Field(default=None, max_length=64)
    link_code: str | None = Field(default=None, unique=True, index=True, max_length=64)
    code_expires_at: datetime | None = Field(default=None)
    notifications_enabled: bool = Field(default=True)
    last_notification_id: int = Field(default=0)
    linked_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)
