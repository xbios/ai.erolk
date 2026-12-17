"""Proje ve proje üyeliği modelleri."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


ROLE_LEVEL: dict[Role, int] = {
    Role.VIEWER: 1,
    Role.MEMBER: 2,
    Role.ADMIN: 3,
    Role.OWNER: 4,
}


class Project(SQLModel, table=True):
    __tablename__ = "project"

    id: int | None = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True, max_length=10)
    name: str = Field(max_length=120)
    description: str = Field(default="", max_length=2000)
    status: ProjectStatus = Field(default=ProjectStatus.ACTIVE)
    owner_id: int = Field(foreign_key="user.id", index=True)
    # Son verilen ADR numarası; silinen kararların numarası tekrar kullanılmaz.
    last_decision_number: int = Field(default=0)
    # Son verilen görev numarası; silinen görevlerin numarası tekrar kullanılmaz.
    last_task_number: int = Field(default=0)
    # Servis düşünce otomatik olay görevi açılır (bkz. services/incidents.py).
    incident_tasks_enabled: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ProjectMember(SQLModel, table=True):
    __tablename__ = "projectmember"
    __table_args__ = (UniqueConstraint("project_id", "user_id", name="uq_project_member"),)

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    role: Role = Field(default=Role.MEMBER)
    created_at: datetime = Field(default_factory=utcnow)
