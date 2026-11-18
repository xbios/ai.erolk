"""Checklist ve zaman kaydı şemaları."""

from datetime import date, datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel

from app.schemas.user import UserBrief


class ChecklistItemCreate(SQLModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Checklist maddesi boş olamaz")
        return cleaned


class ChecklistItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    is_done: bool | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Checklist maddesi boş olamaz")
        return cleaned


class ChecklistItemRead(SQLModel):
    id: int
    task_id: int
    title: str
    is_done: bool
    position: int
    created_at: datetime


class TimeEntryCreate(SQLModel):
    hours: float = Field(gt=0, le=24)
    note: str = Field(default="", max_length=500)
    spent_on: date | None = None

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str) -> str:
        return value.strip()


class TimeEntryRead(SQLModel):
    id: int
    task_id: int
    hours: float
    note: str
    spent_on: date
    user: UserBrief | None = None
    created_at: datetime
