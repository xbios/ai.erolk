"""Görev checklist'i ve zaman kaydı modelleri."""

from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class TaskChecklistItem(SQLModel, table=True):
    __tablename__ = "taskchecklistitem"

    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    title: str = Field(max_length=200)
    is_done: bool = Field(default=False)
    position: int = Field(default=0)
    created_at: datetime = Field(default_factory=utcnow)


class TimeEntry(SQLModel, table=True):
    __tablename__ = "timeentry"

    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    hours: float = Field(gt=0, le=24)
    note: str = Field(default="", max_length=500)
    spent_on: date = Field(default_factory=date.today)
    created_at: datetime = Field(default_factory=utcnow)
