"""İzlenen servisler: kayıt, güncelleme ve sağlık kontrolü."""

import ipaddress
from datetime import timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import Integer, case, cast, func, update
from sqlmodel import select

from app.api.deps import CurrentUser, DbSession, get_project_for_user
from app.core.security import utcnow
from app.models.project import Project, ProjectMember, Role
from app.models.service import MonitoredService, ServiceCheck
from app.models.task import Task
from app.schemas.pagination import Page
from app.schemas.service import (
    ServiceCheckRead,
    ServiceCheckResult,
    ServiceCreate,
    ServiceHistoryPoint,
    ServiceRead,
    ServiceUpdate,
)
from app.services.activity import log_activity
from app.services.monitoring import check_service
from app.services.pagination import paginate
from app.services.serializers import service_to_read, service_uptime

router = APIRouter(tags=["services"])


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Adres http:// veya https:// ile başlamalı")
    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(status_code=400, detail="Adres kullanıcı bilgisi içeremez")
    hostname = parsed.hostname.rstrip(".").casefold()
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise HTTPException(status_code=400, detail="Yerel adresler izlemeye alınamaz")
    if address is not None and not address.is_global:
        raise HTTPException(status_code=400, detail="Genel ağa açık bir adres girin")
    return cleaned


def _get_service(session, service_id: int, current_user, min_role: Role = Role.VIEWER):
    service = session.get(MonitoredService, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Servis bulunamadı")
    project = get_project_for_user(session, service.project_id, current_user, min_role)
    return service, project


@router.get("/services", response_model=list[ServiceRead])
def list_all_services(current_user: CurrentUser, session: DbSession) -> list[ServiceRead]:
    """Kullanıcının erişebildiği tüm servisler (genel izleme ekranı)."""
    owned = session.exec(select(Project.id).where(Project.owner_id == current_user.id)).all()
    joined = session.exec(
        select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
    ).all()
    project_ids = {project_id for project_id in [*owned, *joined] if project_id is not None}
    if not project_ids:
        return []

    services = session.exec(
        select(MonitoredService)
        .where(MonitoredService.project_id.in_(project_ids))
        .order_by(MonitoredService.name)
    ).all()
    keys = {
        project.id: project.key
        for project in session.exec(select(Project).where(Project.id.in_(project_ids))).all()
    }
    return [service_to_read(session, service, keys.get(service.project_id)) for service in services]


@router.get("/projects/{project_id}/services", response_model=list[ServiceRead])
def list_services(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[ServiceRead]:
    project = get_project_for_user(session, project_id, current_user)
    services = session.exec(
        select(MonitoredService)
        .where(MonitoredService.project_id == project_id)
        .order_by(MonitoredService.name)
    ).all()
    return [service_to_read(session, service, project.key) for service in services]


@router.post(
    "/projects/{project_id}/services",
    response_model=ServiceRead,
    status_code=status.HTTP_201_CREATED,
)
def create_service(
    project_id: int, payload: ServiceCreate, current_user: CurrentUser, session: DbSession
) -> ServiceRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    service = MonitoredService(
        project_id=project_id,
        name=payload.name.strip(),
        url=_validate_url(payload.url),
        method=payload.method.upper(),
        expected_status=payload.expected_status,
        interval_seconds=payload.interval_seconds,
        is_active=payload.is_active,
    )
    session.add(service)
    session.commit()
    session.refresh(service)

    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="service.created",
        message=f'{current_user.full_name} "{service.name}" servisini izlemeye aldı',
        entity_type="service",
        entity_id=service.id,
    )
    session.commit()
    return service_to_read(session, service, project.key)


@router.patch("/services/{service_id}", response_model=ServiceRead)
def update_service(
    service_id: int, payload: ServiceUpdate, current_user: CurrentUser, session: DbSession
) -> ServiceRead:
    service, project = _get_service(session, service_id, current_user, Role.MEMBER)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "url" in data:
        data["url"] = _validate_url(data["url"])
    if "method" in data:
        data["method"] = data["method"].upper()
    for field, value in data.items():
        setattr(service, field, value)
    session.add(service)
    session.commit()
    session.refresh(service)
    return service_to_read(session, service, project.key)


@router.delete("/services/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(service_id: int, current_user: CurrentUser, session: DbSession) -> None:
    service, _ = _get_service(session, service_id, current_user, Role.MEMBER)
    checks = session.exec(select(ServiceCheck).where(ServiceCheck.service_id == service_id)).all()
    for check in checks:
        session.delete(check)
    # Olay görevleri kalır (geçmiş kaydı); yalnızca servise bağları kalkar.
    session.execute(
        update(Task).where(Task.incident_service_id == service_id).values(incident_service_id=None)  # type: ignore[arg-type]
    )
    session.delete(service)
    session.commit()


@router.post("/services/{service_id}/check", response_model=ServiceCheckResult)
async def run_check(
    service_id: int, current_user: CurrentUser, session: DbSession
) -> ServiceCheckResult:
    service, project = _get_service(session, service_id, current_user, Role.MEMBER)
    check = await check_service(session, service)
    return ServiceCheckResult(
        service=service_to_read(session, service, project.key),
        check=ServiceCheckRead(
            id=check.id or 0,
            status_code=check.status_code,
            latency_ms=check.latency_ms,
            ok=check.ok,
            error=check.error,
            checked_at=check.checked_at,
        ),
    )


@router.get("/services/{service_id}/checks", response_model=Page[ServiceCheckRead])
def list_checks(
    service_id: int,
    current_user: CurrentUser,
    session: DbSession,
    cursor: str | None = Query(default=None, description="Önceki sayfanın `next_cursor` değeri"),
    limit: int = Query(default=30, ge=1, le=200),
) -> Page[ServiceCheckRead]:
    _get_service(session, service_id, current_user)
    checks, next_cursor = paginate(
        session,
        select(ServiceCheck).where(ServiceCheck.service_id == service_id),
        [ServiceCheck.checked_at, ServiceCheck.id],
        cursor=cursor,
        limit=limit,
        descending=True,
    )
    items = [
        ServiceCheckRead(
            id=check.id or 0,
            status_code=check.status_code,
            latency_ms=check.latency_ms,
            ok=check.ok,
            error=check.error,
            checked_at=check.checked_at,
        )
        for check in checks
    ]
    return Page(items=items, next_cursor=next_cursor)


@router.get("/services/{service_id}/history", response_model=list[ServiceHistoryPoint])
def service_history(
    service_id: int,
    current_user: CurrentUser,
    session: DbSession,
    hours: int = Query(default=24, ge=1, le=720),
) -> list[ServiceHistoryPoint]:
    _get_service(session, service_id, current_user)
    bucket_seconds = 300 if hours <= 24 else 3600
    checked_at = ServiceCheck.checked_at

    if session.get_bind().dialect.name == "sqlite":
        epoch = cast(func.strftime("%s", checked_at), Integer)
        bucket = func.datetime(
            cast(epoch / bucket_seconds, Integer) * bucket_seconds,
            "unixepoch",
        )
    else:
        epoch = func.extract("epoch", checked_at)
        bucket = func.to_timestamp(func.floor(epoch / bucket_seconds) * bucket_seconds)

    rows = session.exec(
        select(
            bucket.label("bucket_start"),
            func.count(ServiceCheck.id).label("check_count"),
            func.sum(case((ServiceCheck.ok.is_(True), 1), else_=0)).label("success_count"),
            func.avg(ServiceCheck.latency_ms).label("average_latency_ms"),
        )
        .where(
            ServiceCheck.service_id == service_id,
            checked_at >= utcnow() - timedelta(hours=hours),
        )
        .group_by(bucket)
        .order_by(bucket)
    ).all()

    return [
        ServiceHistoryPoint(
            bucket_start=row.bucket_start,
            check_count=row.check_count,
            uptime_percent=round(row.success_count / row.check_count * 100, 1),
            average_latency_ms=(
                round(row.average_latency_ms, 1) if row.average_latency_ms is not None else None
            ),
        )
        for row in rows
    ]


@router.get("/services/{service_id}/uptime", response_model=float | None)
def get_uptime(service_id: int, current_user: CurrentUser, session: DbSession) -> float | None:
    _get_service(session, service_id, current_user)
    return service_uptime(session, service_id)
