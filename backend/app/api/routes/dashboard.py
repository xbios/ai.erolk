"""Panel (dashboard) özeti: metrikler, grafikler, yaklaşan işler ve servis sağlığı."""

from datetime import date, timedelta

from fastapi import APIRouter, Query
from sqlmodel import select

from app.api.deps import CurrentUser, DbSession, get_project_for_user
from app.models.activity import Activity
from app.models.project import Project, ProjectMember
from app.models.service import MonitoredService, ServiceStatus
from app.models.task import TASK_STATUS_ORDER, Task, TaskPriority, TaskStatus
from app.schemas.dashboard import (
    DashboardOverview,
    DashboardStats,
    PriorityCount,
    ServiceSummary,
    StatusCount,
    ThroughputPoint,
)
from app.services.serializers import activity_to_read, service_to_read, task_to_read

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.BACKLOG: "Backlog",
    TaskStatus.TODO: "Yapılacak",
    TaskStatus.IN_PROGRESS: "Devam ediyor",
    TaskStatus.IN_REVIEW: "İncelemede",
    TaskStatus.DONE: "Tamamlandı",
}

PRIORITY_LABELS: dict[TaskPriority, str] = {
    TaskPriority.LOW: "Düşük",
    TaskPriority.MEDIUM: "Orta",
    TaskPriority.HIGH: "Yüksek",
    TaskPriority.URGENT: "Acil",
}


def _visible_project_ids(session, user) -> set[int]:
    owned = session.exec(select(Project.id).where(Project.owner_id == user.id)).all()
    joined = session.exec(
        select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    ).all()
    return {project_id for project_id in [*owned, *joined] if project_id is not None}


@router.get("/overview", response_model=DashboardOverview)
def overview(
    current_user: CurrentUser,
    session: DbSession,
    project_id: int | None = Query(default=None),
) -> DashboardOverview:
    if project_id is not None:
        project = get_project_for_user(session, project_id, current_user)
        project_ids = {project.id}
    else:
        project_ids = _visible_project_ids(session, current_user)

    today = date.today()
    week_start = today - timedelta(days=6)

    if project_ids:
        projects = session.exec(select(Project).where(Project.id.in_(project_ids))).all()
        tasks = session.exec(select(Task).where(Task.project_id.in_(project_ids))).all()
        services = session.exec(
            select(MonitoredService).where(MonitoredService.project_id.in_(project_ids))
        ).all()
        activities = session.exec(
            select(Activity)
            .where(Activity.project_id.in_(project_ids))
            .order_by(Activity.created_at.desc())
            .limit(8)
        ).all()
    else:
        projects, tasks, services, activities = [], [], [], []

    done_tasks = [task for task in tasks if task.status == TaskStatus.DONE]
    open_tasks = [task for task in tasks if task.status != TaskStatus.DONE]
    overdue = [task for task in open_tasks if task.due_date is not None and task.due_date < today]
    unassigned = [task for task in open_tasks if task.assignee_id is None]

    completion_rate = round(len(done_tasks) / len(tasks) * 100, 1) if tasks else 0.0

    status_counts = {status: 0 for status in TASK_STATUS_ORDER}
    priority_counts = {priority: 0 for priority in TaskPriority}
    for task in tasks:
        status_counts[task.status] = status_counts.get(task.status, 0) + 1
        priority_counts[task.priority] = priority_counts.get(task.priority, 0) + 1

    throughput: list[ThroughputPoint] = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        completed = sum(
            1 for task in done_tasks if task.completed_at and task.completed_at.date() == day
        )
        created = sum(1 for task in tasks if task.created_at.date() == day)
        throughput.append(ThroughputPoint(date=day, completed=completed, created=created))

    upcoming = sorted(
        [task for task in open_tasks if task.due_date is not None],
        key=lambda task: task.due_date or today,
    )[:5]

    service_counts = {
        ServiceStatus.UP: 0,
        ServiceStatus.DOWN: 0,
        ServiceStatus.DEGRADED: 0,
        ServiceStatus.UNKNOWN: 0,
    }
    for service in services:
        key = service.last_status or ServiceStatus.UNKNOWN
        service_counts[key] = service_counts.get(key, 0) + 1

    return DashboardOverview(
        stats=DashboardStats(
            projects=len(projects),
            total_tasks=len(tasks),
            open_tasks=len(open_tasks),
            done_tasks=len(done_tasks),
            overdue_tasks=len(overdue),
            unassigned_tasks=len(unassigned),
            completion_rate=completion_rate,
            services_total=len(services),
            services_up=service_counts[ServiceStatus.UP],
            services_down=service_counts[ServiceStatus.DOWN],
        ),
        status_breakdown=[
            StatusCount(
                status=status.value, label=STATUS_LABELS[status], count=status_counts[status]
            )
            for status in TASK_STATUS_ORDER
        ],
        priority_breakdown=[
            PriorityCount(
                priority=priority.value,
                label=PRIORITY_LABELS[priority],
                count=priority_counts[priority],
            )
            for priority in TaskPriority
        ],
        throughput=throughput,
        upcoming_tasks=[task_to_read(session, task) for task in upcoming],
        recent_activity=[activity_to_read(session, activity) for activity in activities],
        services=ServiceSummary(
            total=len(services),
            up=service_counts[ServiceStatus.UP],
            down=service_counts[ServiceStatus.DOWN] + service_counts[ServiceStatus.DEGRADED],
            unknown=service_counts[ServiceStatus.UNKNOWN],
        ),
        service_items=[service_to_read(session, service) for service in services[:6]],
    )
