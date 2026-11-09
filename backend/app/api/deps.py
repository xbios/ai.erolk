"""Ortak bağımlılıklar: oturum, kimlik ve proje yetkilendirmesi."""

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from app.core.security import decode_token
from app.db.session import get_session
from app.models.project import ROLE_LEVEL, Project, ProjectMember, Role
from app.models.task import Task
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False, description="JWT erişim anahtarı")

DbSession = Annotated[Session, Depends(get_session)]


def _unauthorized(detail: str = "Oturum geçersiz veya süresi dolmuş") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: DbSession,
) -> User:
    if credentials is None or not credentials.credentials:
        raise _unauthorized("Oturum bulunamadı")

    user_id = decode_token(credentials.credentials)
    if user_id is None or not user_id.isdigit():
        raise _unauthorized()

    user = session.get(User, int(user_id))
    if user is None or not user.is_active:
        raise _unauthorized("Kullanıcı bulunamadı veya pasif")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def project_role(session: Session, project: Project, user: User) -> Role | None:
    if project.owner_id == user.id:
        return Role.OWNER
    membership = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user.id
        )
    ).first()
    return membership.role if membership else None


def get_project_for_user(
    session: Session,
    project_id: int,
    user: User,
    min_role: Role = Role.VIEWER,
) -> Project:
    project = session.get(Project, project_id)
    role = project_role(session, project, user) if project else None
    if project is None or role is None:
        raise HTTPException(status_code=404, detail="Proje bulunamadı")
    if ROLE_LEVEL[role] < ROLE_LEVEL[min_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu işlem için proje yetkiniz yeterli değil",
        )
    return project


def get_task_for_user(
    session: Session,
    task_id: int,
    user: User,
    min_role: Role = Role.VIEWER,
) -> tuple[Task, Project]:
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Görev bulunamadı")
    project = get_project_for_user(session, task.project_id, user, min_role)
    return task, project
