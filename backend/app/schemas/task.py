"""Görev şemaları."""

from datetime import date, datetime

from pydantic import Field, field_validator
from sqlmodel import SQLModel

from app.models.task import TaskPriority, TaskStatus
from app.schemas.planning import MilestoneBrief, ReleaseBrief, TaskBrief
from app.schemas.project import LabelRead
from app.schemas.service import ServiceBrief
from app.schemas.tracking import ChecklistItemRead
from app.schemas.user import UserBrief


class TaskCreate(SQLModel):
    title: str = Field(min_length=2, max_length=240)
    description: str = Field(default="", max_length=10000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    assignee_id: int | None = None
    milestone_id: int | None = None
    release_id: int | None = None
    due_date: date | None = None
    estimate_hours: float | None = Field(default=None, ge=0, le=1000)
    label_ids: list[int] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return value.strip()


class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=10000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    assignee_id: int | None = None
    milestone_id: int | None = None
    release_id: int | None = None
    due_date: date | None = None
    estimate_hours: float | None = Field(default=None, ge=0, le=1000)
    label_ids: list[int] | None = None


class TaskMove(SQLModel):
    status: TaskStatus
    position: int = Field(default=0, ge=0)


class TaskRead(SQLModel):
    id: int
    project_id: int
    number: int
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    assignee: UserBrief | None = None
    created_by: UserBrief | None = None
    milestone: MilestoneBrief | None = None
    # Görevin çıktığı sürüm.
    release: ReleaseBrief | None = None
    blocked_by: list[TaskBrief] = Field(default_factory=list)
    is_blocked: bool = False
    due_date: date | None = None
    estimate_hours: float | None = None
    position: int
    labels: list[LabelRead] = Field(default_factory=list)
    checklist: list[ChecklistItemRead] = Field(default_factory=list)
    logged_hours: float = 0.0
    comment_count: int = 0
    # Olay görevi ise düşen servis (servis silindiyse null).
    incident_service: ServiceBrief | None = None
    # Görevin postmortem notu (varsa).
    postmortem_note_id: int | None = None
    # Olay görevi ise kesintiden hemen önce deploy edilen production sürümü.
    suspected_release: ReleaseBrief | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
