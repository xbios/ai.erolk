"""Yol haritası, sürüm kaydı ve görev bağımlılığı uç noktaları."""

from datetime import date

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import update
from sqlmodel import Session, select

from app.api.deps import CurrentUser, DbSession, get_project_for_user, get_task_for_user
from app.core.security import utcnow
from app.models.planning import Milestone, Release, ReleaseStatus, TaskDependency
from app.models.project import Role
from app.models.task import Task
from app.schemas.planning import (
    MilestoneCreate,
    MilestoneRead,
    MilestoneUpdate,
    ReleaseChangelog,
    ReleaseCollectResult,
    ReleaseCreate,
    ReleaseRead,
    ReleaseUpdate,
    TaskDependencyCreate,
)
from app.schemas.task import TaskRead
from app.services.activity import log_activity
from app.services.changelog import build_changelog, collectable_tasks
from app.services.serializers import milestone_to_read, release_to_read, task_to_read

router = APIRouter(tags=["planning"])


def _milestone_or_404(session: Session, project_id: int, milestone_id: int) -> Milestone:
    milestone = session.get(Milestone, milestone_id)
    if milestone is None or milestone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Milestone bulunamadı")
    return milestone


def _release_or_404(session: Session, project_id: int, release_id: int) -> Release:
    release = session.get(Release, release_id)
    if release is None or release.project_id != project_id:
        raise HTTPException(status_code=404, detail="Sürüm kaydı bulunamadı")
    return release


def _would_create_cycle(session: Session, task_id: int, blocker_id: int) -> bool:
    """blocker_id zincirinde task_id varsa yeni bağlantı döngü oluşturur."""
    seen: set[int] = set()
    stack = [blocker_id]
    while stack:
        current = stack.pop()
        if current == task_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        parents = session.exec(
            select(TaskDependency.blocked_by_task_id).where(TaskDependency.task_id == current)
        ).all()
        stack.extend(parents)
    return False


