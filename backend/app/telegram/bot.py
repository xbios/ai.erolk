"""Telegram komutları ve bildirim teslimi — senkron, ağdan bağımsız çekirdek.

Bot, HTTP API'nin yanında ikinci bir arayüzdür: görev oluşturma/taşıma gibi işlemler
route fonksiyonları doğrudan çağrılarak yapılır; böylece yetki kontrolü, aktivite kaydı
ve bildirim üretimi web arayüzüyle birebir aynı kalır.
"""

import html
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func
from sqlmodel import Session, select

from app.api.deps import get_task_for_user
from app.api.routes.notifications import mark_all_read
from app.api.routes.services import list_all_services
from app.api.routes.tasks import STATUS_LABELS, create_task, move_task
from app.core.security import utcnow
from app.models.notification import Notification, NotificationType
from app.models.planning import TaskDependency
from app.models.project import Project, ProjectMember, ProjectStatus
from app.models.service import ServiceStatus
from app.models.task import TASK_STATUS_ORDER, Task, TaskPriority, TaskStatus
from app.models.telegram import TelegramLink
from app.models.user import User
from app.schemas.task import TaskCreate, TaskMove
from app.services.notifications import latest_notification_id

logger = logging.getLogger("aierol.telegram")

# Telegram'ın komut menüsüne kaydedilir (komut adları yalnızca a-z, 0-9, _).
COMMANDS: list[tuple[str, str]] = [
    ("gorevler", "Bana atanmış açık görevler"),
    ("gorev", "Görev detayı: /gorev PROJE-12"),
    ("yeni", "Görev oluştur: /yeni PROJE başlık"),
    ("durum", "Durum değiştir: /durum PROJE-12 devam"),
    ("tamam", "Görevi tamamla: /tamam PROJE-12"),
    ("pano", "Proje panosu: /pano PROJE [durum]"),
    ("projeler", "Projelerim"),
    ("servisler", "Servis durumları"),
    ("bildirimler", "Okunmamış bildirimler"),
    ("okundu", "Tüm bildirimleri okundu yap"),
    ("bildirim_kapat", "Telegram bildirimlerini durdur"),
    ("bildirim_ac", "Telegram bildirimlerini aç"),
    ("cikis", "Telegram bağlantısını kaldır"),
    ("yardim", "Komut listesi"),
]

STATUS_ALIASES: dict[str, TaskStatus] = {
    "backlog": TaskStatus.BACKLOG,
    "yapilacak": TaskStatus.TODO,
    "todo": TaskStatus.TODO,
    "devam": TaskStatus.IN_PROGRESS,
    "in_progress": TaskStatus.IN_PROGRESS,
    "inceleme": TaskStatus.IN_REVIEW,
    "incelemede": TaskStatus.IN_REVIEW,
    "in_review": TaskStatus.IN_REVIEW,
    "tamam": TaskStatus.DONE,
    "done": TaskStatus.DONE,
}

PRIORITY_LABELS: dict[TaskPriority, str] = {
    TaskPriority.LOW: "Düşük",
    TaskPriority.MEDIUM: "Orta",
    TaskPriority.HIGH: "Yüksek",
    TaskPriority.URGENT: "Acil",
}
PRIORITY_RANK: dict[TaskPriority, int] = {
    TaskPriority.URGENT: 0,
    TaskPriority.HIGH: 1,
    TaskPriority.MEDIUM: 2,
    TaskPriority.LOW: 3,
}
PRIORITY_ICONS: dict[TaskPriority, str] = {TaskPriority.URGENT: "‼️ ", TaskPriority.HIGH: "❗ "}

SERVICE_ICONS: dict[ServiceStatus, str] = {
    ServiceStatus.UP: "🟢",
    ServiceStatus.DOWN: "🔴",
    ServiceStatus.DEGRADED: "🟠",
    ServiceStatus.UNKNOWN: "⚪",
}
NOTIFICATION_ICONS: dict[NotificationType, str] = {
    NotificationType.MENTION: "💬",
    NotificationType.ASSIGNED: "📌",
    NotificationType.COMMENT: "💬",
    NotificationType.SERVICE_DOWN: "🔴",
    NotificationType.SERVICE_RECOVERED: "🟢",
    NotificationType.DECISION: "🧭",
}

