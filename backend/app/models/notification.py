"""Uygulama içi bildirim modeli."""

from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class NotificationType(StrEnum):
    MENTION = "mention"
    ASSIGNED = "assigned"
    COMMENT = "comment"
    SERVICE_DOWN = "service_down"
    SERVICE_RECOVERED = "service_recovered"
    DECISION = "decision"


class Notification(SQLModel, table=True):
    __tablename__ = "notification"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    actor_id: int = Field(foreign_key="user.id")
    project_id: int = Field(foreign_key="project.id", index=True)
    task_id: int | None = Field(default=None, foreign_key="task.id")
    type: NotificationType = Field(default=NotificationType.COMMENT)
    message: str = Field(max_length=400)
    is_read: bool = Field(default=False, index=True)
    created_at: datetime = Field(default_factory=utcnow)
