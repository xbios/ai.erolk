"""Yol haritası, sürüm kaydı ve görev bağımlılığı modelleri."""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class ReleaseEnvironment(StrEnum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    OTHER = "other"


class ReleaseStatus(StrEnum):
    PLANNED = "planned"
    DEPLOYED = "deployed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class Milestone(SQLModel, table=True):
    __tablename__ = "milestone"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    title: str = Field(max_length=120)
    description: str = Field(default="", max_length=2000)
    due_date: date | None = Field(default=None)
    completed_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Release(SQLModel, table=True):
    __tablename__ = "release"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    version: str = Field(max_length=40)
    environment: ReleaseEnvironment = Field(default=ReleaseEnvironment.PRODUCTION)
    status: ReleaseStatus = Field(default=ReleaseStatus.PLANNED)
    commit_ref: str | None = Field(default=None, max_length=100)
    notes: str = Field(default="", max_length=4000)
    deployed_at: datetime | None = Field(default=None)
    # Production deploy'undan kısa süre sonra bir servis düştü (bkz. services/incidents.py).
    # Sürüm geri alınınca (rolled_back) veya elle kaldırılınca temizlenir.
    rollback_candidate: bool = Field(default=False)
    created_by_id: int = Field(foreign_key="user.id")
    created_at: datetime = Field(default_factory=utcnow)


class TaskDependency(SQLModel, table=True):
    __tablename__ = "taskdependency"
    __table_args__ = (UniqueConstraint("task_id", "blocked_by_task_id", name="uq_task_dependency"),)

    id: int | None = Field(default=None, primary_key=True)
    task_id: int = Field(foreign_key="task.id", index=True)
    blocked_by_task_id: int = Field(foreign_key="task.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)