COLUMN_ICONS: dict[TaskStatus, str] = {
    TaskStatus.BACKLOG: "🗂",
    TaskStatus.TODO: "📋",
    TaskStatus.IN_PROGRESS: "🚧",
    TaskStatus.IN_REVIEW: "🔍",
    TaskStatus.DONE: "✅",
}
STATUS_SLUGS: dict[TaskStatus, str] = {
    TaskStatus.BACKLOG: "backlog",
    TaskStatus.TODO: "yapilacak",
    TaskStatus.IN_PROGRESS: "devam",
    TaskStatus.IN_REVIEW: "inceleme",
    TaskStatus.DONE: "tamam",
}

LIST_LIMIT = 25
BOARD_COLUMN_LIMIT = 8
BOARD_TITLE_MAX = 70
# Telegram mesaj sınırı 4096 karakter; HTML etiketleri ve ek satırlar için pay bırakılır.
MESSAGE_BUDGET = 3800
DELIVERY_BATCH = 20
DELIVERY_MAX_AGE = timedelta(hours=24)

NOT_LINKED_TEXT = (
    "Bu sohbet bir aierol hesabına bağlı değil.\n\n"
    "aierol → <b>Ayarlar → Telegram</b> bölümünden <i>Telegram'ı bağla</i> deyin; "
    "açılan bağlantıyla ya da verilen <code>/start KOD</code> komutuyla bağlanın."
)

_TR_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoocc")


@dataclass(frozen=True)
class OutgoingMessage:
    chat_id: int
    text: str


@dataclass(frozen=True)
class Delivery:
    link_id: int
    chat_id: int
    notification_id: int
    text: str


class CommandError(Exception):
    """Kullanıcıya gösterilecek, beklenen hata."""


# --------------------------------------------------------------------------- yardımcılar


def esc(value: object) -> str:
    return html.escape(str(value), quote=False)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _fold(value: str) -> str:
    return value.translate(_TR_FOLD).lower()


def task_code(project_key: str, task: Task) -> str:
    return f"{project_key}-{task.number}"


def _resolve_task_id(session: Session, user: User, raw: str) -> int:
    """`PROJE-12` (proje içi numara) ya da eski biçim `12` / `#12` (kayıt kimliği) kabul eder."""
    value = raw.strip().lstrip("#")
    key, dash, number = value.rpartition("-")
    if dash and key and number.isdigit():
        project = _project_by_key(session, user, key)
        task = session.exec(
            select(Task).where(Task.project_id == project.id, Task.number == int(number))
        ).first()
        if task is None or task.id is None:
            raise CommandError(f"<b>{esc(value.upper())}</b> görevi bulunamadı.")
        return task.id
    if not value.isdigit():
        raise CommandError(
            "Görev numarası PROJE-12 biçiminde olmalı, ör. <code>/gorev DEVT-12</code>"
        )
    return int(value)


def _format_day(value: date) -> str:
    return value.strftime("%d.%m.%Y")


def _visible_projects(session: Session, user: User) -> list[Project]:
    member_ids = session.exec(
        select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    ).all()
    statement = select(Project).where(
        (Project.owner_id == user.id) | Project.id.in_(member_ids or [-1])
    )
    return list(session.exec(statement.order_by(Project.key)).all())


def _project_by_key(session: Session, user: User, key: str) -> Project:
    wanted = key.strip().upper()
    for project in _visible_projects(session, user):
        if project.key.upper() == wanted:
            return project
    raise CommandError(f"<b>{esc(wanted)}</b> anahtarlı bir projeniz yok. Bkz. /projeler")


def _task_line(task: Task, project_key: str | None) -> str:
    code = task_code(project_key, task) if project_key else f"#{task.id}"
    parts = [f"{PRIORITY_ICONS.get(task.priority, '')}<b>{esc(code)}</b>", esc(task.title)]
    return " ".join(parts) + f" — <i>{STATUS_LABELS[task.status]}</i>" + _due_suffix(task)


def _due_suffix(task: Task) -> str:
    if not task.due_date:
        return ""
    overdue = task.due_date < utcnow().date() and task.status != TaskStatus.DONE
    return f" · {'⚠️ gecikti ' if overdue else '📅 '}{_format_day(task.due_date)}"


