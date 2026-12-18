"""Görev uç noktaları: liste, oluşturma, güncelleme, sıralama ve silme."""

import re

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import delete, or_, update
from sqlmodel import Session, select

from app.api.deps import CurrentUser, DbSession, get_project_for_user, get_task_for_user
from app.core.security import utcnow
from app.models.notification import Notification, NotificationType
from app.models.planning import Milestone, Release, TaskDependency
from app.models.project import Project, ProjectMember, Role
from app.models.project_context import ProjectNote
from app.models.task import Label, Task, TaskLabelLink, TaskPriority, TaskStatus
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.schemas.pagination import Page
from app.schemas.project_context import ProjectNoteRead
from app.schemas.task import TaskCreate, TaskMove, TaskRead, TaskUpdate
from app.services.activity import log_activity
from app.services.notifications import notify
from app.services.pagination import count_rows, paginate
from app.services.postmortem import build_postmortem
from app.services.serializers import note_to_read, task_to_read, tasks_to_read
from app.services.tasks import next_task_number, next_task_position

router = APIRouter(tags=["tasks"])

SERVICE_NOTIFICATIONS = (NotificationType.SERVICE_DOWN, NotificationType.SERVICE_RECOVERED)

# "12", "#12" veya "DEVT-12" biçimindeki aramalar görev numarasıyla da eşleşir.
TASK_NUMBER_PATTERN = re.compile(r"^(?:#|[A-Za-z][A-Za-z0-9]*-)?(\d{1,9})$")

STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.BACKLOG: "Backlog",
    TaskStatus.TODO: "Yapılacak",
    TaskStatus.IN_PROGRESS: "Devam ediyor",
    TaskStatus.IN_REVIEW: "İncelemede",
    TaskStatus.DONE: "Tamamlandı",
}


def _resolve_labels(session: Session, project_id: int, label_ids: list[int]) -> list[Label]:
    if not label_ids:
        return []
    labels = session.exec(
        select(Label).where(Label.id.in_(label_ids), Label.project_id == project_id)
    ).all()
    if len(labels) != len(set(label_ids)):
        raise HTTPException(status_code=400, detail="Geçersiz etiket seçildi")
    return list(labels)


def _ensure_assignee(session: Session, project: Project, assignee_id: int | None) -> None:
    if assignee_id is None or assignee_id == project.owner_id:
        return
    membership = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == assignee_id
        )
    ).first()
    if membership is None:
        raise HTTPException(status_code=400, detail="Atanan kişi bu projenin üyesi değil")


def _ensure_milestone(session: Session, project_id: int, milestone_id: int | None) -> None:
    if milestone_id is None:
        return
    milestone = session.get(Milestone, milestone_id)
    if milestone is None or milestone.project_id != project_id:
        raise HTTPException(status_code=400, detail="Seçilen milestone bu projede bulunamadı")


def _ensure_release(session: Session, project_id: int, release_id: int | None) -> None:
    if release_id is None:
        return
    release = session.get(Release, release_id)
    if release is None or release.project_id != project_id:
        raise HTTPException(status_code=400, detail="Seçilen sürüm bu projede bulunamadı")


def _reorder(session: Session, project_id: int, task_status: TaskStatus) -> None:
    tasks = session.exec(
        select(Task)
        .where(Task.project_id == project_id, Task.status == task_status)
        .order_by(Task.position, Task.id)
    ).all()
    for index, item in enumerate(tasks):
        if item.position != index:
            item.position = index
            session.add(item)


