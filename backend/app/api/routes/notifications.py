"""Uygulama içi bildirim uç noktaları."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, update
from sqlmodel import select

from app.api.deps import CurrentUser, DbSession
from app.models.notification import Notification
from app.schemas.notification import NotificationRead, UnreadCount
from app.schemas.pagination import Page
from app.services.pagination import paginate
from app.services.serializers import notification_to_read

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationRead])
def list_notifications(
    current_user: CurrentUser,
    session: DbSession,
    unread_only: bool = Query(default=False),
    cursor: str | None = Query(default=None, description="Önceki sayfanın `next_cursor` değeri"),
    limit: int = Query(default=20, ge=1, le=100),
) -> Page[NotificationRead]:
    statement = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        statement = statement.where(Notification.is_read.is_(False))

    notifications, next_cursor = paginate(
        session,
        statement,
        [Notification.created_at, Notification.id],
        cursor=cursor,
        limit=limit,
        descending=True,
    )
    return Page(
        items=[notification_to_read(session, item) for item in notifications],
        next_cursor=next_cursor,
    )


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(current_user: CurrentUser, session: DbSession) -> UnreadCount:
    count = session.exec(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
    ).one()
    return UnreadCount(count=int(count or 0))


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int, current_user: CurrentUser, session: DbSession
) -> NotificationRead:
    notification = session.get(Notification, notification_id)
    if notification is None or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Bildirim bulunamadı")

    notification.is_read = True
    session.add(notification)
    session.commit()
    session.refresh(notification)
    return notification_to_read(session, notification)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(current_user: CurrentUser, session: DbSession) -> None:
    session.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    session.commit()