def _fit(lines: list[str], overflow_hint: str) -> str:
    """Satırları Telegram mesaj sınırına sığdırır; sığmayanların yerine ipucu yazar."""
    kept: list[str] = []
    size = len(overflow_hint) + 1
    for index, line in enumerate(lines):
        if size + len(line) + 1 > MESSAGE_BUDGET:
            kept.append(f"… {len(lines) - index} satır daha. {overflow_hint}")
            break
        kept.append(line)
        size += len(line) + 1
    return "\n".join(kept)


def format_notification(session: Session, notification: Notification) -> str:
    project = session.get(Project, notification.project_id)
    icon = NOTIFICATION_ICONS.get(notification.type, "🔔")
    prefix = f"[{esc(project.key)}] " if project else ""
    text = f"{icon} {prefix}{esc(notification.message)}"
    if notification.task_id:
        task = session.get(Task, notification.task_id)
        ref = task_code(project.key, task) if task and project else notification.task_id
        text += f"\n→ /gorev {esc(ref)}"
    return text


# --------------------------------------------------------------------------- bağlama


def _link_for_chat(session: Session, chat_id: int) -> TelegramLink | None:
    return session.exec(select(TelegramLink).where(TelegramLink.chat_id == chat_id)).first()


def _link_chat(
    session: Session, chat_id: int, username: str | None, code: str, now: datetime
) -> str:
    link = session.exec(select(TelegramLink).where(TelegramLink.link_code == code)).first()
    expires_at = _aware(link.code_expires_at) if link else None
    if link is None or expires_at is None or expires_at < now:
        return (
            "Bağlantı kodu geçersiz veya süresi dolmuş.\n"
            "aierol → Ayarlar → Telegram bölümünden yeni kod alın."
        )

    user = session.get(User, link.user_id)
    if user is None or not user.is_active:
        return "Bu kodun ait olduğu hesap bulunamadı veya pasif."

    # Bir sohbet tek hesaba bağlanır: bu sohbet başka bir hesaba bağlıysa o bağ çözülür.
    previous = _link_for_chat(session, chat_id)
    if previous is not None and previous.id != link.id:
        previous.chat_id = None
        previous.linked_at = None
        session.add(previous)
        session.flush()

    link.chat_id = chat_id
    link.telegram_username = username
    link.link_code = None
    link.code_expires_at = None
    link.linked_at = now
    link.notifications_enabled = True
    # Bağlanmadan önceki bildirimler yeniden gönderilmez.
    link.last_notification_id = latest_notification_id(session, link.user_id)
    session.add(link)
    session.commit()
    return (
        f"✅ Merhaba <b>{esc(user.full_name)}</b>, hesabın bağlandı.\n"
        "Atama, bahsetme, yorum ve servis uyarıları artık buraya gelecek.\n\n" + help_text()
    )


# --------------------------------------------------------------------------- komutlar


def help_text() -> str:
    lines = ["<b>Komutlar</b>"]
    lines += [f"/{name} — {esc(description)}" for name, description in COMMANDS]
    lines.append(
        "\nDurumlar: <code>backlog</code>, <code>yapilacak</code>, <code>devam</code>, "
        "<code>inceleme</code>, <code>tamam</code>"
    )
    return "\n".join(lines)


def _cmd_help(session: Session, user: User, link: TelegramLink, args: str) -> str:
    return help_text()


def _cmd_tasks(session: Session, user: User, link: TelegramLink, args: str) -> str:
    statement = select(Task).where(Task.assignee_id == user.id, Task.status != TaskStatus.DONE)
    title = "Sana atanmış açık görevler"
    if args.strip():
        project = _project_by_key(session, user, args.split()[0])
        statement = statement.where(Task.project_id == project.id)
        title += f" — {esc(project.key)}"

    tasks = sorted(
        session.exec(statement).all(),
        key=lambda task: (
            PRIORITY_RANK.get(task.priority, 9),
            task.due_date or date.max,
            task.id or 0,
        ),
    )
    if not tasks:
        return "🎉 Açık görevin yok."

    keys = {project.id: project.key for project in _visible_projects(session, user)}
    lines = [f"<b>{title}</b> ({len(tasks)})"]
    lines += [_task_line(task, keys.get(task.project_id)) for task in tasks[:LIST_LIMIT]]
    if len(tasks) > LIST_LIMIT:
        lines.append(f"… ve {len(tasks) - LIST_LIMIT} görev daha")
    return "\n".join(lines)


