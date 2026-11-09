"""Proje aktivite akışı (denetim izi)."""

from datetime import datetime

from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class Activity(SQLModel, table=True):
    __tablename__ = "activity"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    actor_id: int = Field(foreign_key="user.id")
    action: str = Field(max_length=60)
    message: str = Field(max_length=500)
    entity_type: str | None = Field(default=None, max_length=40)
    entity_id: int | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow, index=True)
