"""İzleme şemaları."""

from datetime import datetime

from pydantic import Field
from sqlmodel import SQLModel

from app.models.service import ServiceStatus
from app.schemas.planning import TaskBrief


class ServiceCreate(SQLModel):
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=4, max_length=500)
    method: str = Field(default="GET", max_length=10)
    expected_status: int = Field(default=200, ge=100, le=599)
    interval_seconds: int = Field(default=300, ge=30, le=86400)
    is_active: bool = True


class ServiceUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    url: str | None = Field(default=None, min_length=4, max_length=500)
    method: str | None = Field(default=None, max_length=10)
    expected_status: int | None = Field(default=None, ge=100, le=599)
    interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    is_active: bool | None = None


class ServiceBrief(SQLModel):
    id: int
    name: str


class ServiceCheckRead(SQLModel):
    id: int
    status_code: int | None = None
    latency_ms: int | None = None
    ok: bool
    error: str | None = None
    checked_at: datetime


class ServiceHistoryPoint(SQLModel):
    bucket_start: datetime
    check_count: int
    uptime_percent: float
    average_latency_ms: float | None = None


class ServiceRead(SQLModel):
    id: int
    project_id: int
    project_key: str | None = None
    name: str
    url: str
    method: str
    expected_status: int
    interval_seconds: int
    is_active: bool
    last_checked_at: datetime | None = None
    last_status: ServiceStatus
    last_status_code: int | None = None
    last_latency_ms: int | None = None
    last_error: str | None = None
    uptime_24h: float | None = None
    # Süren kesintinin başlangıcı ve (varsa) açık olay görevi.
    down_since: datetime | None = None
    open_incident: TaskBrief | None = None
    created_at: datetime


class ServiceCheckResult(SQLModel):
    service: ServiceRead
    check: ServiceCheckRead