def _cmd_task(session: Session, user: User, link: TelegramLink, args: str) -> str:
    if not args.strip():
        raise CommandError("Kullanım: <code>/gorev PROJE-12</code>")
    task_id = _resolve_task_id(session, user, args.split()[0])
    task, project = get_task_for_user(session, task_id, user)
    code = esc(task_code(project.key, task))
    assignee = session.get(User, task.assignee_id) if task.assignee_id else None

    lines = [
        f"<b>{code} {esc(task.title)}</b>",
        f"Proje: {esc(project.key)} · {esc(project.name)}",
        f"Durum: {STATUS_LABELS[task.status]} · Öncelik: {PRIORITY_LABELS[task.priority]}",
        f"Atanan: {esc(assignee.full_name) if assignee else '—'}",
    ]
    if task.due_date:
        lines.append(f"Teslim: {_format_day(task.due_date)}")
    if task.description.strip():
        description = task.description.strip()
        if len(description) > 800:
            description = description[:800] + "…"
        lines.append(f"\n{esc(description)}")
    lines.append(f"\n/tamam {code} · /durum {code} devam")
    return "\n".join(lines)


def _cmd_new(session: Session, user: User, link: TelegramLink, args: str) -> str:
    parts = args.strip().split(maxsplit=1)
    if len(parts) < 2:
        raise CommandError(
            "Kullanım: <code>/yeni PROJE görev başlığı</code>\nÖrn. <code>/yeni DEVT Login hatası</code>"
        )
    project = _project_by_key(session, user, parts[0])
    try:
        payload = TaskCreate(title=parts[1], assignee_id=user.id)
    except ValidationError:
        raise CommandError("Görev başlığı 2-240 karakter olmalı.") from None
    task = create_task(project.id or 0, payload, current_user=user, session=session)
    code = esc(f"{project.key}-{task.number}")
    return f"✅ <b>{code}</b> {esc(task.title)} oluşturuldu ve sana atandı.\n/gorev {code}"


def _move(session: Session, user: User, task_id: int, target: TaskStatus) -> str:
    # Büyük `position` görevi hedef kolonun sonuna yerleştirir.
    task = move_task(
        task_id, TaskMove(status=target, position=10**9), current_user=user, session=session
    )
    project = session.get(Project, task.project_id)
    code = esc(f"{project.key}-{task.number}") if project else f"#{task.id}"
    return f"🔄 <b>{code}</b> {esc(task.title)} → <i>{STATUS_LABELS[target]}</i>"


def _cmd_status(session: Session, user: User, link: TelegramLink, args: str) -> str:
    parts = args.split()
    if len(parts) < 2:
        raise CommandError(
            "Kullanım: <code>/durum PROJE-12 devam</code>\n"
            "Durumlar: backlog, yapilacak, devam, inceleme, tamam"
        )
    target = STATUS_ALIASES.get(_fold(parts[1]))
    if target is None:
        raise CommandError(
            f"Bilinmeyen durum: <b>{esc(parts[1])}</b>\n"
            "Durumlar: backlog, yapilacak, devam, inceleme, tamam"
        )
    return _move(session, user, _resolve_task_id(session, user, parts[0]), target)


def _cmd_done(session: Session, user: User, link: TelegramLink, args: str) -> str:
    if not args.strip():
        raise CommandError("Kullanım: <code>/tamam PROJE-12</code>")
    return _move(session, user, _resolve_task_id(session, user, args.split()[0]), TaskStatus.DONE)


