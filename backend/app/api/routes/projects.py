"""Proje, üye ve etiket uç noktaları."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import update
from sqlmodel import delete, or_, select

from app.api.deps import CurrentUser, DbSession, get_project_for_user
from app.core.security import utcnow
from app.models.activity import Activity
from app.models.comment import Comment
from app.models.decision import Decision
from app.models.notification import Notification
from app.models.planning import Milestone, Release, TaskDependency
from app.models.project import Project, ProjectMember, ProjectStatus, Role
from app.models.project_context import ProjectLink, ProjectNote
from app.models.service import MonitoredService, ServiceCheck
from app.models.task import Label, Task, TaskLabelLink
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.models.user import User
from app.schemas.comment import ActivityRead
from app.schemas.pagination import Page
from app.schemas.project import (
    LabelCreate,
    LabelRead,
    MemberAdd,
    MemberRead,
    MemberUpdate,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.services.activity import log_activity
from app.services.pagination import paginate
from app.services.serializers import activity_to_read, label_to_read, project_to_read, user_brief

router = APIRouter(prefix="/projects", tags=["projects"])


def _visible_project_ids(session, user: User) -> set[int]:
    owned = session.exec(select(Project.id).where(Project.owner_id == user.id)).all()
    joined = session.exec(
        select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    ).all()
    return {project_id for project_id in [*owned, *joined] if project_id is not None}


@router.get("", response_model=list[ProjectRead])
def list_projects(
    current_user: CurrentUser,
    session: DbSession,
    project_status: ProjectStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=80),
) -> list[ProjectRead]:
    visible = _visible_project_ids(session, current_user)
    if not visible:
        return []

    statement = select(Project).where(Project.id.in_(visible))
    if project_status is not None:
        statement = statement.where(Project.status == project_status)
    if q:
        pattern = f"%{q.strip().lower()}%"
        statement = statement.where(
            or_(
                Project.name.ilike(pattern),
                Project.key.ilike(pattern),
                Project.description.ilike(pattern),
            )
        )

    projects = session.exec(statement.order_by(Project.updated_at.desc())).all()
    return [project_to_read(session, project, current_user) for project in projects]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate, current_user: CurrentUser, session: DbSession
) -> ProjectRead:
    existing = session.exec(select(Project).where(Project.key == payload.key)).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"'{payload.key}' anahtarı zaten kullanılıyor")

    project = Project(
        key=payload.key,
        name=payload.name.strip(),
        description=payload.description.strip(),
        owner_id=current_user.id or 0,
    )
    session.add(project)
    session.commit()
    session.refresh(project)

    log_activity(
        session,
        project_id=project.id or 0,
        actor=current_user,
        action="project.created",
        message=f"{current_user.full_name} projeyi oluşturdu",
        entity_type="project",
        entity_id=project.id,
    )
    session.commit()
    return project_to_read(session, project, current_user)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, current_user: CurrentUser, session: DbSession) -> ProjectRead:
    project = get_project_for_user(session, project_id, current_user)
    return project_to_read(session, project, current_user)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: int, payload: ProjectUpdate, current_user: CurrentUser, session: DbSession
) -> ProjectRead:
    project = get_project_for_user(session, project_id, current_user, Role.ADMIN)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in data.items():
        setattr(project, field, value)
    project.updated_at = utcnow()
    session.add(project)

    log_activity(
        session,
        project_id=project.id or 0,
        actor=current_user,
        action="project.updated",
        message=f"{current_user.full_name} proje bilgilerini güncelledi",
        entity_type="project",
        entity_id=project.id,
    )
    session.commit()
    session.refresh(project)
    return project_to_read(session, project, current_user)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, current_user: CurrentUser, session: DbSession) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.OWNER)

    task_ids = session.exec(select(Task.id).where(Task.project_id == project_id)).all()
    if task_ids:
        session.execute(delete(Comment).where(Comment.task_id.in_(task_ids)))  # type: ignore[arg-type]
        session.execute(delete(TaskLabelLink).where(TaskLabelLink.task_id.in_(task_ids)))  # type: ignore[arg-type]
        session.execute(
            delete(TaskChecklistItem).where(TaskChecklistItem.task_id.in_(task_ids))  # type: ignore[arg-type]
        )
        session.execute(
            delete(TimeEntry).where(TimeEntry.task_id.in_(task_ids))  # type: ignore[arg-type]
        )
        session.execute(
            delete(TaskDependency).where(
                or_(
                    TaskDependency.task_id.in_(task_ids),  # type: ignore[arg-type]
                    TaskDependency.blocked_by_task_id.in_(task_ids),  # type: ignore[arg-type]
                )
            )
        )
    service_ids = session.exec(
        select(MonitoredService.id).where(MonitoredService.project_id == project_id)
    ).all()
    if service_ids:
        session.execute(delete(ServiceCheck).where(ServiceCheck.service_id.in_(service_ids)))  # type: ignore[arg-type]

    # Postmortem notları göreve bağlı (FK): görevlerden önce silinir.
    session.execute(delete(ProjectNote).where(ProjectNote.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Task).where(Task.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Label).where(Label.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(MonitoredService).where(MonitoredService.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Activity).where(Activity.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(ProjectLink).where(ProjectLink.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Milestone).where(Milestone.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Release).where(Release.project_id == project_id))  # type: ignore[arg-type]
    # Kararlar birbirine (superseded_by_id) bağlı; önce bağları çöz, sonra sil.
    session.execute(
        update(Decision)
        .where(Decision.project_id == project_id)  # type: ignore[arg-type]
        .values(superseded_by_id=None)
    )
    session.execute(delete(Decision).where(Decision.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(Notification).where(Notification.project_id == project_id))  # type: ignore[arg-type]
    session.execute(delete(ProjectMember).where(ProjectMember.project_id == project_id))  # type: ignore[arg-type]
    session.delete(project)
    session.commit()


@router.get("/{project_id}/members", response_model=list[MemberRead])
def list_members(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[MemberRead]:
    project = get_project_for_user(session, project_id, current_user)
    members = session.exec(
        select(ProjectMember).where(ProjectMember.project_id == project_id)
    ).all()

    result: list[MemberRead] = []
    owner = session.get(User, project.owner_id)
    if owner is not None:
        result.append(
            MemberRead(user=user_brief(owner), role=Role.OWNER, created_at=project.created_at)  # type: ignore[arg-type]
        )
    for member in members:
        user = session.get(User, member.user_id)
        if user is None:
            continue
        result.append(
            MemberRead(
                user=user_brief(user),  # type: ignore[arg-type]
                role=member.role,
                created_at=member.created_at,
            )
        )
    return result


@router.post(
    "/{project_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED
)
def add_member(
    project_id: int, payload: MemberAdd, current_user: CurrentUser, session: DbSession
) -> MemberRead:
    project = get_project_for_user(session, project_id, current_user, Role.ADMIN)
    if payload.role == Role.OWNER:
        raise HTTPException(status_code=400, detail="Proje sahibi rolü devredilemez")

    user = session.exec(select(User).where(User.email == payload.email.lower().strip())).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Bu e-posta ile kayıtlı kullanıcı bulunamadı")
    if user.id == project.owner_id:
        raise HTTPException(status_code=409, detail="Kullanıcı zaten proje sahibi")

    existing = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user.id
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Kullanıcı zaten bu projenin üyesi")

    member = ProjectMember(project_id=project_id, user_id=user.id or 0, role=payload.role)
    session.add(member)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="member.added",
        message=f"{current_user.full_name}, {user.full_name} kullanıcısını ekibe ekledi",
        entity_type="member",
        entity_id=user.id,
    )
    session.commit()
    session.refresh(member)
    return MemberRead(user=user_brief(user), role=member.role, created_at=member.created_at)  # type: ignore[arg-type]


@router.patch("/{project_id}/members/{user_id}", response_model=MemberRead)
def update_member_role(
    project_id: int,
    user_id: int,
    payload: MemberUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> MemberRead:
    project = get_project_for_user(session, project_id, current_user, Role.ADMIN)
    if user_id == project.owner_id:
        raise HTTPException(status_code=400, detail="Proje sahibinin rolü değiştirilemez")
    if payload.role == Role.OWNER:
        raise HTTPException(status_code=400, detail="Proje sahibi rolü devredilemez")

    member = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    ).first()
    if member is None:
        raise HTTPException(status_code=404, detail="Üyelik bulunamadı")

    member.role = payload.role
    session.add(member)
    session.commit()
    session.refresh(member)

    user = session.get(User, user_id)
    return MemberRead(user=user_brief(user), role=member.role, created_at=member.created_at)  # type: ignore[arg-type]


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    project_id: int, user_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.ADMIN)
    if user_id == project.owner_id:
        raise HTTPException(status_code=400, detail="Proje sahibi projeden çıkarılamaz")

    member = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    ).first()
    if member is None:
        raise HTTPException(status_code=404, detail="Üyelik bulunamadı")

    user = session.get(User, user_id)
    session.delete(member)
    if user is not None:
        log_activity(
            session,
            project_id=project_id,
            actor=current_user,
            action="member.removed",
            message=f"{current_user.full_name}, {user.full_name} kullanıcısını ekipten çıkardı",
            entity_type="member",
            entity_id=user.id,
        )
    session.commit()


@router.get("/{project_id}/labels", response_model=list[LabelRead])
def list_labels(project_id: int, current_user: CurrentUser, session: DbSession) -> list[LabelRead]:
    get_project_for_user(session, project_id, current_user)
    labels = session.exec(
        select(Label).where(Label.project_id == project_id).order_by(Label.name)
    ).all()
    return [label_to_read(label) for label in labels]


@router.post("/{project_id}/labels", response_model=LabelRead, status_code=status.HTTP_201_CREATED)
def create_label(
    project_id: int, payload: LabelCreate, current_user: CurrentUser, session: DbSession
) -> LabelRead:
    get_project_for_user(session, project_id, current_user, Role.MEMBER)
    label = Label(project_id=project_id, name=payload.name.strip(), color=payload.color)
    session.add(label)
    session.commit()
    session.refresh(label)
    return label_to_read(label)


@router.delete("/{project_id}/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_label(
    project_id: int, label_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    get_project_for_user(session, project_id, current_user, Role.MEMBER)
    label = session.get(Label, label_id)
    if label is None or label.project_id != project_id:
        raise HTTPException(status_code=404, detail="Etiket bulunamadı")
    session.execute(delete(TaskLabelLink).where(TaskLabelLink.label_id == label_id))  # type: ignore[arg-type]
    session.delete(label)
    session.commit()


@router.get("/{project_id}/activity", response_model=Page[ActivityRead])
def project_activity(
    project_id: int,
    current_user: CurrentUser,
    session: DbSession,
    cursor: str | None = Query(default=None, description="Önceki sayfanın `next_cursor` değeri"),
    limit: int = Query(default=30, ge=1, le=100),
) -> Page[ActivityRead]:
    get_project_for_user(session, project_id, current_user)
    activities, next_cursor = paginate(
        session,
        select(Activity).where(Activity.project_id == project_id),
        [Activity.created_at, Activity.id],
        cursor=cursor,
        limit=limit,
        descending=True,
    )
    return Page(
        items=[activity_to_read(session, activity) for activity in activities],
        next_cursor=next_cursor,
    )
