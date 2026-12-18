"""Sürüm–görev bağı: "son sürümden beri tamamlananlar" ve Markdown changelog.

Bir görev tek sürüme bağlanır (`Task.release_id`, "fix version"). Changelog yalnızca sürüme
bağlı ve `done` olan görevlerden üretilir; gruplama:

- **Düzeltmeler**: olay görevleri (`incident_service_id`) ve `hata` / `bug` etiketli görevler.
- **Yeni özellikler ve iyileştirmeler**: geri kalanlar.
"""

from datetime import UTC, datetime

from sqlmodel import Session, select

from app.core.security import utcnow
from app.models.planning import Release
from app.models.project import Project
from app.models.task import Label, Task, TaskLabelLink, TaskStatus

# Bu etiketleri taşıyan görevler "Düzeltmeler" altında listelenir (büyük/küçük harf duyarsız).
FIX_LABELS = {"hata", "bug"}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def previous_release(session: Session, release: Release) -> Release | None:
    """Aynı ortamda bu sürümden önce deploy edilmiş en son sürüm."""
    until = release.deployed_at or utcnow()
    return session.exec(
        select(Release)
        .where(
            Release.project_id == release.project_id,
            Release.environment == release.environment,
            Release.id != release.id,
            Release.deployed_at.is_not(None),  # type: ignore[union-attr]
            Release.deployed_at < until,  # type: ignore[operator]
        )
        .order_by(Release.deployed_at.desc(), Release.id.desc())  # type: ignore[union-attr]
    ).first()


def collectable_tasks(session: Session, release: Release) -> tuple[list[Task], datetime | None]:
    """Önceki sürümden bu sürüme kadar tamamlanmış, henüz sürümü olmayan görevler.

    Pencere: (önceki sürümün deploy anı, bu sürümün deploy anı ya da şimdi]. Önceki sürüm
    yoksa başlangıç sınırı yoktur. `(görevler, başlangıç)` döndürür.
    """
    previous = previous_release(session, release)
    since = previous.deployed_at if previous else None
    until = release.deployed_at or utcnow()
    statement = select(Task).where(
        Task.project_id == release.project_id,
        Task.status == TaskStatus.DONE,
        Task.release_id.is_(None),  # type: ignore[union-attr]
        Task.completed_at.is_not(None),  # type: ignore[union-attr]
        Task.completed_at <= until,  # type: ignore[operator]
    )
    if since is not None:
        statement = statement.where(Task.completed_at > since)  # type: ignore[operator]
    return list(session.exec(statement.order_by(Task.number))), since


def _fix_task_ids(session: Session, tasks: list[Task]) -> set[int]:
    task_ids = [task.id for task in tasks if task.id is not None]
    labelled = session.exec(
        select(TaskLabelLink.task_id, Label.name)
        .join(Label, Label.id == TaskLabelLink.label_id)
        .where(TaskLabelLink.task_id.in_(task_ids))  # type: ignore[attr-defined]
    ).all()
    fixes = {task_id for task_id, name in labelled if name.strip().casefold() in FIX_LABELS}
    fixes.update(task.id for task in tasks if task.incident_service_id and task.id is not None)
    return fixes


def build_changelog(session: Session, release: Release, project: Project) -> tuple[str, int]:
    """Sürümün Markdown changelog'u ve içerdiği (tamamlanmış) görev sayısı."""
    tasks = list(
        session.exec(
            select(Task)
            .where(Task.release_id == release.id, Task.status == TaskStatus.DONE)
            .order_by(Task.number)
        )
    )
    date = (
        _aware(release.deployed_at).astimezone(UTC).strftime("%d.%m.%Y")
        if release.deployed_at
        else "yayınlanmadı"
    )
    lines = [f"## {release.version} — {date}"]
    if not tasks:
        lines += ["", "*Bu sürüme bağlı tamamlanmış görev yok.*"]
        return "\n".join(lines), 0

    fixes = _fix_task_ids(session, tasks)
    groups = [
        ("Yeni özellikler ve iyileştirmeler", [task for task in tasks if task.id not in fixes]),
        ("Düzeltmeler", [task for task in tasks if task.id in fixes]),
    ]
    for heading, items in groups:
        if not items:
            continue
        lines += ["", f"### {heading}"]
        lines += [f"- {project.key}-{task.number} {task.title}" for task in items]
    return "\n".join(lines), len(tasks)
