"""Görev yorumları."""

from datetime import datetime

from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class Comment(SQLModel, table=True):
    __tablename__ = "comment"

    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    author_id: int = Field(foreign_key="user.id")
    body: str = Field(max_length=5000)
    created_at: datetime = Field(default_factory=utcnow)
