"""Model → şema dönüşümleri (tek yerde tutulur, router'lar sade kalır)."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import aliased
from sqlmodel import Session, func, select

from app.models.activity import Activity
from app.models.comment import Comment
from app.models.decision import Decision
from app.models.notification import Notification
from app.models.planning import Milestone, Release, TaskDependency
from app.models.project import Project, ProjectMember, Role
from app.models.project_context import ProjectNote
from app.models.service import MonitoredService, ServiceCheck, ServiceStatus
from app.models.task import Label, Task, TaskLabelLink, TaskStatus
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.models.user import User
from app.schemas.comment import ActivityRead, CommentRead
from app.schemas.decision import DecisionBrief, DecisionRead
from app.schemas.notification import NotificationRead
from app.schemas.planning import (
    MilestoneBrief,
    MilestoneRead,
    ReleaseBrief,
    ReleaseRead,
    TaskBrief,
)
from app.schemas.project import LabelRead, ProjectRead
from app.schemas.project_context import ProjectNoteRead
from app.schemas.service import ServiceBrief, ServiceRead
from app.schemas.task import TaskRead
from app.schemas.tracking import ChecklistItemRead
from app.schemas.user import UserBrief
from app.services.incidents import open_incident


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
        incident_tasks_enabled=project.incident_tasks_enabled,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def task_to_read(session: Session, task: Task) -> TaskRead:
    return tasks_to_read(session, [task])[0]


def tasks_to_read(session: Session, tasks: Sequence[Task]) -> list[TaskRead]:
    """Görevleri toplu serileştirir: görev sayısından bağımsız, sabit sayıda sorgu (N+1 yok)."""
    if not tasks:
        return []
    task_ids = [task.id for task in tasks]

    user_ids = {task.created_by_id for task in tasks} | {
        task.assignee_id for task in tasks if task.assignee_id
    }
    users = {user.id: user for user in session.exec(select(User).where(User.id.in_(user_ids)))}

    milestone_ids = {task.milestone_id for task in tasks if task.milestone_id}
    milestones = (
        {m.id: m for m in session.exec(select(Milestone).where(Milestone.id.in_(milestone_ids)))}
        if milestone_ids
        else {}
    )

    labels: dict[int, list[Label]] = defaultdict(list)
    for task_id, label in session.exec(
        select(TaskLabelLink.task_id, Label)
        .join(Label, Label.id == TaskLabelLink.label_id)
        .where(TaskLabelLink.task_id.in_(task_ids))
    ):
        labels[task_id].append(label)

    Blocker = aliased(Task)
    blockers: dict[int, list[TaskBrief]] = defaultdict(list)
    for task_id, blocker in session.exec(
        select(TaskDependency.task_id, Blocker)
        .join(Blocker, Blocker.id == TaskDependency.blocked_by_task_id)
        .where(TaskDependency.task_id.in_(task_ids))
        .order_by(TaskDependency.id)
    ):
        blockers[task_id].append(
            TaskBrief(
                id=blocker.id or 0,
                number=blocker.number,
                title=blocker.title,
                status=blocker.status,
            )
        )

    checklists: dict[int, list[TaskChecklistItem]] = defaultdict(list)
    for item in session.exec(
        select(TaskChecklistItem)
        .where(TaskChecklistItem.task_id.in_(task_ids))
        .order_by(TaskChecklistItem.position, TaskChecklistItem.id)
    ):
        checklists[item.task_id].append(item)

    logged_hours = dict(
        session.exec(
            select(TimeEntry.task_id, func.sum(TimeEntry.hours))
            .where(TimeEntry.task_id.in_(task_ids))
            .group_by(TimeEntry.task_id)
        ).all()
    )
    comment_counts = dict(
        session.exec(
            select(Comment.task_id, func.count())
            .where(Comment.task_id.in_(task_ids))
            .group_by(Comment.task_id)
        ).all()
    )

    postmortems = dict(
        session.exec(
            select(ProjectNote.incident_task_id, ProjectNote.id).where(
                ProjectNote.incident_task_id.in_(task_ids)  # type: ignore[union-attr]
            )
        ).all()
    )

    release_ids = {task.suspected_release_id for task in tasks if task.suspected_release_id} | {
        task.release_id for task in tasks if task.release_id
    }
    releases = (
        {
            release.id: ReleaseBrief(
                id=release.id or 0,
                version=release.version,
                environment=release.environment,
                deployed_at=release.deployed_at,
            )
            for release in session.exec(select(Release).where(Release.id.in_(release_ids)))
        }
        if release_ids
        else {}
    )

    service_ids = {task.incident_service_id for task in tasks if task.incident_service_id}
    incident_services = (
        {
            service_id: ServiceBrief(id=service_id, name=name)
            for service_id, name in session.exec(
                select(MonitoredService.id, MonitoredService.name).where(
                    MonitoredService.id.in_(service_ids)
                )
            )
        }
        if service_ids
        else {}
    )

    return [
        _task_read(
            task,
            assignee=users.get(task.assignee_id) if task.assignee_id else None,
            creator=users.get(task.created_by_id),
            milestone=milestones.get(task.milestone_id) if task.milestone_id else None,
            labels=labels[task.id],
            blockers=blockers[task.id],
            checklist=checklists[task.id],
            logged_hours=logged_hours.get(task.id),
            comment_count=comment_counts.get(task.id, 0),
            incident_service=incident_services.get(task.incident_service_id)
            if task.incident_service_id
            else None,
            postmortem_note_id=postmortems.get(task.id),
            suspected_release=releases.get(task.suspected_release_id)
            if task.suspected_release_id
            else None,
            release=releases.get(task.release_id) if task.release_id else None,
        )
        for task in tasks
    ]


def _task_read(
    task: Task,
    *,
    assignee: User | None,
    creator: User | None,
    milestone: Milestone | None,
    labels: list[Label],
    blockers: list[TaskBrief],
    checklist: list[TaskChecklistItem],
    logged_hours: float | None,
    comment_count: int,
    incident_service: ServiceBrief | None = None,
    postmortem_note_id: int | None = None,
    suspected_release: ReleaseBrief | None = None,
    release: ReleaseBrief | None = None,
) -> TaskRead:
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
            LabelRead(id=label.id or 0, name=label.name, color=label.color)
            for label in sorted(labels, key=lambda item: item.name.lower())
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
            for item in checklist
        ],
        logged_hours=round(float(logged_hours or 0), 2),
        comment_count=int(comment_count),
        incident_service=incident_service,
        postmortem_note_id=postmortem_note_id,
        suspected_release=suspected_release,
        release=release,
        completed_at=task.completed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def note_to_read(session: Session, note: ProjectNote) -> ProjectNoteRead:
    incident = session.get(Task, note.incident_task_id) if note.incident_task_id else None
    return ProjectNoteRead(
        id=note.id or 0,
        project_id=note.project_id,
        title=note.title,
        body=note.body,
        author=user_brief(session.get(User, note.author_id)),
        incident_task=TaskBrief(
            id=incident.id or 0,
            number=incident.number,
            title=incident.title,
            status=incident.status,
        )
        if incident
        else None,
        created_at=note.created_at,
        updated_at=note.updated_at,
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
        down_since=service.down_since,
        open_incident=TaskBrief(
            id=incident.id or 0,
            number=incident.number,
            title=incident.title,
            status=incident.status,
        )
        if (incident := open_incident(session, service.id or 0))
        else None,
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
        rollback_candidate=release.rollback_candidate,
        task_count=_count(session, Task, Task.release_id == release.id),
        done_task_count=_count(
            session, Task, Task.release_id == release.id, Task.status == TaskStatus.DONE
        ),
        incidents=[
            TaskBrief(id=task.id or 0, number=task.number, title=task.title, status=task.status)
            for task in session.exec(
                select(Task).where(Task.suspected_release_id == release.id).order_by(Task.id.desc())  # type: ignore[union-attr]
            )
        ],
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
