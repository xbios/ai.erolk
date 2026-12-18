"""Görev, etiket ve görev-etiket bağlantısı."""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from app.core.security import utcnow


class TaskStatus(StrEnum):
    BACKLOG = "backlog"
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    IN_REVIEW = "in_review"
    DONE = "done"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


TASK_STATUS_ORDER: list[TaskStatus] = [
    TaskStatus.BACKLOG,
    TaskStatus.TODO,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
    TaskStatus.DONE,
]


class TaskLabelLink(SQLModel, table=True):
    __tablename__ = "tasklabel"

    task_id: int = Field(foreign_key="task.id", primary_key=True, ondelete="CASCADE")
    label_id: int = Field(foreign_key="label.id", primary_key=True, ondelete="CASCADE")


class Label(SQLModel, table=True):
    __tablename__ = "label"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    name: str = Field(max_length=40)
    color: str = Field(default="#6366f1", max_length=20)

    tasks: list["Task"] = Relationship(back_populates="labels", link_model=TaskLabelLink)


class Task(SQLModel, table=True):
    __tablename__ = "task"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_task_number"),)

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    # Proje içindeki sıra numarası (1, 2, 3...); `PROJE-12` biçiminde gösterilir.
    number: int = Field(default=0)
    title: str = Field(max_length=240)
    description: str = Field(default="", max_length=10000)
    status: TaskStatus = Field(default=TaskStatus.TODO, index=True)
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM, index=True)
    assignee_id: int | None = Field(default=None, foreign_key="user.id", index=True)
    milestone_id: int | None = Field(default=None, foreign_key="milestone.id", index=True)
    # Görevin çıktığı sürüm (tek sürüm, "fix version"); sürüm silinince bağ kalkar.
    release_id: int | None = Field(
        default=None, foreign_key="release.id", index=True, ondelete="SET NULL"
    )
    created_by_id: int = Field(foreign_key="user.id")
    due_date: date | None = Field(default=None)
    estimate_hours: float | None = Field(default=None, ge=0)
    position: int = Field(default=0)
    completed_at: datetime | None = Field(default=None)
    # Olay görevi ise düşen servis; servis silinince bağ kalkar, görev kalır.
    incident_service_id: int | None = Field(
        default=None, foreign_key="monitoredservice.id", index=True, ondelete="SET NULL"
    )
    # Olaydan hemen önce deploy edilmiş production sürümü (şüpheli); sürüm silinince bağ kalkar.
    suspected_release_id: int | None = Field(
        default=None, foreign_key="release.id", index=True, ondelete="SET NULL"
    )
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    labels: list[Label] = Relationship(back_populates="tasks", link_model=TaskLabelLink)
