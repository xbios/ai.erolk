"""İzlenen servisler ve sağlık kontrolü kayıtları."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Index
from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class ServiceStatus(StrEnum):
    UP = "up"
    DOWN = "down"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


class MonitoredService(SQLModel, table=True):
    __tablename__ = "monitoredservice"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    name: str = Field(max_length=120)
    url: str = Field(max_length=500)
    method: str = Field(default="GET", max_length=10)
    expected_status: int = Field(default=200)
    interval_seconds: int = Field(default=300, ge=30, le=86400)
    is_active: bool = Field(default=True)

    last_checked_at: datetime | None = Field(default=None)
    last_status: ServiceStatus = Field(default=ServiceStatus.UNKNOWN)
    last_status_code: int | None = Field(default=None)
    last_latency_ms: int | None = Field(default=None)
    last_error: str | None = Field(default=None, max_length=500)
    consecutive_failures: int = Field(default=0, ge=0)
    alert_active: bool = Field(default=False)
    # Süren kesintinin ilk başarısız kontrolü; servis düzelince sıfırlanır.
    down_since: datetime | None = Field(default=None)

    created_at: datetime = Field(default_factory=utcnow)


class ServiceCheck(SQLModel, table=True):
    __tablename__ = "servicecheck"
    __table_args__ = (Index("ix_servicecheck_service_checked", "service_id", "checked_at"),)

    id: int | None = Field(default=None, primary_key=True)
    service_id: int = Field(foreign_key="monitoredservice.id", index=True)
    status_code: int | None = Field(default=None)
    latency_ms: int | None = Field(default=None)
    ok: bool = Field(default=False)
    error: str | None = Field(default=None, max_length=500)
    checked_at: datetime = Field(default_factory=utcnow, index=True)
