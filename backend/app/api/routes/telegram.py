"""Telegram hesap bağlantısı uç noktaları (ayarlar sayfası)."""

import secrets
from datetime import timedelta

from fastapi import APIRouter, HTTPException, status
from sqlmodel import Session, select

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.security import utcnow
from app.models.telegram import TelegramLink
from app.models.user import User
from app.schemas.telegram import TelegramLinkCode, TelegramSettingsUpdate, TelegramStatus
from app.services.notifications import latest_notification_id
from app.telegram.state import bot_state

router = APIRouter(prefix="/telegram", tags=["telegram"])


def _link_for(session: Session, user: User) -> TelegramLink | None:
    return session.exec(select(TelegramLink).where(TelegramLink.user_id == user.id)).first()


def _status(link: TelegramLink | None) -> TelegramStatus:
    linked = link is not None and link.chat_id is not None
    return TelegramStatus(
        configured=settings.telegram_enabled,
        bot_username=bot_state.username,
        linked=linked,
        telegram_username=link.telegram_username if linked and link else None,
        notifications_enabled=link.notifications_enabled if link else True,
        linked_at=link.linked_at if linked and link else None,
    )


@router.get("", response_model=TelegramStatus)
def telegram_status(current_user: CurrentUser, session: DbSession) -> TelegramStatus:
    return _status(_link_for(session, current_user))


@router.post("/link-code", response_model=TelegramLinkCode)
def create_link_code(current_user: CurrentUser, session: DbSession) -> TelegramLinkCode:
    """Tek kullanımlık, kısa ömürlü bağlantı kodu üretir (önceki kod geçersizleşir)."""
    if not settings.telegram_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram botu yapılandırılmamış (TELEGRAM_BOT_TOKEN)",
        )

    link = _link_for(session, current_user) or TelegramLink(user_id=current_user.id or 0)
    # token_urlsafe yalnızca [A-Za-z0-9_-] üretir: Telegram'ın /start parametresiyle uyumlu.
    link.link_code = secrets.token_urlsafe(18)
    link.code_expires_at = utcnow() + timedelta(minutes=settings.telegram_link_code_minutes)
    session.add(link)
    session.commit()
    session.refresh(link)

    code = link.link_code or ""
    username = bot_state.username
    return TelegramLinkCode(
        code=code,
        expires_at=link.code_expires_at,
        start_command=f"/start {code}",
        deep_link=f"https://t.me/{username}?start={code}" if username else None,
    )


@router.patch("", response_model=TelegramStatus)
def update_telegram_settings(
    payload: TelegramSettingsUpdate, current_user: CurrentUser, session: DbSession
) -> TelegramStatus:
    link = _link_for(session, current_user)
    if link is None or link.chat_id is None:
        raise HTTPException(status_code=404, detail="Telegram hesabı bağlı değil")

    if payload.notifications_enabled and not link.notifications_enabled:
        # Sessizdeyken biriken bildirimler toplu gönderilmez.
        link.last_notification_id = latest_notification_id(session, current_user.id or 0)
    link.notifications_enabled = payload.notifications_enabled
    session.add(link)
    session.commit()
    session.refresh(link)
    return _status(link)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def unlink_telegram(current_user: CurrentUser, session: DbSession) -> None:
    link = _link_for(session, current_user)
    if link is not None:
        session.delete(link)
        session.commit()
