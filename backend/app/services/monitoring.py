"""Servis sağlık kontrolleri ve arka plan zamanlayıcısı.

Not: Faz 1'de kontrol döngüsü uygulama süreci içinde çalışır (tek instance varsayımı).
Ölçekli kurulumda bu iş bir kuyruk worker'ına taşınacaktır (bkz. PLAN.md, Faz 3).
"""

import asyncio
import ipaddress
import logging
import socket
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urljoin, urlsplit

import httpx
from sqlmodel import Session, select

from app.core.config import settings
from app.core.security import utcnow
from app.db.session import engine
from app.models.notification import Notification, NotificationType
from app.models.project import Project
from app.models.service import MonitoredService, ServiceCheck, ServiceStatus
from app.models.user import User
from app.services.incidents import (
    handle_service_down,
    handle_service_recovered,
    mark_rollback_candidate,
    release_hint,
    suspect_release,
)
from app.services.notifications import project_members

logger = logging.getLogger("aierol.monitoring")

DEGRADED_LATENCY_MS = 2000
ALERT_FAILURE_THRESHOLD = 2
MAX_REDIRECTS = 5


async def _resolve_public_ip(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only HTTP(S) monitor targets are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Monitor URLs cannot include credentials")

    hostname = parsed.hostname
    try:
        literal_address = ipaddress.ip_address(hostname)
    except ValueError:
        addresses = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
        resolved = {
            ipaddress.ip_address(item[4][0].split("%", maxsplit=1)[0]) for item in addresses
        }
    else:
        resolved = {literal_address}

    if not resolved or any(not address.is_global for address in resolved):
        raise ValueError("Monitor target must resolve only to public IP addresses")
    return str(sorted(resolved, key=lambda address: (address.version, int(address)))[0])


async def _request_monitor_target(method: str, url: str) -> int:
    current_url = url
    current_method = method

    for redirect_count in range(MAX_REDIRECTS + 1):
        public_ip = await _resolve_public_ip(current_url)
        parsed_url = httpx.URL(current_url)
        pinned_url = parsed_url.copy_with(host=public_ip)
        headers = {"Host": parsed_url.netloc.decode("ascii")}
        extensions = {}
        try:
            ipaddress.ip_address(parsed_url.host)
        except ValueError:
            extensions["sni_hostname"] = parsed_url.raw_host

        async with (
            httpx.AsyncClient(
                timeout=settings.monitoring_timeout_seconds,
                follow_redirects=False,
                trust_env=False,
            ) as client,
            client.stream(
                current_method,
                pinned_url,
                headers=headers,
                extensions=extensions,
            ) as response,
        ):
            status_code = response.status_code
            location = response.headers.get("location")

        if status_code not in {301, 302, 303, 307, 308} or not location:
            return status_code
        if redirect_count == MAX_REDIRECTS:
            raise ValueError("Monitor target exceeded the redirect limit")

        current_url = urljoin(current_url, location)
        if status_code == 303 or (status_code in {301, 302} and current_method != "HEAD"):
            current_method = "GET"

    raise ValueError("Monitor target exceeded the redirect limit")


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
        status_code = await _request_monitor_target(service.method, service.url)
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

    if ok:
        if service.alert_active:
            _raise_alert(session, service, recovered_at=checked_at)
            service.alert_active = False
        service.consecutive_failures = 0
        service.down_since = None
    else:
        if service.down_since is None:
            service.down_since = checked_at
        service.consecutive_failures += 1
        if service.consecutive_failures >= ALERT_FAILURE_THRESHOLD and not service.alert_active:
            _raise_alert(session, service)
            service.alert_active = True

    session.add(check)
    session.add(service)
    session.commit()
    session.refresh(check)
    return check


def _raise_alert(
    session: Session, service: MonitoredService, recovered_at: datetime | None = None
) -> None:
    """Düşme (`recovered_at` yok) veya düzelme bildirimini üretir, olay görevini günceller.

    Bildirimler proje sahibi adına üretilir ve olay görevine bağlanır; commit çağırana aittir.
    """
    project = session.get(Project, service.project_id)
    if project is None:
        logger.error(
            "Cannot alert for service %s: project %s not found", service.id, service.project_id
        )
        return

    actor = session.get(User, project.owner_id)
    if actor is None:
        logger.error(
            "Cannot alert for service %s: project owner %s not found", service.id, project.owner_id
        )
        return

    if recovered_at is None:
        down_at = service.down_since or utcnow()
        release = suspect_release(session, project.id or 0, down_at)
        if release is not None:
            mark_rollback_candidate(session, release, service, project, actor)
        incident = handle_service_down(session, service, project, actor, release)
        notification_type = NotificationType.SERVICE_DOWN
        message = (
            f'"{service.name}" servisi art arda {service.consecutive_failures} kontrolde '
            "başarısız oldu."
        )
        if release is not None:
            message += f" Şüpheli sürüm: {release_hint(release, down_at)}."
    else:
        incident = handle_service_recovered(session, service, actor, recovered_at)
        notification_type = NotificationType.SERVICE_RECOVERED
        message = f'"{service.name}" servisi yeniden yanıt veriyor.'

    for member in project_members(session, project):
        session.add(
            Notification(
                user_id=member.id or 0,
                actor_id=actor.id or 0,
                project_id=project.id or 0,
                task_id=incident.id if incident else None,
                type=notification_type,
                message=message,
            )
        )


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
                    logger.exception("Health check failed: %s", service.url)
                    task_session.rollback()

    await asyncio.gather(*(guarded(service_id) for service_id in due_ids))
    return len(due_ids)


async def monitoring_loop(stop_event: asyncio.Event) -> None:
    logger.info("Monitoring loop started (tick=%ss)", settings.monitoring_tick_seconds)
    while not stop_event.is_set():
        try:
            await run_due_checks()
        except Exception:
            logger.exception("Monitoring tick failed")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.monitoring_tick_seconds)
        except TimeoutError:
            continue
    logger.info("Monitoring loop stopped")
