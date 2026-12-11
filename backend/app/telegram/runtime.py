"""Telegram botunun uygulama içi döngüsü: long-polling + bildirim teslimi.

İzleme döngüsü gibi tek instance varsayar: aynı token ile iki süreç `getUpdates`
çağırırsa Telegram 409 döndürür. Webhook gerekmez; localhost'ta da çalışır.
"""

import asyncio
import logging
from collections.abc import Awaitable

from sqlmodel import Session

from app.core.config import settings
from app.core.security import utcnow
from app.db.session import engine
from app.telegram.bot import (
    COMMANDS,
    disable_notifications,
    handle_update,
    mark_delivered,
    pending_deliveries,
)
from app.telegram.client import TelegramApiError, TelegramClient
from app.telegram.state import bot_state

logger = logging.getLogger("devtrack.telegram")


class _Stopped(Exception):
    pass


async def _sleep(stop_event: asyncio.Event, seconds: float) -> bool:
    """`seconds` kadar bekler; durdurma istendiyse True döner."""
    try:
        await asyncio.wait_for(stop_event.wait(), timeout=seconds)
        return True
    except TimeoutError:
        return False


async def _until_stopped[T](awaitable: Awaitable[T], stop_event: asyncio.Event) -> T:
    """Uzun süren bir çağrıyı durdurma isteğiyle yarıştırır (long-poll kapanışı için)."""
    work = asyncio.ensure_future(awaitable)
    stopper = asyncio.ensure_future(stop_event.wait())
    done, pending = await asyncio.wait({work, stopper}, return_when=asyncio.FIRST_COMPLETED)
    for item in pending:
        item.cancel()
    if work in done:
        return work.result()
    raise _Stopped


async def _bootstrap(client: TelegramClient, stop_event: asyncio.Event) -> bool:
    while not stop_event.is_set():
        try:
            me = await client.get_me()
        except TelegramApiError as exc:
            if exc.status_code in (401, 404):
                logger.error("Telegram bot token rejected; bot disabled (%s)", exc)
                return False
            logger.warning("Telegram getMe failed, retrying: %s", exc)
            if await _sleep(stop_event, 15):
                return False
            continue

        bot_state.username = me.get("username")
        try:
            await client.set_my_commands(COMMANDS)
        except TelegramApiError as exc:
            logger.warning("Telegram setMyCommands failed: %s", exc)
        logger.info("Telegram bot ready: @%s", bot_state.username)
        return True
    return False


async def _send(client: TelegramClient, chat_id: int, text: str) -> None:
    try:
        await client.send_message(chat_id, text)
    except TelegramApiError as exc:
        logger.warning("Telegram reply failed (chat=%s): %s", chat_id, exc)


async def _poll_updates(client: TelegramClient, stop_event: asyncio.Event) -> None:
    offset: int | None = None
    while not stop_event.is_set():
        try:
            updates = await _until_stopped(
                client.get_updates(offset, settings.telegram_poll_timeout_seconds), stop_event
            )
        except _Stopped:
            return
        except TelegramApiError as exc:
            if exc.status_code == 409:
                logger.error(
                    "Telegram getUpdates conflict: a webhook is set or another instance "
                    "is polling with the same token"
                )
            else:
                logger.warning("Telegram getUpdates failed: %s", exc)
            if await _sleep(stop_event, 10):
                return
            continue

        for update in updates:
            offset = int(update["update_id"]) + 1
            try:
                with Session(engine) as session:
                    replies = handle_update(session, update)
            except Exception:
                logger.exception("Telegram update handling failed")
                continue
            for message in replies:
                await _send(client, message.chat_id, message.text)


async def deliver_pending(client: TelegramClient) -> int:
    """Bekleyen bildirimleri gönderir, gönderilen mesaj sayısını döndürür."""
    with Session(engine) as session:
        deliveries = pending_deliveries(session, utcnow())

    sent = 0
    blocked_links: set[int] = set()
    for delivery in deliveries:
        if delivery.link_id in blocked_links:
            continue
        try:
            await client.send_message(delivery.chat_id, delivery.text)
        except TelegramApiError as exc:
            if exc.status_code == 403:
                # Kullanıcı botu engellemiş veya sohbeti silmiş.
                with Session(engine) as session:
                    disable_notifications(session, delivery.link_id)
                logger.warning(
                    "Telegram chat unreachable; notifications disabled (link=%s)", delivery.link_id
                )
                blocked_links.add(delivery.link_id)
            elif exc.status_code == 400:
                # Kalıcı hata: mesaj atlanır ki kuyruk tıkanmasın.
                logger.warning(
                    "Telegram rejected notification %s: %s", delivery.notification_id, exc
                )
                with Session(engine) as session:
                    mark_delivered(session, delivery.link_id, delivery.notification_id)
            else:
                # Geçici hata (429, ağ): sıra korunur, sonraki turda yeniden denenir.
                logger.warning("Telegram delivery deferred: %s", exc)
                blocked_links.add(delivery.link_id)
            continue

        with Session(engine) as session:
            mark_delivered(session, delivery.link_id, delivery.notification_id)
        sent += 1
    return sent


async def _delivery_loop(client: TelegramClient, stop_event: asyncio.Event) -> None:
    while not await _sleep(stop_event, settings.telegram_delivery_seconds):
        try:
            await deliver_pending(client)
        except Exception:
            logger.exception("Telegram delivery tick failed")


async def telegram_loop(stop_event: asyncio.Event) -> None:
    client = TelegramClient(settings.telegram_bot_token)
    try:
        if await _bootstrap(client, stop_event):
            await asyncio.gather(
                _poll_updates(client, stop_event), _delivery_loop(client, stop_event)
            )
    finally:
        bot_state.username = None
        await client.aclose()
        logger.info("Telegram bot stopped")
