"""Proje, üyelik ve etiket şemaları."""

from datetime import datetime

from pydantic import EmailStr, Field, field_validator
from sqlmodel import SQLModel

from app.models.project import ProjectStatus, Role
from app.schemas.user import UserBrief


class ProjectCreate(SQLModel):
    key: str = Field(min_length=2, max_length=10)
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)

    @field_validator("key")
    @classmethod
    def normalize_key(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Proje anahtarı yalnızca harf, rakam, tire ve alt çizgi içerebilir")
        return cleaned


class ProjectUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    incident_tasks_enabled: bool | None = None


class ProjectRead(SQLModel):
    id: int
    key: str
    name: str
    description: str
    status: ProjectStatus
    owner_id: int
    owner: UserBrief | None = None
    my_role: Role | None = None
    member_count: int = 0
    task_count: int = 0
    done_count: int = 0
    incident_tasks_enabled: bool = True
    created_at: datetime
    updated_at: datetime


class MemberAdd(SQLModel):
    email: EmailStr
    role: Role = Role.MEMBER


class MemberUpdate(SQLModel):
    role: Role


class MemberRead(SQLModel):
    user: UserBrief
    role: Role
    created_at: datetime


class LabelCreate(SQLModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = Field(default="#6366f1", max_length=20)


class LabelRead(SQLModel):
    id: int
    name: str
    color: str
