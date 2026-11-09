"""İzlenen servisler: kayıt, güncelleme ve sağlık kontrolü."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import select

from app.api.deps import CurrentUser, DbSession, get_project_for_user
from app.models.project import Project, ProjectMember, Role
from app.models.service import MonitoredService, ServiceCheck
from app.schemas.service import (
    ServiceCheckRead,
    ServiceCheckResult,
    ServiceCreate,
    ServiceRead,
    ServiceUpdate,
)
from app.services.activity import log_activity
from app.services.monitoring import check_service
from app.services.serializers import service_to_read, service_uptime

router = APIRouter(tags=["services"])


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Adres http:// veya https:// ile başlamalı")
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


@router.get("/services/{service_id}/checks", response_model=list[ServiceCheckRead])
def list_checks(
    service_id: int,
    current_user: CurrentUser,
    session: DbSession,
    limit: int = Query(default=30, ge=1, le=200),
) -> list[ServiceCheckRead]:
    _get_service(session, service_id, current_user)
    checks = session.exec(
        select(ServiceCheck)
        .where(ServiceCheck.service_id == service_id)
        .order_by(ServiceCheck.checked_at.desc())
        .limit(limit)
    ).all()
    return [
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


@router.get("/services/{service_id}/uptime", response_model=float | None)
def get_uptime(service_id: int, current_user: CurrentUser, session: DbSession) -> float | None:
    _get_service(session, service_id, current_user)
    return service_uptime(session, service_id)