@router.get("/projects/{project_id}/tasks", response_model=Page[TaskRead])
def list_tasks(
    project_id: int,
    current_user: CurrentUser,
    session: DbSession,
    task_status: list[TaskStatus] | None = Query(
        default=None,
        alias="status",
        description="Birden fazla verilebilir: ?status=todo&status=done",
    ),
    priority: TaskPriority | None = Query(default=None),
    assignee_id: int | None = Query(default=None),
    milestone_id: int | None = Query(default=None),
    release_id: int | None = Query(default=None),
    label_id: int | None = Query(default=None),
    q: str | None = Query(
        default=None,
        max_length=120,
        description="Başlık/açıklama veya görev numarası (12, DEVT-12)",
    ),
    cursor: str | None = Query(default=None, description="Önceki sayfanın `next_cursor` değeri"),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[TaskRead]:
    get_project_for_user(session, project_id, current_user)

    statement = select(Task).where(Task.project_id == project_id)
    if task_status:
        statement = statement.where(Task.status.in_(task_status))
    if priority is not None:
        statement = statement.where(Task.priority == priority)
    if assignee_id is not None:
        statement = statement.where(Task.assignee_id == assignee_id)
    if milestone_id is not None:
        statement = statement.where(Task.milestone_id == milestone_id)
    if release_id is not None:
        statement = statement.where(Task.release_id == release_id)
    if label_id is not None:
        statement = statement.where(
            Task.id.in_(select(TaskLabelLink.task_id).where(TaskLabelLink.label_id == label_id))
        )
    if q and q.strip():
        needle = q.strip()
        pattern = f"%{needle.lower()}%"
        matches = [Task.title.ilike(pattern), Task.description.ilike(pattern)]
        number = TASK_NUMBER_PATTERN.match(needle)
        if number:
            matches.append(Task.number == int(number.group(1)))
        statement = statement.where(or_(*matches))

    total = count_rows(session, statement) if cursor is None else None
    tasks, next_cursor = paginate(
        session, statement, [Task.position, Task.id], cursor=cursor, limit=limit
    )
    return Page(items=tasks_to_read(session, tasks), next_cursor=next_cursor, total=total)


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    project_id: int, payload: TaskCreate, current_user: CurrentUser, session: DbSession
) -> TaskRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    _ensure_assignee(session, project, payload.assignee_id)
    _ensure_milestone(session, project_id, payload.milestone_id)
    _ensure_release(session, project_id, payload.release_id)
    labels = _resolve_labels(session, project_id, payload.label_ids)

    task = Task(
        project_id=project_id,
        number=next_task_number(session, project),
        title=payload.title,
        description=payload.description.strip(),
        status=payload.status,
        priority=payload.priority,
        assignee_id=payload.assignee_id,
        milestone_id=payload.milestone_id,
        release_id=payload.release_id,
        created_by_id=current_user.id or 0,
        due_date=payload.due_date,
        estimate_hours=payload.estimate_hours,
        position=next_task_position(session, project_id, payload.status),
        completed_at=utcnow() if payload.status == TaskStatus.DONE else None,
        labels=labels,
    )
    session.add(task)
    session.commit()
    session.refresh(task)

    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="task.created",
        message=f'{current_user.full_name} "{task.title}" görevini oluşturdu',
        entity_type="task",
        entity_id=task.id,
    )
    if task.assignee_id is not None:
        notify(
            session,
            user_id=task.assignee_id,
            actor=current_user,
            project_id=project_id,
            task_id=task.id,
            notification_type=NotificationType.ASSIGNED,
            message=f'{current_user.full_name} sana "{task.title}" görevini atadı',
        )
    session.commit()
    return task_to_read(session, task)


@router.post(
    "/tasks/{task_id}/postmortem",
    response_model=ProjectNoteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_postmortem(
    task_id: int, current_user: CurrentUser, session: DbSession
) -> ProjectNoteRead:
    """Görev için postmortem notu taslağı oluşturur (zorunlu değil; olay görevlerinde önerilir).

    Zaman çizelgesi ve etki servisin kontrol kayıtlarından doldurulur; görev başına tek not.
    """
    task, project = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    existing = session.exec(
        select(ProjectNote).where(ProjectNote.incident_task_id == task_id)
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu görevin postmortem notu zaten var",
        )

    title, body = build_postmortem(session, task, project)
    note = ProjectNote(
        project_id=project.id or 0,
        title=title,
        body=body,
        author_id=current_user.id or 0,
        incident_task_id=task.id,
    )
    project.updated_at = utcnow()
    session.add(note)
    session.add(project)
    session.flush()
    log_activity(
        session,
        project_id=project.id or 0,
        actor=current_user,
        action="postmortem.created",
        message=f"{current_user.full_name} {project.key}-{task.number} için postmortem notu açtı",
        entity_type="note",
        entity_id=note.id,
    )
    session.commit()
    session.refresh(note)
    return note_to_read(session, note)


@router.get("/tasks/{task_id}", response_model=TaskRead)
def get_task(task_id: int, current_user: CurrentUser, session: DbSession) -> TaskRead:
    task, _ = get_task_for_user(session, task_id, current_user)
    return task_to_read(session, task)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int, payload: TaskUpdate, current_user: CurrentUser, session: DbSession
) -> TaskRead:
    task, project = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    data = payload.model_dump(exclude_unset=True)
    old_status = task.status
    old_assignee = task.assignee_id

    if "assignee_id" in data:
        _ensure_assignee(session, project, data["assignee_id"])
    if "milestone_id" in data:
        _ensure_milestone(session, task.project_id, data["milestone_id"])
    if "release_id" in data:
        _ensure_release(session, task.project_id, data["release_id"])
    if "label_ids" in data and data["label_ids"] is not None:
        task.labels = _resolve_labels(session, task.project_id, data.pop("label_ids"))
    else:
        data.pop("label_ids", None)

    for field, value in data.items():
        if field == "title" and isinstance(value, str):
            value = value.strip()
        if field == "description" and isinstance(value, str):
            value = value.strip()
        setattr(task, field, value)

    if "status" in data and data["status"] != old_status:
        task.completed_at = utcnow() if task.status == TaskStatus.DONE else None
        task.position = next_task_position(session, task.project_id, task.status)
        session.add(task)
        session.flush()
        _reorder(session, task.project_id, old_status)
        _reorder(session, task.project_id, task.status)

    task.updated_at = utcnow()
    session.add(task)

    if "status" in data and data["status"] != old_status:
        log_activity(
            session,
            project_id=task.project_id,
            actor=current_user,
            action="task.status_changed",
            message=(
                f'{current_user.full_name} "{task.title}" görevini '
                f"{STATUS_LABELS[old_status]} → {STATUS_LABELS[task.status]} olarak taşıdı"
            ),
            entity_type="task",
            entity_id=task.id,
        )
    if "assignee_id" in data and data["assignee_id"] != old_assignee:
        log_activity(
            session,
            project_id=task.project_id,
            actor=current_user,
            action="task.assigned",
            message=f'{current_user.full_name} "{task.title}" görevinin atamasını güncelledi',
            entity_type="task",
            entity_id=task.id,
        )
        if data["assignee_id"] is not None:
            notify(
                session,
                user_id=data["assignee_id"],
                actor=current_user,
                project_id=task.project_id,
                task_id=task.id,
                notification_type=NotificationType.ASSIGNED,
                message=f'{current_user.full_name} sana "{task.title}" görevini atadı',
            )

    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.patch("/tasks/{task_id}/move", response_model=TaskRead)
