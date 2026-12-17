"""Olay görevi için postmortem notu taslağı.

Taslak; özet, zaman çizelgesi, etki, kök neden ve aksiyon bölümlerinden oluşan bir Markdown
proje notudur. Zaman çizelgesi ve etki, servisin kontrol kayıtlarından (`servicecheck`)
hesaplanır; yorum metinlerine dayanmaz. Doldurulacak bölümler yer tutucu olarak kalır.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, select

from app.core.security import utcnow
from app.models.planning import Release
from app.models.project import Project
from app.models.service import MonitoredService, ServiceCheck
from app.models.task import Task, TaskStatus
from app.services.incidents import format_duration

# Çok uzun süren/dalgalanan olaylarda notu okunur tutmak için zaman çizelgesi sınırı.
MAX_TIMELINE_OUTAGES = 30


@dataclass
class Outage:
    started_at: datetime
    ended_at: datetime | None  # None: kesinti hâlâ sürüyor


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _format_time(value: datetime) -> str:
    return _aware(value).astimezone(UTC).strftime("%d.%m.%Y %H:%M")


def outage_periods(
    session: Session, service_id: int, opened_at: datetime, until: datetime
) -> list[Outage]:
    """Olay görevinin kapsadığı kesinti dönemleri (art arda başarısız kontrol dizileri).

    Başlangıç noktası, görev açılmadan önceki son başarılı kontroldür; böylece görevi açtıran
    kesintinin ilk başarısız kontrolü de dahil olur.
    """
    anchor = session.exec(
        select(ServiceCheck.checked_at)
        .where(
            ServiceCheck.service_id == service_id,
            ServiceCheck.ok == True,  # noqa: E712
            ServiceCheck.checked_at <= opened_at,
        )
        .order_by(ServiceCheck.checked_at.desc())  # type: ignore[attr-defined]
    ).first()

    statement = select(ServiceCheck.checked_at, ServiceCheck.ok).where(
        ServiceCheck.service_id == service_id, ServiceCheck.checked_at <= until
    )
    if anchor is not None:
        statement = statement.where(ServiceCheck.checked_at > anchor)

    outages: list[Outage] = []
    current: Outage | None = None
    for checked_at, ok in session.exec(statement.order_by(ServiceCheck.checked_at)):
        if not ok and current is None:
            current = Outage(started_at=_aware(checked_at), ended_at=None)
            outages.append(current)
        elif ok and current is not None:
            current.ended_at = _aware(checked_at)
            current = None
    return outages


def build_postmortem(session: Session, task: Task, project: Project) -> tuple[str, str]:
    """Olay görevi için (başlık, Markdown gövde) taslağı üretir."""
    code = f"{project.key}-{task.number}"
    service = (
        session.get(MonitoredService, task.incident_service_id)
        if task.incident_service_id
        else None
    )
    subject = service.name if service else task.title
    title = f"Postmortem: {code} {subject}"[:120]

    closed_at = task.completed_at if task.status == TaskStatus.DONE else None
    outages = (
        outage_periods(session, service.id or 0, task.created_at, closed_at or utcnow())
        if service
        else []
    )

    events: list[tuple[datetime, str]] = [(_aware(task.created_at), f"Olay görevi açıldı ({code})")]
    for outage in outages[:MAX_TIMELINE_OUTAGES]:
        events.append((outage.started_at, "Servis yanıt vermedi"))
        if outage.ended_at is not None:
            duration = format_duration(outage.ended_at - outage.started_at)
            events.append((outage.ended_at, f"Servis yeniden yanıt verdi (kesinti {duration})"))
    release = session.get(Release, task.suspected_release_id) if task.suspected_release_id else None
    if release is not None and release.deployed_at is not None:
        events.append(
            (_aware(release.deployed_at), f"{release.version} production'a deploy edildi")
        )
    if closed_at is not None:
        events.append((_aware(closed_at), "Olay görevi kapatıldı"))
    events.sort(key=lambda event: event[0])

    timeline = [f"- {_format_time(at)} — {text}" for at, text in events]
    if len(outages) > MAX_TIMELINE_OUTAGES:
        timeline.append(f"- … ve {len(outages) - MAX_TIMELINE_OUTAGES} kesinti daha")

    impact: list[str] = []
    if service is not None:
        impact.append(f"- Etkilenen servis: **{service.name}** (`{service.method} {service.url}`)")
        if outages:
            total = sum(
                ((outage.ended_at or utcnow()) - outage.started_at for outage in outages),
                start=timedelta(0),
            )
            ongoing = " (kesinti sürüyor)" if outages[-1].ended_at is None else ""
            impact.append(
                f"- Kesinti sayısı: {len(outages)} · toplam süre: {format_duration(total)}{ongoing}"
            )
        else:
            impact.append("- Kontrol kayıtlarında kesinti bulunamadı.")
    elif task.incident_service_id is None:
        impact.append("- Bağlı servis yok (servis silinmiş olabilir).")
    impact.append("- *Kullanıcılara etkisi: kimler, ne kadar etkilendi?*")

    sections = [
        f"> Olay görevi: **{code}** — {task.title}",
        "",
        "## Özet",
        "*Ne oldu? İki üç cümleyle.*",
        "",
        "## Zaman çizelgesi (UTC)",
        *timeline,
        "",
        "## Etki",
        *impact,
        "",
        "## Kök neden",
        *(
            [
                f"- Şüpheli sürüm: **{release.version}** (kesintiden kısa süre önce production'a "
                "deploy edildi; geri alma adayı olarak işaretlendi)",
            ]
            if release is not None
            else []
        ),
        "*Neden oldu? Tetikleyen değişiklik, sürüm veya dış etken.*",
        "",
        "## Aksiyonlar",
        "- [ ] *Tekrarını önleyecek iş (göreve dönüştürün)*",
        "- [ ] *Algılamayı/uyarıyı iyileştirecek iş*",
    ]
    return title, "\n".join(sections)
