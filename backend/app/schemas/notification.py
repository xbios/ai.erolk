"""Bildirim şemaları."""

from datetime import datetime

from sqlmodel import SQLModel

from app.models.notification import NotificationType
from app.schemas.user import UserBrief


class NotificationRead(SQLModel):
    id: int
    type: NotificationType
    message: str
    is_read: bool
    project_id: int
    task_id: int | None = None
    actor: UserBrief | None = None
    created_at: datetime


class UnreadCount(SQLModel):
    count: int
