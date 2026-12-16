"""Mimari karar kaydı (ADR) şemaları."""

from datetime import datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel

from app.models.decision import DecisionStatus
from app.schemas.user import UserBrief

# Oluştururken seçilebilecek durumlar; "superseded" yalnızca bağlantıyla oluşur.
CREATABLE_STATUSES = {DecisionStatus.PROPOSED, DecisionStatus.ACCEPTED}


def _clean_title(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Karar başlığı boş olamaz")
    return cleaned


class DecisionBrief(SQLModel):
    id: int
    number: int
    title: str
    status: DecisionStatus


class DecisionCreate(SQLModel):
    title: str = Field(min_length=3, max_length=160)
    status: DecisionStatus = DecisionStatus.PROPOSED
    context: str = Field(default="", max_length=10000)
    decision: str = Field(default="", max_length=10000)
    consequences: str = Field(default="", max_length=10000)
    supersedes_id: int | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return _clean_title(value) or value

    @field_validator("status")
    @classmethod
    def creatable_status(cls, value: DecisionStatus) -> DecisionStatus:
        if value not in CREATABLE_STATUSES:
            raise ValueError("Yeni karar yalnızca 'önerildi' veya 'kabul edildi' olabilir")
        return value


class DecisionUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    status: DecisionStatus | None = None
    context: str | None = Field(default=None, max_length=10000)
    decision: str | None = Field(default=None, max_length=10000)
    consequences: str | None = Field(default=None, max_length=10000)
    superseded_by_id: int | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        return _clean_title(value)


class DecisionRead(SQLModel):
    id: int
    project_id: int
    number: int
    title: str
    status: DecisionStatus
    context: str
    decision: str
    consequences: str
    superseded_by: DecisionBrief | None = None
    supersedes: list[DecisionBrief] = []
    author: UserBrief | None = None
    decided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
