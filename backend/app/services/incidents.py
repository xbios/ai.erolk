"""Olay görevleri: servis düşünce otomatik açılan görev ve kesinti kaydı.

Akış (izleme `check_service` içinden çağrılır, commit çağırana aittir):

- Servis alarm eşiğini geçince `handle_service_down`: açık olay görevi varsa ona
  "yine düştü" yorumu eklenir; yoksa proje ayarı açıksa `urgent` yeni bir görev açılır.
- Servis düzelince `handle_service_recovered`: açık olay görevine kesinti süresi yorum
  olarak yazılır. Görevi kapatmak (kök neden, postmortem) ekibe kalır.

Şüpheli sürüm: kesinti başlangıcından önceki `DEPLOY_SUSPECT_WINDOW` içinde aynı projede
deploy edilmiş en son production sürümü `suspect_release` ile bulunur; bildirime ve olay
görevine yazılır, sürüm "geri alma adayı" olarak işaretlenir. Servislerin ortam bilgisi
olmadığından yalnızca production sürümleri eşleşir.

Servis başına aynı anda tek açık olay vardır: "açık" = `done` olmayan, servise bağlı görev.
Uygulama tek instance varsayımıyla çalışır (izleme döngüsü süreç içinde), bu yüzden
tekillik veritabanı kısıtıyla değil bu sorguyla sağlanır.
"""

from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from app.core.security import utcnow
from app.models.comment import Comment
from app.models.planning import Release, ReleaseEnvironment, ReleaseStatus
from app.models.project import Project
from app.models.service import MonitoredService
from app.models.task import Task, TaskPriority, TaskStatus
from app.models.user import User
from app.services.activity import log_activity
from app.services.tasks import next_task_number, next_task_position

DEPLOY_SUSPECT_WINDOW = timedelta(minutes=30)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def suspect_release(session: Session, project_id: int, down_at: datetime) -> Release | None:
    """Kesintiden önceki pencere içinde deploy edilmiş en son production sürümü."""
    return session.exec(
        select(Release)
        .where(
            Release.project_id == project_id,
            Release.environment == ReleaseEnvironment.PRODUCTION,
            Release.status == ReleaseStatus.DEPLOYED,
            Release.deployed_at <= down_at,  # type: ignore[operator]
            Release.deployed_at >= down_at - DEPLOY_SUSPECT_WINDOW,  # type: ignore[operator]
        )
        .order_by(Release.deployed_at.desc(), Release.id.desc())  # type: ignore[union-attr]
    ).first()


def release_hint(release: Release, down_at: datetime) -> str:
    """`v1.4.2 deploy'undan 12 dk sonra` biçiminde açıklama."""
    gap = _aware(down_at) - _aware(release.deployed_at or down_at)
    return f"{release.version} deploy'undan {format_duration(gap)} sonra"


def mark_rollback_candidate(
    session: Session, release: Release, service: MonitoredService, project: Project, actor: User
) -> None:
    """Sürümü geri alma adayı olarak işaretler (zaten işaretliyse yalnızca sessiz geçer)."""
    if release.rollback_candidate:
        return
    release.rollback_candidate = True
    session.add(release)
    log_activity(
        session,
        project_id=project.id or 0,
        actor=actor,
        action="release.rollback_candidate",
        message=(
            f'İzleme "{release.version}" sürümünü geri alma adayı olarak işaretledi: '
            f'"{service.name}" deploy\'dan kısa süre sonra düştü'
        ),
        entity_type="release",
        entity_id=release.id,
    )


def open_incident(session: Session, service_id: int) -> Task | None:
    """Servisin açık (tamamlanmamış) olay görevi."""
    return session.exec(
        select(Task)
        .where(Task.incident_service_id == service_id, Task.status != TaskStatus.DONE)
        .order_by(Task.id.desc())  # type: ignore[union-attr]
    ).first()


