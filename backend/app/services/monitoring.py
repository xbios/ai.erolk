"""Servis sağlık kontrolleri ve arka plan zamanlayıcısı.

Not: Faz 1'de kontrol döngüsü uygulama süreci içinde çalışır (tek instance varsayımı).
Ölçekli kurulumda bu iş bir kuyruk worker'ına taşınacaktır (bkz. PLAN.md, Faz 3).
"""

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta

import httpx
from sqlmodel import Session, select

from app.core.config import settings
from app.core.security import utcnow
from app.db.session import engine
from app.models.service import MonitoredService, ServiceCheck, ServiceStatus

logger = logging.getLogger("devtrack.monitoring")

DEGRADED_LATENCY_MS = 2000


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def check_service(session: Session, service: MonitoredService) -> ServiceCheck:
    """Servise HTTP isteği atar, sonucu kaydeder ve servis özetini günceller."""
    started = time.perf_counter()
    status_code: int | None = None
    error: str | None = None

    try:
        async with httpx.AsyncClient(
            timeout=settings.monitoring_timeout_seconds, follow_redirects=True
        ) as client:
            response = await client.request(service.method, service.url)
        status_code = response.status_code
        ok = status_code == service.expected_status
        if not ok:
            error = f"Beklenen durum kodu {service.expected_status}, alınan {status_code}"
    except httpx.HTTPError as exc:
        ok = False
        error = f"{type(exc).__name__}: {exc}"[:500]
    except Exception as exc:  # beklenmeyen hatalar döngüyü durdurmasın
        ok = False
        error = f"{type(exc).__name__}: {exc}"[:500]

    latency_ms = int((time.perf_counter() - started) * 1000)
    if ok and latency_ms > DEGRADED_LATENCY_MS:
        status = ServiceStatus.DEGRADED
    elif ok:
        status = ServiceStatus.UP
    else:
        status = ServiceStatus.DOWN

    checked_at = utcnow()
    check = ServiceCheck(
        service_id=service.id or 0,
        status_code=status_code,
        latency_ms=latency_ms,
        ok=ok,
        error=error,
        checked_at=checked_at,
    )

    service.last_checked_at = checked_at
    service.last_status = status
    service.last_status_code = status_code
    service.last_latency_ms = latency_ms
    service.last_error = error

    session.add(check)
    session.add(service)
    session.commit()
    session.refresh(check)
    return check


def _is_due(service: MonitoredService, now: datetime) -> bool:
    last = _as_aware(service.last_checked_at)
    if last is None:
        return True
    return now - last >= timedelta(seconds=service.interval_seconds)


async def run_due_checks() -> int:
    """Zamanı gelen tüm aktif servisleri kontrol eder, kontrol sayısını döndürür."""
    now = datetime.now(UTC)
    with Session(engine) as session:
        services = session.exec(
            select(MonitoredService).where(MonitoredService.is_active == True)  # noqa: E712
        ).all()
        due_ids = [service.id for service in services if service.id and _is_due(service, now)]

    if not due_ids:
        return 0

    semaphore = asyncio.Semaphore(5)

    async def guarded(service_id: int) -> None:
        async with semaphore:
            # Her kontrol kendi oturumunda çalışır: eşzamanlı görevler aynı Session'ı paylaşmaz.
            with Session(engine) as task_session:
                service = task_session.get(MonitoredService, service_id)
                if service is None:
                    return
                try:
                    await check_service(task_session, service)
                except Exception:
                    logger.exception("Servis kontrolü başarısız: %s", service.url)
                    task_session.rollback()

    await asyncio.gather(*(guarded(service_id) for service_id in due_ids))
    return len(due_ids)


async def monitoring_loop(stop_event: asyncio.Event) -> None:
    logger.info("İzleme döngüsü başladı (tick=%ss)", settings.monitoring_tick_seconds)
    while not stop_event.is_set():
        try:
            await run_due_checks()
        except Exception:
            logger.exception("İzleme turu hata verdi")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.monitoring_tick_seconds)
        except TimeoutError:
            continue
    logger.info("İzleme döngüsü durdu")
