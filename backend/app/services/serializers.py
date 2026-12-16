"""Model → şema dönüşümleri (tek yerde tutulur, router'lar sade kalır)."""

from datetime import UTC, datetime, timedelta

from sqlmodel import Session, func, select

from app.models.activity import Activity
from app.models.comment import Comment
from app.models.decision import Decision
from app.models.notification import Notification
from app.models.planning import Milestone, Release, TaskDependency
from app.models.project import Project, ProjectMember, Role
from app.models.service import MonitoredService, ServiceCheck, ServiceStatus
from app.models.task import Label, Task, TaskStatus
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.models.user import User
from app.schemas.comment import ActivityRead, CommentRead
from app.schemas.decision import DecisionBrief, DecisionRead
from app.schemas.notification import NotificationRead
from app.schemas.planning import MilestoneBrief, MilestoneRead, ReleaseRead, TaskBrief
from app.schemas.project import LabelRead, ProjectRead
from app.schemas.service import ServiceRead
from app.schemas.task import TaskRead
from app.schemas.tracking import ChecklistItemRead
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
    milestone = session.get(Milestone, task.milestone_id) if task.milestone_id else None

    blockers: list[TaskBrief] = []
    dependencies = session.exec(
        select(TaskDependency).where(TaskDependency.task_id == task.id)
    ).all()
    for dependency in dependencies:
        blocker = session.get(Task, dependency.blocked_by_task_id)
        if blocker is not None:
            blockers.append(
                TaskBrief(
                    id=blocker.id or 0,
                    number=blocker.number,
                    title=blocker.title,
                    status=blocker.status,
                )
            )

    checklist_items = session.exec(
        select(TaskChecklistItem)
        .where(TaskChecklistItem.task_id == task.id)
        .order_by(TaskChecklistItem.position, TaskChecklistItem.id)
    ).all()
    logged_hours = session.exec(
        select(func.coalesce(func.sum(TimeEntry.hours), 0.0)).where(TimeEntry.task_id == task.id)
    ).one()

    return TaskRead(
        id=task.id or 0,
        project_id=task.project_id,
        number=task.number,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        assignee=user_brief(assignee),
        created_by=user_brief(creator),
        milestone=MilestoneBrief(
            id=milestone.id or 0, title=milestone.title, due_date=milestone.due_date
        )
        if milestone
        else None,
        blocked_by=blockers,
        is_blocked=any(blocker.status != TaskStatus.DONE for blocker in blockers),
        due_date=task.due_date,
        estimate_hours=task.estimate_hours,
        position=task.position,
        labels=[
            LabelRead(id=label.id or 0, name=label.name, color=label.color) for label in labels
        ],
        checklist=[
            ChecklistItemRead(
                id=item.id or 0,
                task_id=item.task_id,
                title=item.title,
                is_done=item.is_done,
                position=item.position,
                created_at=item.created_at,
            )
            for item in checklist_items
        ],
        logged_hours=round(float(logged_hours or 0), 2),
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


def milestone_to_read(session: Session, milestone: Milestone) -> MilestoneRead:
    task_count = _count(session, Task, Task.milestone_id == milestone.id)
    done_count = _count(
        session, Task, Task.milestone_id == milestone.id, Task.status == TaskStatus.DONE
    )
    return MilestoneRead(
        id=milestone.id or 0,
        project_id=milestone.project_id,
        title=milestone.title,
        description=milestone.description,
        due_date=milestone.due_date,
        completed_at=milestone.completed_at,
        task_count=task_count,
        done_count=done_count,
        progress=round(done_count / task_count * 100, 1) if task_count else 0.0,
        created_at=milestone.created_at,
        updated_at=milestone.updated_at,
    )


def release_to_read(session: Session, release: Release) -> ReleaseRead:
    return ReleaseRead(
        id=release.id or 0,
        project_id=release.project_id,
        version=release.version,
        environment=release.environment,
        status=release.status,
        commit_ref=release.commit_ref,
        notes=release.notes,
        deployed_at=release.deployed_at,
        created_by=user_brief(session.get(User, release.created_by_id)),
        created_at=release.created_at,
    )


def decision_brief(decision: Decision | None) -> DecisionBrief | None:
    if decision is None:
        return None
    return DecisionBrief(
        id=decision.id or 0,
        number=decision.number,
        title=decision.title,
        status=decision.status,
    )


def decision_to_read(session: Session, decision: Decision) -> DecisionRead:
    superseded_by = (
        session.get(Decision, decision.superseded_by_id) if decision.superseded_by_id else None
    )
    supersedes = session.exec(
        select(Decision).where(Decision.superseded_by_id == decision.id).order_by(Decision.number)  # type: ignore[arg-type]
    ).all()
    return DecisionRead(
        id=decision.id or 0,
        project_id=decision.project_id,
        number=decision.number,
        title=decision.title,
        status=decision.status,
        context=decision.context,
        decision=decision.decision,
        consequences=decision.consequences,
        superseded_by=decision_brief(superseded_by),
        supersedes=[brief for item in supersedes if (brief := decision_brief(item))],
        author=user_brief(session.get(User, decision.author_id)),
        decided_at=decision.decided_at,
        created_at=decision.created_at,
        updated_at=decision.updated_at,
    )


def notification_to_read(session: Session, notification: Notification) -> NotificationRead:
    return NotificationRead(
        id=notification.id or 0,
        type=notification.type,
        message=notification.message,
        is_read=notification.is_read,
        project_id=notification.project_id,
        task_id=notification.task_id,
        actor=user_brief(session.get(User, notification.actor_id)),
        created_at=notification.created_at,
    )
