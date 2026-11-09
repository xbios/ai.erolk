"""Aktivite kaydı yardımcıları."""

from sqlmodel import Session

from app.models.activity import Activity
from app.models.user import User


def log_activity(
    session: Session,
    *,
    project_id: int,
    actor: User,
    action: str,
    message: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> Activity:
    """Akışa bir kayıt ekler. Commit çağıran tarafa aittir."""
    activity = Activity(
        project_id=project_id,
        actor_id=actor.id or 0,
        action=action,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    session.add(activity)
    return activity
