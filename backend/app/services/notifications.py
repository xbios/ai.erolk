"""Bildirim üretimi ve bahsetme (mention) çözümleme yardımcıları."""

from sqlalchemy import func
from sqlmodel import Session, select

from app.models.notification import Notification, NotificationType
from app.models.project import Project, ProjectMember
from app.models.user import User


def notify(
    session: Session,
    *,
    user_id: int | None,
    actor: User,
    project_id: int,
    task_id: int | None,
    notification_type: NotificationType,
    message: str,
) -> Notification | None:
    """Bildirimi kuyruğa ekler; commit çağıran tarafa aittir.

    Kişinin kendisine bildirim üretilmez.
    """
    if not user_id or user_id == actor.id:
        return None

    notification = Notification(
        user_id=user_id,
        actor_id=actor.id or 0,
        project_id=project_id,
        task_id=task_id,
        type=notification_type,
        message=message,
    )
    session.add(notification)
    return notification


def latest_notification_id(session: Session, user_id: int) -> int:
    """Kullanıcının en yeni bildiriminin kimliği (Telegram teslim imleci için)."""
    latest = session.exec(
        select(func.max(Notification.id)).where(Notification.user_id == user_id)
    ).one()
    return latest or 0


def project_members(session: Session, project: Project) -> list[User]:
    """Proje sahibi + üyeler (tekrarsız)."""
    user_ids = {project.owner_id}
    user_ids.update(
        session.exec(
            select(ProjectMember.user_id).where(ProjectMember.project_id == project.id)
        ).all()
    )
    users = [session.get(User, user_id) for user_id in user_ids]
    return [user for user in users if user is not None]


def mentioned_users(session: Session, project: Project, body: str) -> list[User]:
    """Yorum gövdesindeki `@Ad Soyad` ifadelerini proje üyeleriyle eşleştirir."""
    text = body.casefold()
    return [
        user
        for user in project_members(session, project)
        if f"@{user.full_name}".casefold() in text
    ]