def _cmd_projects(session: Session, user: User, link: TelegramLink, args: str) -> str:
    projects = _visible_projects(session, user)
    if not projects:
        return "Henüz bir projen yok."
    lines = ["<b>Projelerin</b>"]
    for project in projects:
        open_count = session.exec(
            select(func.count())
            .select_from(Task)
            .where(Task.project_id == project.id, Task.status != TaskStatus.DONE)
        ).one()
        archived = " · <i>arşiv</i>" if project.status == ProjectStatus.ARCHIVED else ""
        lines.append(
            f"<b>{esc(project.key)}</b> — {esc(project.name)} · {open_count} açık görev{archived}"
        )
    lines.append(
        "\nProjeye göre görevler: <code>/gorevler ANAHTAR</code> · pano: <code>/pano ANAHTAR</code>"
    )
    return "\n".join(lines)


def _board_summary(session: Session, user: User) -> str:
    projects = _visible_projects(session, user)
    if not projects:
        return "Henüz bir projen yok."
    lines = ["<b>Panolar</b>"]
    for project in projects:
        counts = dict(
            session.exec(
                select(Task.status, func.count())
                .where(Task.project_id == project.id)
                .group_by(Task.status)
            ).all()
        )
        columns = " · ".join(
            f"{COLUMN_ICONS[status]} {counts.get(status, 0)}" for status in TASK_STATUS_ORDER
        )
        archived = " · <i>arşiv</i>" if project.status == ProjectStatus.ARCHIVED else ""
        lines.append(f"<b>{esc(project.key)}</b> — {esc(project.name)}{archived}\n{columns}")
    lines.append(
        "\n" + " ".join(f"{COLUMN_ICONS[s]} {STATUS_LABELS[s]}" for s in TASK_STATUS_ORDER)
    )
    lines.append("Pano: <code>/pano ANAHTAR</code> · tek kolon: <code>/pano ANAHTAR devam</code>")
    return "\n".join(lines)


def _board_line(task: Task, project_key: str, blocked: set[int], names: dict[int, str]) -> str:
    title = task.title if len(task.title) <= BOARD_TITLE_MAX else task.title[:BOARD_TITLE_MAX] + "…"
    lock = "🔒 " if task.id in blocked else ""
    code = esc(task_code(project_key, task))
    line = f"{lock}{PRIORITY_ICONS.get(task.priority, '')}<b>{code}</b> {esc(title)}"
    if task.assignee_id and task.assignee_id in names:
        line += f" · 👤 {esc(names[task.assignee_id])}"
    return line + _due_suffix(task)


def _cmd_board(session: Session, user: User, link: TelegramLink, args: str) -> str:
    parts = args.split()
    if not parts:
        return _board_summary(session, user)

    project = _project_by_key(session, user, parts[0])
    only: TaskStatus | None = None
    if len(parts) > 1:
        only = STATUS_ALIASES.get(_fold(parts[1]))
        if only is None:
            raise CommandError(
                f"Bilinmeyen durum: <b>{esc(parts[1])}</b>\n"
                "Durumlar: backlog, yapilacak, devam, inceleme, tamam"
            )

    tasks = session.exec(
        select(Task).where(Task.project_id == project.id).order_by(Task.position, Task.id)
    ).all()
    by_status: dict[TaskStatus, list[Task]] = {status: [] for status in TASK_STATUS_ORDER}
    for task in tasks:
        by_status[task.status].append(task)

    task_ids = [task.id for task in tasks if task.status != TaskStatus.DONE]
    blocked = set(
        session.exec(
            select(TaskDependency.task_id)
            .join(Task, Task.id == TaskDependency.blocked_by_task_id)
            .where(TaskDependency.task_id.in_(task_ids or [-1]), Task.status != TaskStatus.DONE)
        ).all()
    )
    assignee_ids = {task.assignee_id for task in tasks if task.assignee_id}
    names = {
        found.id: found.full_name.split()[0] if found.full_name.strip() else found.email
        for found in session.exec(select(User).where(User.id.in_(assignee_ids or [-1]))).all()
        if found.id is not None
    }

    header = f"<b>{esc(project.key)} · {esc(project.name)}</b>"
    if only is not None:
        column = by_status[only]
        lines = [header, f"{COLUMN_ICONS[only]} <b>{STATUS_LABELS[only]}</b> ({len(column)})"]
        if not column:
            lines.append("<i>Bu kolonda görev yok.</i>")
        lines += [_board_line(task, project.key, blocked, names) for task in column[:LIST_LIMIT]]
        if len(column) > LIST_LIMIT:
            lines.append(f"… ve {len(column) - LIST_LIMIT} görev daha")
        return _fit(lines, "Görev detayı: /gorev NUMARA")

    lines = [header]
    for status in TASK_STATUS_ORDER:
        column = by_status[status]
        title = f"\n{COLUMN_ICONS[status]} <b>{STATUS_LABELS[status]}</b> ({len(column)})"
        if status == TaskStatus.DONE:
            # Tamamlananlar panoyu doldurmasın; tek kolon görünümünde listelenir.
            lines.append(
                title + (f" → <code>/pano {esc(project.key)} tamam</code>" if column else "")
            )
            continue
        lines.append(title)
        lines += [
            _board_line(task, project.key, blocked, names) for task in column[:BOARD_COLUMN_LIMIT]
        ]
        if len(column) > BOARD_COLUMN_LIMIT:
            lines.append(
                f"… ve {len(column) - BOARD_COLUMN_LIMIT} görev daha → "
                f"<code>/pano {esc(project.key)} {STATUS_SLUGS[status]}</code>"
            )
    if not tasks:
        lines.append("\n<i>Panoda henüz görev yok.</i>")
    return _fit(lines, f"Tek kolon için: <code>/pano {esc(project.key)} devam</code>")


