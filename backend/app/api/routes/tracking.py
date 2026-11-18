"""Görev checklist'i ve zaman kaydı uç noktaları."""

from datetime import date

from fastapi import APIRouter, HTTPException, status
from sqlmodel import Session, func, select

from app.api.deps import CurrentUser, DbSession, get_task_for_user, project_role
from app.core.security import utcnow
from app.models.project import Role
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.models.user import User
from app.schemas.task import TaskRead
from app.schemas.tracking import (
    ChecklistItemCreate,
    ChecklistItemUpdate,
    TimeEntryCreate,
    TimeEntryRead,
)
from app.services.serializers import task_to_read, user_brief

router = APIRouter(tags=["tracking"])


def _checklist_item_or_404(session: Session, task_id: int, item_id: int) -> TaskChecklistItem:
    item = session.get(TaskChecklistItem, item_id)
    if item is None or item.task_id != task_id:
        raise HTTPException(status_code=404, detail="Checklist maddesi bulunamadı")
    return item


def _time_entry_to_read(session: Session, entry: TimeEntry) -> TimeEntryRead:
    return TimeEntryRead(
        id=entry.id or 0,
        task_id=entry.task_id,
        hours=entry.hours,
        note=entry.note,
        spent_on=entry.spent_on,
        user=user_brief(session.get(User, entry.user_id)),
        created_at=entry.created_at,
    )


@router.post(
    "/tasks/{task_id}/checklist", response_model=TaskRead, status_code=status.HTTP_201_CREATED
)
def add_checklist_item(
    task_id: int,
    payload: ChecklistItemCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> TaskRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    position = session.exec(
        select(func.count())
        .select_from(TaskChecklistItem)
        .where(TaskChecklistItem.task_id == task_id)
    ).one()

    session.add(
        TaskChecklistItem(task_id=task_id, title=payload.title, position=int(position or 0))
    )
    task.updated_at = utcnow()
    session.add(task)
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.patch("/tasks/{task_id}/checklist/{item_id}", response_model=TaskRead)
def update_checklist_item(
    task_id: int,
    item_id: int,
    payload: ChecklistItemUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> TaskRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    item = _checklist_item_or_404(session, task_id, item_id)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(item, field, value)
    session.add(item)
    task.updated_at = utcnow()
    session.add(task)
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.delete("/tasks/{task_id}/checklist/{item_id}", response_model=TaskRead)
def delete_checklist_item(
    task_id: int, item_id: int, current_user: CurrentUser, session: DbSession
) -> TaskRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    item = _checklist_item_or_404(session, task_id, item_id)
    session.delete(item)
    task.updated_at = utcnow()
    session.add(task)
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.get("/tasks/{task_id}/time", response_model=list[TimeEntryRead])
def list_time_entries(
    task_id: int, current_user: CurrentUser, session: DbSession
) -> list[TimeEntryRead]:
    get_task_for_user(session, task_id, current_user)
    entries = session.exec(
        select(TimeEntry)
        .where(TimeEntry.task_id == task_id)
        .order_by(TimeEntry.spent_on.desc(), TimeEntry.id.desc())
    ).all()
    return [_time_entry_to_read(session, entry) for entry in entries]


@router.post(
    "/tasks/{task_id}/time", response_model=TimeEntryRead, status_code=status.HTTP_201_CREATED
)
def add_time_entry(
    task_id: int,
    payload: TimeEntryCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> TimeEntryRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    entry = TimeEntry(
        task_id=task_id,
        user_id=current_user.id or 0,
        hours=payload.hours,
        note=payload.note,
        spent_on=payload.spent_on or date.today(),
    )
    session.add(entry)
    task.updated_at = utcnow()
    session.add(task)
    session.commit()
    session.refresh(entry)
    return _time_entry_to_read(session, entry)


@router.delete("/tasks/{task_id}/time/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_time_entry(
    task_id: int, entry_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    task, project = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    entry = session.get(TimeEntry, entry_id)
    if entry is None or entry.task_id != task_id:
        raise HTTPException(status_code=404, detail="Zaman kaydı bulunamadı")

    role = project_role(session, project, current_user)
    if entry.user_id != current_user.id and role not in {Role.ADMIN, Role.OWNER}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu zaman kaydını yalnızca sahibi veya proje yöneticileri silebilir",
        )

    session.delete(entry)
    task.updated_at = utcnow()
    session.add(task)
    session.commit()
