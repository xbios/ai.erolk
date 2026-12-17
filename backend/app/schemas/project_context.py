"""Proje bağlantısı ve not şemaları."""

from datetime import datetime
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from sqlmodel import SQLModel

from app.models.project_context import LinkKind
from app.schemas.planning import TaskBrief
from app.schemas.user import UserBrief


def _validate_url(value: str) -> str:
    cleaned = value.strip()
    parsed = urlparse(cleaned)
    is_web_url = parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    is_local_folder = parsed.scheme == "local-folder" and bool(parsed.netloc) and not parsed.path
    if not (is_web_url or is_local_folder):
        raise ValueError("Geçerli bir http(s) bağlantısı veya yerel klasör seçin")
    return cleaned


class ProjectLinkCreate(SQLModel):
    label: str = Field(min_length=1, max_length=60)
    url: str = Field(min_length=8, max_length=500)
    kind: LinkKind = LinkKind.OTHER

    @model_validator(mode="after")
    def validate_kind_and_url(self) -> "ProjectLinkCreate":
        is_local_folder = self.url.startswith("local-folder://")
        if (self.kind == LinkKind.LOCAL) != is_local_folder:
            raise ValueError("Yerel depo türü için klasör seçin")
        return self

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

    @model_validator(mode="after")
    def validate_kind_and_url(self) -> "ProjectLinkUpdate":
        if self.url is None or self.kind is None:
            return self
        is_local_folder = self.url.startswith("local-folder://")
        if (self.kind == LinkKind.LOCAL) != is_local_folder:
            raise ValueError("Yerel depo türü için klasör seçin")
        return self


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
    # Postmortem notuysa bağlı olay görevi.
    incident_task: TaskBrief | None = None
    created_at: datetime
    updated_at: datetime