def _cmd_services(session: Session, user: User, link: TelegramLink, args: str) -> str:
    services = list_all_services(current_user=user, session=session)
    if not services:
        return "İzlenen servis yok."
    lines = ["<b>Servisler</b>"]
    for service in services[:LIST_LIMIT]:
        icon = SERVICE_ICONS.get(service.last_status, "⚪")
        details = []
        if not service.is_active:
            details.append("duraklatıldı")
        if service.last_latency_ms is not None:
            details.append(f"{service.last_latency_ms} ms")
        if service.uptime_24h is not None:
            details.append(f"24s %{service.uptime_24h:g}")
        suffix = f" · {' · '.join(details)}" if details else ""
        key = f"[{esc(service.project_key)}] " if service.project_key else ""
        lines.append(f"{icon} {key}{esc(service.name)}{suffix}")
    return "\n".join(lines)


def _cmd_notifications(session: Session, user: User, link: TelegramLink, args: str) -> str:
    unread = session.exec(
        select(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .order_by(Notification.created_at.desc())
        .limit(10)
    ).all()
    if not unread:
        return "📭 Okunmamış bildirim yok."
    lines = ["<b>Okunmamış bildirimler</b>"]
    lines += [format_notification(session, item) for item in unread]
    lines.append("\nHepsini okundu yapmak için /okundu")
    return "\n\n".join(lines)


def _cmd_mark_read(session: Session, user: User, link: TelegramLink, args: str) -> str:
    mark_all_read(current_user=user, session=session)
    return "✔️ Tüm bildirimler okundu olarak işaretlendi."


def _cmd_mute(session: Session, user: User, link: TelegramLink, args: str) -> str:
    link.notifications_enabled = False
    session.add(link)
    session.commit()
    return "🔕 Telegram bildirimleri durduruldu. Açmak için /bildirim_ac"


def _cmd_unmute(session: Session, user: User, link: TelegramLink, args: str) -> str:
    link.notifications_enabled = True
    # Sessizdeyken biriken bildirimler toplu gönderilmez; /bildirimler ile görülebilir.
    link.last_notification_id = latest_notification_id(session, user.id or 0)
    session.add(link)
    session.commit()
    return "🔔 Telegram bildirimleri açıldı."


def _cmd_unlink(session: Session, user: User, link: TelegramLink, args: str) -> str:
    session.delete(link)
    session.commit()
    return "Bağlantı kaldırıldı. Tekrar bağlanmak için aierol → Ayarlar → Telegram."


Handler = Callable[[Session, User, TelegramLink, str], str]

HANDLERS: dict[str, Handler] = {
    "start": _cmd_help,
    "yardim": _cmd_help,
    "help": _cmd_help,
    "gorevler": _cmd_tasks,
    "gorev": _cmd_task,
    "yeni": _cmd_new,
    "durum": _cmd_status,
    "tamam": _cmd_done,
    "pano": _cmd_board,
    "projeler": _cmd_projects,
    "servisler": _cmd_services,
    "bildirimler": _cmd_notifications,
    "okundu": _cmd_mark_read,
    "bildirim_kapat": _cmd_mute,
    "bildirim_ac": _cmd_unmute,
    "cikis": _cmd_unlink,
}


def handle_update(
    session: Session, update: dict, now: datetime | None = None
) -> list[OutgoingMessage]:
    """Tek bir Telegram güncellemesini işler, gönderilecek yanıtları döndürür."""
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = (message.get("text") or "").strip()
    if not isinstance(chat_id, int) or not text:
        return []

    def reply(body: str) -> list[OutgoingMessage]:
        return [OutgoingMessage(chat_id=chat_id, text=body)]

    if chat.get("type") != "private":
        # Grup sohbetlerinde hesap verisi paylaşılmaz.
        return reply("Bu bot yalnızca özel sohbette çalışır.") if text.startswith("/") else []

    if not text.startswith("/"):
        link = _link_for_chat(session, chat_id)
        return reply("Komut listesi için /yardim" if link else NOT_LINKED_TEXT)

    head, _, args = text.partition(" ")
    if "\n" in head:
        head, _, rest = head.partition("\n")
        args = f"{rest} {args}".strip()
    command = head[1:].split("@", 1)[0].lower()

    if command == "start" and args.strip():
        username = (message.get("from") or {}).get("username")
        return reply(_link_chat(session, chat_id, username, args.strip(), now or utcnow()))

    link = _link_for_chat(session, chat_id)
    user = session.get(User, link.user_id) if link else None
    if link is None or user is None or not user.is_active:
        return reply(NOT_LINKED_TEXT)

    handler = HANDLERS.get(command)
    if handler is None:
        return reply(f"Bilinmeyen komut: /{esc(command)}\n\n{help_text()}")

    try:
        return reply(handler(session, user, link, args))
    except CommandError as exc:
        session.rollback()
        return reply(f"⚠️ {exc}")
    except HTTPException as exc:
        session.rollback()
        return reply(f"⚠️ {esc(exc.detail)}")
    except Exception:
        logger.exception("Telegram command failed: /%s", command)
        session.rollback()
        return reply("⚠️ Komut işlenirken beklenmeyen bir hata oluştu.")


# --------------------------------------------------------------------------- teslim


def pending_deliveries(session: Session, now: datetime | None = None) -> list[Delivery]:
    """Bağlı ve bildirimi açık hesaplar için henüz gönderilmemiş bildirimler.

    24 saatten eski bildirimler (ör. bot uzun süre kapalı kaldıysa) gönderilmez;
    imleç bunların üzerinden ilerletilir.
    """
    now = now or utcnow()
    links = session.exec(
        select(TelegramLink).where(
            TelegramLink.chat_id.is_not(None),  # type: ignore[union-attr]
            TelegramLink.notifications_enabled.is_(True),  # type: ignore[attr-defined]
        )
    ).all()

    deliveries: list[Delivery] = []
    stale_skipped = False
    for link in links:
        notifications = session.exec(
            select(Notification)
            .where(
                Notification.user_id == link.user_id,
                Notification.id > link.last_notification_id,
            )
            .order_by(Notification.id)
            .limit(DELIVERY_BATCH)
        ).all()
        for notification in notifications:
            created_at = _aware(notification.created_at) or now
            if now - created_at > DELIVERY_MAX_AGE:
                link.last_notification_id = notification.id or link.last_notification_id
                session.add(link)
                stale_skipped = True
                continue
            deliveries.append(
                Delivery(
                    link_id=link.id or 0,
                    chat_id=link.chat_id or 0,
                    notification_id=notification.id or 0,
                    text=format_notification(session, notification),
                )
            )
    if stale_skipped:
        session.commit()
    return deliveries


def mark_delivered(session: Session, link_id: int, notification_id: int) -> None:
    link = session.get(TelegramLink, link_id)
    if link is not None and notification_id > link.last_notification_id:
        link.last_notification_id = notification_id
        session.add(link)
        session.commit()


def disable_notifications(session: Session, link_id: int) -> None:
    link = session.get(TelegramLink, link_id)
    if link is not None:
        link.notifications_enabled = False
        session.add(link)
        session.commit()
