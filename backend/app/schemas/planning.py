"""Yol haritası, sürüm ve görev bağımlılığı şemaları."""

from datetime import date, datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel

from app.models.planning import ReleaseEnvironment, ReleaseStatus
from app.models.task import TaskStatus
from app.schemas.user import UserBrief


class MilestoneBrief(SQLModel):
    id: int
    title: str
    due_date: date | None = None


class MilestoneCreate(SQLModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Milestone başlığı boş olamaz")
        return cleaned


class MilestoneUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    completed: bool | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Milestone başlığı boş olamaz")
        return cleaned


class MilestoneRead(SQLModel):
    id: int
    project_id: int
    title: str
    description: str
    due_date: date | None = None
    completed_at: datetime | None = None
    task_count: int = 0
    done_count: int = 0
    progress: float = 0.0
    created_at: datetime
    updated_at: datetime


class TaskBrief(SQLModel):
    id: int
    number: int
    title: str
    status: TaskStatus


class ReleaseCreate(SQLModel):
    version: str = Field(min_length=1, max_length=40)
    environment: ReleaseEnvironment = ReleaseEnvironment.PRODUCTION
    status: ReleaseStatus = ReleaseStatus.PLANNED
    commit_ref: str | None = Field(default=None, max_length=100)
    notes: str = Field(default="", max_length=4000)
    deployed_at: datetime | None = None

    @field_validator("version")
    @classmethod
    def strip_version(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Sürüm etiketi boş olamaz")
        return cleaned

    @field_validator("commit_ref")
    @classmethod
    def strip_commit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ReleaseUpdate(SQLModel):
    version: str | None = Field(default=None, min_length=1, max_length=40)
    environment: ReleaseEnvironment | None = None
    status: ReleaseStatus | None = None
    commit_ref: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=4000)
    deployed_at: datetime | None = None
    # Geri alma adaylığını elle kaldırmak (veya koymak) için.
    rollback_candidate: bool | None = None

    @field_validator("commit_ref")
    @classmethod
    def strip_commit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ReleaseRead(SQLModel):
    id: int
    project_id: int
    version: str
    environment: ReleaseEnvironment
    status: ReleaseStatus
    commit_ref: str | None = None
    notes: str
    deployed_at: datetime | None = None
    rollback_candidate: bool = False
    # Sürüme bağlı görevler: toplam ve tamamlanan.
    task_count: int = 0
    done_task_count: int = 0
    # Bu sürümü şüpheli gösteren olay görevleri (yeniden eskiye).
    incidents: list[TaskBrief] = Field(default_factory=list)
    created_by: UserBrief | None = None
    created_at: datetime


class ReleaseBrief(SQLModel):
    id: int
    version: str
    environment: ReleaseEnvironment
    deployed_at: datetime | None = None


class ReleaseCollectResult(SQLModel):
    """ "Son sürümden beri tamamlananları ekle" sonucu."""

    added: int
    since: datetime | None = None
    release: ReleaseRead


class ReleaseChangelog(SQLModel):
    markdown: str
    task_count: int


class TaskDependencyCreate(SQLModel):
    blocked_by_task_id: int
