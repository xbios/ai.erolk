"""Proje bağlantıları ve proje notları.

Geliştirme sırasında ihtiyaç duyulan bağlamı proje detay ekranında tutar:
depo/staging/doküman bağlantıları ve README benzeri notlar.
"""

from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class LinkKind(StrEnum):
    REPO = "repo"
    LOCAL = "local"
    DEPLOY = "deploy"
    DOCS = "docs"
    DESIGN = "design"
    CI = "ci"
    OTHER = "other"


class ProjectLink(SQLModel, table=True):
    __tablename__ = "projectlink"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    label: str = Field(max_length=60)
    url: str = Field(max_length=500)
    kind: LinkKind = Field(default=LinkKind.OTHER)
    created_at: datetime = Field(default_factory=utcnow)


class ProjectNote(SQLModel, table=True):
    __tablename__ = "projectnote"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    title: str = Field(max_length=120)
    body: str = Field(default="", max_length=20000)
    author_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
