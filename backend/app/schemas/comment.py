"""Yorum ve aktivite şemaları."""

from datetime import datetime

from pydantic import Field
from sqlmodel import SQLModel

from app.schemas.user import UserBrief


class CommentCreate(SQLModel):
    body: str = Field(min_length=1, max_length=5000)


class CommentRead(SQLModel):
    id: int
    task_id: int
    body: str
    author: UserBrief | None = None
    created_at: datetime


class ActivityRead(SQLModel):
    id: int
    action: str
    message: str
    entity_type: str | None = None
    entity_id: int | None = None
    actor: UserBrief | None = None
    created_at: datetime
