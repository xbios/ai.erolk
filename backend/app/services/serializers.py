"""Model → şema dönüşümleri (tek yerde tutulur, router'lar sade kalır)."""

from datetime import UTC, datetime, timedelta

from sqlmodel import Session, func, select

from app.models.activity import Activity
from app.models.comment import Comment
from app.models.project import Project, ProjectMember, Role
from app.models.service import MonitoredService, ServiceCheck, ServiceStatus
from app.models.task import Label, Task, TaskStatus
from app.models.user import User
from app.schemas.comment import ActivityRead, CommentRead
from app.schemas.project import LabelRead, ProjectRead
from app.schemas.service import ServiceRead
from app.schemas.task import TaskRead
from app.schemas.user import UserBrief


def user_brief(user: User | None) -> UserBrief | None:
    if user is None:
        return None
    return UserBrief(id=user.id or 0, full_name=user.full_name, email=user.email)


def project_role(session: Session, project: Project, user: User) -> Role | None:
    if project.owner_id == user.id:
        return Role.OWNER
    membership = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user.id
        )
    ).first()
    return membership.role if membership else None


def _count(session: Session, entity: type, *conditions) -> int:
    statement = select(func.count()).select_from(entity).where(*conditions)
    return int(session.exec(statement).one())


def project_to_read(session: Session, project: Project, viewer: User) -> ProjectRead:
    owner = session.get(User, project.owner_id)
    member_count = _count(session, ProjectMember, ProjectMember.project_id == project.id) + 1
    task_count = _count(session, Task, Task.project_id == project.id)
    done_count = _count(
        session, Task, Task.project_id == project.id, Task.status == TaskStatus.DONE
    )
    return ProjectRead(
        id=project.id or 0,
        key=project.key,
        name=project.name,
        description=project.description,
        status=project.status,
        owner_id=project.owner_id,
        owner=user_brief(owner),
        my_role=project_role(session, project, viewer),
        member_count=member_count,
        task_count=task_count,
        done_count=done_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def task_to_read(session: Session, task: Task) -> TaskRead:
    assignee = session.get(User, task.assignee_id) if task.assignee_id else None
    creator = session.get(User, task.created_by_id)
    labels = sorted(task.labels, key=lambda item: item.name.lower())
    return TaskRead(
        id=task.id or 0,
        project_id=task.project_id,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        assignee=user_brief(assignee),
        created_by=user_brief(creator),
        due_date=task.due_date,
        estimate_hours=task.estimate_hours,
        position=task.position,
        labels=[
            LabelRead(id=label.id or 0, name=label.name, color=label.color) for label in labels
        ],
        comment_count=_count(session, Comment, Comment.task_id == task.id),
        completed_at=task.completed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def comment_to_read(session: Session, comment: Comment) -> CommentRead:
    return CommentRead(
        id=comment.id or 0,
        task_id=comment.task_id,
        body=comment.body,
        author=user_brief(session.get(User, comment.author_id)),
        created_at=comment.created_at,
    )


def activity_to_read(session: Session, activity: Activity) -> ActivityRead:
    return ActivityRead(
        id=activity.id or 0,
        action=activity.action,
        message=activity.message,
        entity_type=activity.entity_type,
        entity_id=activity.entity_id,
        actor=user_brief(session.get(User, activity.actor_id)),
        created_at=activity.created_at,
    )


def service_uptime(session: Session, service_id: int, hours: int = 24) -> float | None:
    since = datetime.now(UTC) - timedelta(hours=hours)
    checks = session.exec(
        select(ServiceCheck).where(
            ServiceCheck.service_id == service_id, ServiceCheck.checked_at >= since
        )
    ).all()
    if not checks:
        return None
    success = sum(1 for check in checks if check.ok)
    return round(success / len(checks) * 100, 1)


def service_to_read(
    session: Session, service: MonitoredService, project_key: str | None = None
) -> ServiceRead:
    if project_key is None:
        project = session.get(Project, service.project_id)
        project_key = project.key if project else None
    return ServiceRead(
        id=service.id or 0,
        project_id=service.project_id,
        project_key=project_key,
        name=service.name,
        url=service.url,
        method=service.method,
        expected_status=service.expected_status,
        interval_seconds=service.interval_seconds,
        is_active=service.is_active,
        last_checked_at=service.last_checked_at,
        last_status=service.last_status or ServiceStatus.UNKNOWN,
        last_status_code=service.last_status_code,
        last_latency_ms=service.last_latency_ms,
        last_error=service.last_error,
        uptime_24h=service_uptime(session, service.id or 0),
        created_at=service.created_at,
    )


def label_to_read(label: Label) -> LabelRead:
    return LabelRead(id=label.id or 0, name=label.name, color=label.color)
