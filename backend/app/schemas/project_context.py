"""Proje bağlantısı ve not şemaları."""

from datetime import datetime
from urllib.parse import urlparse

from pydantic import Field, field_validator
from sqlmodel import SQLModel

from app.models.project_context import LinkKind
from app.schemas.user import UserBrief


def _validate_url(value: str) -> str:
    cleaned = value.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Bağlantı http:// veya https:// ile başlamalı")
    return cleaned


class ProjectLinkCreate(SQLModel):
    label: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=8, max_length=500)
    kind: LinkKind = LinkKind.OTHER

    @field_validator("label")
    @classmethod
    def strip_label(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Bağlantı etiketi boş olamaz")
        return cleaned

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return _validate_url(value)


class ProjectLinkUpdate(SQLModel):
    label: str | None = Field(default=None, min_length=1, max_length=60)
    url: str | None = Field(default=None, min_length=8, max_length=500)
    kind: LinkKind | None = None

    @field_validator("label")
    @classmethod
    def strip_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Bağlantı etiketi boş olamaz")
        return cleaned

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return _validate_url(value) if value is not None else None


class ProjectLinkRead(SQLModel):
    id: int
    project_id: int
    label: str
    url: str
    kind: LinkKind
    created_at: datetime


class ProjectNoteCreate(SQLModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(default="", max_length=20000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Not başlığı boş olamaz")
        return cleaned


class ProjectNoteUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    body: str | None = Field(default=None, max_length=20000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Not başlığı boş olamaz")
        return cleaned


class ProjectNoteRead(SQLModel):
    id: int
    project_id: int
    title: str
    body: str
    author: UserBrief | None = None
    created_at: datetime
    updated_at: datetime