def format_duration(delta: timedelta) -> str:
    """`1 sa 5 dk`, `3 dk`, `42 sn` biçiminde süre."""
    seconds = max(int(delta.total_seconds()), 0)
    if seconds < 60:
        return f"{seconds} sn"
    minutes = seconds // 60
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [
        f"{value} {unit}"
        for value, unit in ((days, "gün"), (hours, "sa"), (minutes, "dk"))
        if value
    ]
    return " ".join(parts)


def _format_time(value: datetime) -> str:
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(UTC).strftime("%d.%m.%Y %H:%M UTC")


def _add_comment(session: Session, task: Task, author: User, body: str) -> None:
    session.add(Comment(task_id=task.id or 0, author_id=author.id or 0, body=body))
    task.updated_at = utcnow()
    session.add(task)


def handle_service_down(
    session: Session,
    service: MonitoredService,
    project: Project,
    actor: User,
    release: Release | None = None,
) -> Task | None:
    """Alarm eşiği aşıldı: açık olaya yorum ekler ya da yeni olay görevi açar.

    `release` şüpheli sürümdür (bkz. `suspect_release`). Açılan veya güncellenen görevi
    döndürür; proje ayarı kapalıysa ve açık olay yoksa `None`.
    """
    first_failure = service.down_since or utcnow()
    suspect = f"Şüpheli sürüm: {release_hint(release, first_failure)}." if release else None
    existing = open_incident(session, service.id or 0)
    if existing is not None:
        body = (
            f"İzleme: servis yine yanıt vermiyor (ilk hata {_format_time(first_failure)}). "
            f"Son hata: {service.last_error or '—'}"
        )
        _add_comment(session, existing, actor, f"{body} {suspect}" if suspect else body)
        if release is not None and existing.suspected_release_id is None:
            existing.suspected_release_id = release.id
        return existing

    if not project.incident_tasks_enabled:
        return None

    description = "\n".join(
        [
            "İzleme bu görevi servis yanıt vermeyince otomatik açtı.",
            "",
            f"Servis: {service.name}",
            f"Adres: {service.method} {service.url}",
            f"Beklenen durum kodu: {service.expected_status}",
            f"Son hata: {service.last_error or '—'}",
            f"İlk başarısız kontrol: {_format_time(first_failure)}",
            *([suspect] if suspect else []),
            "",
            "Servis düzelince kesinti süresi bu göreve yorum olarak eklenir. "
            "Kök nedeni yazıp görevi kapatmak ekibe kalır.",
        ]
    )
    task = Task(
        project_id=project.id or 0,
        number=next_task_number(session, project),
        title=f'Olay: "{service.name}" yanıt vermiyor'[:240],
        description=description,
        status=TaskStatus.TODO,
        priority=TaskPriority.URGENT,
        created_by_id=actor.id or 0,
        position=next_task_position(session, project.id or 0, TaskStatus.TODO),
        incident_service_id=service.id,
        suspected_release_id=release.id if release else None,
    )
    session.add(task)
    session.flush()  # bildirim ve aktivite görev kimliğini kullanır

    log_activity(
        session,
        project_id=project.id or 0,
        actor=actor,
        action="incident.opened",
        message=f'İzleme "{service.name}" için {project.key}-{task.number} olay görevini açtı',
        entity_type="task",
        entity_id=task.id,
    )
    return task


def handle_service_recovered(
    session: Session, service: MonitoredService, actor: User, recovered_at: datetime
) -> Task | None:
    """Servis düzeldi: açık olay görevine kesinti süresini yazar; görevi döndürür."""
    incident = open_incident(session, service.id or 0)
    if incident is None:
        return None

    if service.down_since is not None:
        down_since = service.down_since
        if down_since.tzinfo is None:
            down_since = down_since.replace(tzinfo=UTC)
        recovered = recovered_at if recovered_at.tzinfo else recovered_at.replace(tzinfo=UTC)
        outage = (
            f"Kesinti süresi: {format_duration(recovered - down_since)} "
            f"({_format_time(down_since)} – {_format_time(recovered)})."
        )
    else:
        outage = "Kesintinin başlangıcı bilinmiyor."

    _add_comment(session, incident, actor, f"İzleme: servis yeniden yanıt veriyor. {outage}")
    return incident