def move_task(
    task_id: int, payload: TaskMove, current_user: CurrentUser, session: DbSession
) -> TaskRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    source_status = task.status

    # Hedef kolondaki sıraya yerleştir.
    siblings = [
        item
        for item in session.exec(
            select(Task)
            .where(Task.project_id == task.project_id, Task.status == payload.status)
            .order_by(Task.position, Task.id)
        ).all()
        if item.id != task.id
    ]
    index = min(payload.position, len(siblings))
    siblings.insert(index, task)
    for position, item in enumerate(siblings):
        item.position = position
        item.status = payload.status
        if item.id == task.id and source_status != payload.status:
            item.completed_at = utcnow() if payload.status == TaskStatus.DONE else None
        session.add(item)

    if source_status != payload.status:
        session.flush()
        _reorder(session, task.project_id, source_status)
        log_activity(
            session,
            project_id=task.project_id,
            actor=current_user,
            action="task.status_changed",
            message=(
                f'{current_user.full_name} "{task.title}" görevini '
                f"{STATUS_LABELS[source_status]} → {STATUS_LABELS[payload.status]} olarak taşıdı"
            ),
            entity_type="task",
            entity_id=task.id,
        )

    task.updated_at = utcnow()
    session.add(task)
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, current_user: CurrentUser, session: DbSession) -> None:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    title = task.title
    project_id = task.project_id
    from app.models.comment import Comment

    comments = session.exec(select(Comment).where(Comment.task_id == task_id)).all()
    for comment in comments:
        session.delete(comment)
    session.execute(delete(TaskLabelLink).where(TaskLabelLink.task_id == task_id))
    session.execute(
        delete(TaskDependency).where(
            or_(TaskDependency.task_id == task_id, TaskDependency.blocked_by_task_id == task_id)
        )
    )
    session.execute(delete(TaskChecklistItem).where(TaskChecklistItem.task_id == task_id))
    # Postmortem notu proje hafızasıdır: görev silinse de kalır, yalnızca bağ kalkar.
    session.execute(
        update(ProjectNote)
        .where(ProjectNote.incident_task_id == task_id)  # type: ignore[arg-type]
        .values(incident_task_id=None)
    )
    session.execute(delete(TimeEntry).where(TimeEntry.task_id == task_id))
    # Servis düşme/düzelme bildirimleri izleme geçmişidir: görev silinse de kalır.
    session.execute(
        update(Notification)
        .where(Notification.task_id == task_id, Notification.type.in_(SERVICE_NOTIFICATIONS))  # type: ignore[attr-defined]
        .values(task_id=None)
    )
    session.execute(delete(Notification).where(Notification.task_id == task_id))
    session.delete(task)

    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="task.deleted",
        message=f'{current_user.full_name} "{title}" görevini sildi',
        entity_type="task",
        entity_id=task_id,
    )
    session.commit()
