"""Kullanıcı listesi (atama ve ekip seçicileri için)."""

from fastapi import APIRouter, Query
from sqlmodel import select

from app.api.deps import CurrentUser, DbSession
from app.models.project import Project, ProjectMember
from app.models.user import User
from app.schemas.user import UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(
    current_user: CurrentUser,
    session: DbSession,
    q: str | None = Query(default=None, max_length=80, description="Ad veya e-posta araması"),
) -> list[UserRead]:
    """Kullanıcının ortak projelerinde bulunduğu kişileri listeler."""
    owned = session.exec(select(Project.id).where(Project.owner_id == current_user.id)).all()
    member_of = session.exec(
        select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
    ).all()
    project_ids = {project_id for project_id in [*owned, *member_of] if project_id is not None}

    visible_ids: set[int] = {current_user.id or 0}
    if project_ids:
        co_members = session.exec(
            select(ProjectMember.user_id).where(ProjectMember.project_id.in_(project_ids))
        ).all()
        owners = session.exec(select(Project.owner_id).where(Project.id.in_(project_ids))).all()
        visible_ids.update(co_members)
        visible_ids.update(owners)

    statement = select(User).where(User.id.in_(visible_ids), User.is_active == True)  # noqa: E712
    if q:
        pattern = f"%{q.strip().lower()}%"
        statement = statement.where(User.full_name.ilike(pattern) | User.email.ilike(pattern))

    users = session.exec(statement.order_by(User.full_name)).all()
    return [
        UserRead(
            id=user.id or 0,
            full_name=user.full_name,
            email=user.email,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        for user in users
    ]
