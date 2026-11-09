"""Panel (dashboard) şemaları."""

from datetime import date

from sqlmodel import SQLModel

from app.schemas.comment import ActivityRead
from app.schemas.service import ServiceRead
from app.schemas.task import TaskRead


class StatusCount(SQLModel):
    status: str
    label: str
    count: int


class PriorityCount(SQLModel):
    priority: str
    label: str
    count: int


class ThroughputPoint(SQLModel):
    date: date
    completed: int
    created: int


class DashboardStats(SQLModel):
    projects: int
    total_tasks: int
    open_tasks: int
    done_tasks: int
    overdue_tasks: int
    unassigned_tasks: int
    completion_rate: float
    services_total: int
    services_up: int
    services_down: int


class ServiceSummary(SQLModel):
    total: int
    up: int
    down: int
    unknown: int


class DashboardOverview(SQLModel):
    stats: DashboardStats
    status_breakdown: list[StatusCount]
    priority_breakdown: list[PriorityCount]
    throughput: list[ThroughputPoint]
    upcoming_tasks: list[TaskRead]
    recent_activity: list[ActivityRead]
    services: ServiceSummary
    service_items: list[ServiceRead]