@router.get("/projects/{project_id}/milestones", response_model=list[MilestoneRead])
def list_milestones(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[MilestoneRead]:
    get_project_for_user(session, project_id, current_user)
    milestones = session.exec(select(Milestone).where(Milestone.project_id == project_id)).all()
    ordered = sorted(
        milestones,
        key=lambda item: (item.due_date is None, item.due_date or date.max, item.id or 0),
    )
    return [milestone_to_read(session, milestone) for milestone in ordered]


@router.post(
    "/projects/{project_id}/milestones",
    response_model=MilestoneRead,
    status_code=status.HTTP_201_CREATED,
)
def create_milestone(
    project_id: int,
    payload: MilestoneCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> MilestoneRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    milestone = Milestone(
        project_id=project_id,
        title=payload.title,
        description=payload.description.strip(),
        due_date=payload.due_date,
    )
    project.updated_at = utcnow()
    session.add(milestone)
    session.add(project)
    session.flush()
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="milestone.created",
        message=f'{current_user.full_name} "{milestone.title}" milestone ekledi',
        entity_type="milestone",
        entity_id=milestone.id,
    )
    session.commit()
    session.refresh(milestone)
    return milestone_to_read(session, milestone)


@router.patch("/projects/{project_id}/milestones/{milestone_id}", response_model=MilestoneRead)
def update_milestone(
    project_id: int,
    milestone_id: int,
    payload: MilestoneUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> MilestoneRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    milestone = _milestone_or_404(session, project_id, milestone_id)
    data = payload.model_dump(exclude_unset=True)

    completed = data.pop("completed", None)
    if completed is True and milestone.completed_at is None:
        milestone.completed_at = utcnow()
    elif completed is False:
        milestone.completed_at = None

    for field, value in data.items():
        if field == "description" and isinstance(value, str):
            value = value.strip()
        setattr(milestone, field, value)
    milestone.updated_at = utcnow()
    project.updated_at = utcnow()
    session.add(milestone)
    session.add(project)

    if completed is not None and "title" not in data:
        action = "milestone.completed" if completed else "milestone.reopened"
        message = (
            f'{current_user.full_name} "{milestone.title}" milestone tamamladı'
            if completed
            else f'{current_user.full_name} "{milestone.title}" milestone yeniden açtı'
        )
    else:
        action = "milestone.updated"
        message = f'{current_user.full_name} "{milestone.title}" milestone güncelledi'

    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action=action,
        message=message,
        entity_type="milestone",
        entity_id=milestone.id,
    )
    session.commit()
    session.refresh(milestone)
    return milestone_to_read(session, milestone)


@router.delete(
    "/projects/{project_id}/milestones/{milestone_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_milestone(
    project_id: int, milestone_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    milestone = _milestone_or_404(session, project_id, milestone_id)
    title = milestone.title

    session.execute(update(Task).where(Task.milestone_id == milestone_id).values(milestone_id=None))
    project.updated_at = utcnow()
    session.add(project)
    session.delete(milestone)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="milestone.deleted",
        message=f'{current_user.full_name} "{title}" milestone sildi',
        entity_type="milestone",
        entity_id=milestone_id,
    )
    session.commit()


@router.get("/projects/{project_id}/releases", response_model=list[ReleaseRead])
def list_releases(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[ReleaseRead]:
    get_project_for_user(session, project_id, current_user)
    releases = session.exec(select(Release).where(Release.project_id == project_id)).all()
    ordered = sorted(
        releases,
        key=lambda item: (item.deployed_at or item.created_at, item.id or 0),
        reverse=True,
    )
    return [release_to_read(session, release) for release in ordered]


@router.post(
    "/projects/{project_id}/releases",
    response_model=ReleaseRead,
    status_code=status.HTTP_201_CREATED,
)
def create_release(
    project_id: int,
    payload: ReleaseCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> ReleaseRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    deployed_at = payload.deployed_at
    if payload.status == ReleaseStatus.DEPLOYED and deployed_at is None:
        deployed_at = utcnow()

    release = Release(
        project_id=project_id,
        version=payload.version,
        environment=payload.environment,
        status=payload.status,
        commit_ref=payload.commit_ref,
        notes=payload.notes.strip(),
        deployed_at=deployed_at,
        created_by_id=current_user.id or 0,
    )
    project.updated_at = utcnow()
    session.add(release)
    session.add(project)
    session.flush()
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="release.created",
        message=(
            f'{current_user.full_name} "{release.version}" sürümünü '
            f"{release.environment.value} ortamına kaydetti"
        ),
        entity_type="release",
        entity_id=release.id,
    )
    session.commit()
    session.refresh(release)
    return release_to_read(session, release)


@router.patch("/projects/{project_id}/releases/{release_id}", response_model=ReleaseRead)
def update_release(
    project_id: int,
    release_id: int,
    payload: ReleaseUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> ReleaseRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    release = _release_or_404(session, project_id, release_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("rollback_candidate") is None:
        data.pop("rollback_candidate", None)
    # Geri alınan sürüm artık aday değildir.
    if data.get("status") == ReleaseStatus.ROLLED_BACK:
        data["rollback_candidate"] = False

    if (
        data.get("status") == ReleaseStatus.DEPLOYED
        and "deployed_at" not in data
        and release.deployed_at is None
    ):
        release.deployed_at = utcnow()

    for field, value in data.items():
        if field == "notes" and isinstance(value, str):
            value = value.strip()
        setattr(release, field, value)
    project.updated_at = utcnow()
    session.add(release)
    session.add(project)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="release.updated",
        message=f'{current_user.full_name} "{release.version}" sürüm kaydını güncelledi',
        entity_type="release",
        entity_id=release.id,
    )
    session.commit()
    session.refresh(release)
    return release_to_read(session, release)


@router.post(
    "/projects/{project_id}/releases/{release_id}/collect",
    response_model=ReleaseCollectResult,
)
def collect_release_tasks(
    project_id: int, release_id: int, current_user: CurrentUser, session: DbSession
) -> ReleaseCollectResult:
    """Aynı ortamdaki önceki sürümden bu yana tamamlanmış, sürümsüz görevleri bu sürüme bağlar."""
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    release = _release_or_404(session, project_id, release_id)
    tasks, since = collectable_tasks(session, release)
    now = utcnow()
    for task in tasks:
        task.release_id = release.id
        task.updated_at = now
        session.add(task)
    if tasks:
        project.updated_at = now
        session.add(project)
        log_activity(
            session,
            project_id=project_id,
            actor=current_user,
            action="release.tasks_collected",
            message=(
                f'{current_user.full_name} "{release.version}" sürümüne '
                f"{len(tasks)} tamamlanmış görev ekledi"
            ),
            entity_type="release",
            entity_id=release.id,
        )
    session.commit()
    session.refresh(release)
    return ReleaseCollectResult(
        added=len(tasks), since=since, release=release_to_read(session, release)
    )


@router.get(
    "/projects/{project_id}/releases/{release_id}/changelog", response_model=ReleaseChangelog
)
def release_changelog(
    project_id: int, release_id: int, current_user: CurrentUser, session: DbSession
) -> ReleaseChangelog:
    """Sürüme bağlı tamamlanmış görevlerden Markdown changelog."""
    project = get_project_for_user(session, project_id, current_user)
    release = _release_or_404(session, project_id, release_id)
    markdown, task_count = build_changelog(session, release, project)
    return ReleaseChangelog(markdown=markdown, task_count=task_count)


@router.delete(
    "/projects/{project_id}/releases/{release_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_release(
    project_id: int, release_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    release = _release_or_404(session, project_id, release_id)
    version = release.version
    project.updated_at = utcnow()
    session.add(project)
    # Görevler kalır; yalnızca sürüm ve şüpheli sürüm bağları kalkar.
    session.execute(
        update(Task)
        .where(Task.suspected_release_id == release_id)  # type: ignore[arg-type]
        .values(suspected_release_id=None)
    )
    session.execute(
        update(Task)
        .where(Task.release_id == release_id)  # type: ignore[arg-type]
        .values(release_id=None)
    )
    session.delete(release)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="release.deleted",
        message=f'{current_user.full_name} "{version}" sürüm kaydını sildi',
        entity_type="release",
        entity_id=release_id,
    )
    session.commit()


@router.post(
    "/tasks/{task_id}/dependencies",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
)
def add_dependency(
    task_id: int,
    payload: TaskDependencyCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> TaskRead:
    task, project = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    blocker_id = payload.blocked_by_task_id
    if blocker_id == task_id:
        raise HTTPException(status_code=400, detail="Görev kendisine bağımlı olamaz")

    blocker = session.get(Task, blocker_id)
    if blocker is None or blocker.project_id != project.id:
        raise HTTPException(status_code=400, detail="Bağımlı görev bu projede bulunamadı")

    existing = session.exec(
        select(TaskDependency).where(
            TaskDependency.task_id == task_id,
            TaskDependency.blocked_by_task_id == blocker_id,
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Bu bağımlılık zaten kayıtlı")

    if _would_create_cycle(session, task_id, blocker_id):
        raise HTTPException(status_code=400, detail="Döngüsel bağımlılık oluşturamazsınız")

    session.add(TaskDependency(task_id=task_id, blocked_by_task_id=blocker_id))
    log_activity(
        session,
        project_id=project.id or 0,
        actor=current_user,
        action="task.dependency_added",
        message=(
            f'{current_user.full_name} "{task.title}" görevine "{blocker.title}" engelini ekledi'
        ),
        entity_type="task",
        entity_id=task_id,
    )
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)


@router.delete("/tasks/{task_id}/dependencies/{blocker_id}", response_model=TaskRead)
def remove_dependency(
    task_id: int, blocker_id: int, current_user: CurrentUser, session: DbSession
) -> TaskRead:
    task, project = get_task_for_user(session, task_id, current_user, Role.MEMBER)
    dependency = session.exec(
        select(TaskDependency).where(
            TaskDependency.task_id == task_id,
            TaskDependency.blocked_by_task_id == blocker_id,
        )
    ).first()
    if dependency is None:
        raise HTTPException(status_code=404, detail="Bağımlılık bulunamadı")

    blocker = session.get(Task, blocker_id)
    blocker_title = blocker.title if blocker is not None else "Bağımlı görev"
    session.delete(dependency)
    log_activity(
        session,
        project_id=project.id or 0,
        actor=current_user,
        action="task.dependency_removed",
        message=(
            f'{current_user.full_name} "{task.title}" görevinden '
            f'"{blocker_title}" engelini kaldırdı'
        ),
        entity_type="task",
        entity_id=task_id,
    )
    session.commit()
    session.refresh(task)
    return task_to_read(session, task)
