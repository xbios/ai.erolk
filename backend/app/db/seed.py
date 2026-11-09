"""Demo veri: proje, ekip, görevler, etiketler ve izlenen servisler.

Yalnızca veritabanı boşsa çalışır. Kapatmak için: SEED_DEMO_DATA=false
"""

import logging
from datetime import timedelta

from sqlmodel import Session, select

from app.core.security import hash_password, utcnow
from app.db.session import engine
from app.models.activity import Activity
from app.models.comment import Comment
from app.models.project import Project, ProjectMember, Role
from app.models.service import MonitoredService
from app.models.task import Label, Task, TaskPriority, TaskStatus
from app.models.user import User

logger = logging.getLogger("devtrack.seed")

DEMO_EMAIL = "demo@devtrack.dev"
DEMO_PASSWORD = "demo1234"


def seed_demo_data() -> None:
    with Session(engine) as session:
        if session.exec(select(User)).first() is not None:
            return

        now = utcnow()
        owner = User(
            email=DEMO_EMAIL,
            full_name="Erol Kaya",
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        backend_dev = User(
            email="ayse@devtrack.dev",
            full_name="Ayşe Demir",
            hashed_password=hash_password("demo1234"),
        )
        designer = User(
            email="mert@devtrack.dev",
            full_name="Mert Yılmaz",
            hashed_password=hash_password("demo1234"),
        )
        session.add_all([owner, backend_dev, designer])
        session.commit()
        for user in (owner, backend_dev, designer):
            session.refresh(user)

        platform = Project(
            key="DEVT",
            name="DevTrack Platform",
            description="Proje takip ve izleme platformunun çekirdek geliştirmesi.",
            owner_id=owner.id or 0,
            created_at=now - timedelta(days=45),
            updated_at=now - timedelta(minutes=12),
        )
        mobile = Project(
            key="MOB",
            name="Mobil İstemci",
            description="iOS/Android istemcisi ve tasarım sistemi çalışmaları.",
            owner_id=owner.id or 0,
            created_at=now - timedelta(days=30),
            updated_at=now - timedelta(hours=3),
        )
        session.add_all([platform, mobile])
        session.commit()
        session.refresh(platform)
        session.refresh(mobile)

        session.add_all(
            [
                ProjectMember(
                    project_id=platform.id or 0, user_id=backend_dev.id or 0, role=Role.ADMIN
                ),
                ProjectMember(
                    project_id=platform.id or 0, user_id=designer.id or 0, role=Role.MEMBER
                ),
                ProjectMember(project_id=mobile.id or 0, user_id=designer.id or 0, role=Role.ADMIN),
            ]
        )

        labels = {
            "bug": Label(project_id=platform.id or 0, name="hata", color="#ef4444"),
            "feature": Label(project_id=platform.id or 0, name="özellik", color="#6366f1"),
            "improvement": Label(project_id=platform.id or 0, name="iyileştirme", color="#0ea5e9"),
            "design": Label(project_id=platform.id or 0, name="tasarım", color="#a855f7"),
        }
        session.add_all(labels.values())
        session.commit()
        for label in labels.values():
            session.refresh(label)

        task_specs = [
            # (başlık, durum, öncelik, atanan, gün önce, teslim, etiket anahtarları)
            (
                "Kullanıcı girişi ve JWT akışı",
                TaskStatus.DONE,
                TaskPriority.HIGH,
                owner,
                40,
                None,
                ["feature"],
            ),
            (
                "Proje panosu sürükle-bırak",
                TaskStatus.DONE,
                TaskPriority.HIGH,
                backend_dev,
                25,
                None,
                ["feature"],
            ),
            (
                "Görev detay paneli",
                TaskStatus.IN_REVIEW,
                TaskPriority.MEDIUM,
                backend_dev,
                12,
                2,
                ["feature"],
            ),
            (
                "Servis izleme zamanlayıcısı",
                TaskStatus.IN_PROGRESS,
                TaskPriority.URGENT,
                owner,
                9,
                1,
                ["feature"],
            ),
            (
                "Panel metrik kartları",
                TaskStatus.IN_PROGRESS,
                TaskPriority.MEDIUM,
                designer,
                7,
                3,
                ["design"],
            ),
            (
                "Kanban kartlarında etiket renkleri",
                TaskStatus.TODO,
                TaskPriority.LOW,
                designer,
                6,
                6,
                ["design", "improvement"],
            ),
            (
                "Görev aramasında Türkçe karakter desteği",
                TaskStatus.TODO,
                TaskPriority.HIGH,
                backend_dev,
                5,
                4,
                ["bug"],
            ),
            (
                "Aktivite akışı sayfalama",
                TaskStatus.BACKLOG,
                TaskPriority.MEDIUM,
                None,
                4,
                None,
                ["improvement"],
            ),
            (
                "Mobil için çevrimdışı önbellek",
                TaskStatus.BACKLOG,
                TaskPriority.LOW,
                None,
                3,
                None,
                [],
            ),
            (
                "Uptime grafiğinde 24 saatlik pencere",
                TaskStatus.TODO,
                TaskPriority.HIGH,
                owner,
                2,
                -1,
                ["bug"],
            ),
        ]

        created_tasks: list[Task] = []
        for index, (title, status, priority, assignee, days_ago, due_in, keys) in enumerate(
            task_specs
        ):
            task = Task(
                project_id=platform.id or 0,
                title=title,
                description=f"{title} için kabul kriterleri ve teknik notlar burada yer alacak.",
                status=status,
                priority=priority,
                assignee_id=assignee.id if assignee else None,
                created_by_id=owner.id or 0,
                due_date=(now + timedelta(days=due_in)).date() if due_in is not None else None,
                estimate_hours=float(2 + index % 5),
                position=index,
                completed_at=(now - timedelta(days=2)) if status == TaskStatus.DONE else None,
                created_at=now - timedelta(days=days_ago),
                updated_at=now - timedelta(days=max(days_ago - 1, 0)),
            )
            task.labels = [labels[key] for key in keys]
            session.add(task)
            created_tasks.append(task)

        mobile_tasks = [
            ("Tasarım sistemi renk paleti", TaskStatus.DONE, TaskPriority.MEDIUM, designer, 20),
            ("Ana ekran akışı", TaskStatus.IN_PROGRESS, TaskPriority.HIGH, designer, 10),
            ("Bildirim izinleri", TaskStatus.TODO, TaskPriority.MEDIUM, None, 5),
        ]
        for index, (title, status, priority, assignee, days_ago) in enumerate(mobile_tasks):
            session.add(
                Task(
                    project_id=mobile.id or 0,
                    title=title,
                    description=f"{title} — mobil istemci kapsamı.",
                    status=status,
                    priority=priority,
                    assignee_id=assignee.id if assignee else None,
                    created_by_id=owner.id or 0,
                    estimate_hours=3.0,
                    position=index,
                    completed_at=(now - timedelta(days=1)) if status == TaskStatus.DONE else None,
                    created_at=now - timedelta(days=days_ago),
                    updated_at=now - timedelta(days=1),
                )
            )

        session.commit()

        session.add_all(
            [
                Comment(
                    task_id=created_tasks[3].id or 0,
                    author_id=backend_dev.id or 0,
                    body="Zamanlayıcıyı uygulama içinde tutuyoruz; ilk sürümde yeterli olacak.",
                    created_at=now - timedelta(hours=5),
                ),
                Comment(
                    task_id=created_tasks[3].id or 0,
                    author_id=owner.id or 0,
                    body="Kontrol aralığını servis bazında ayarlanabilir yaptım, 30 sn alt sınır var.",
                    created_at=now - timedelta(hours=2),
                ),
                Comment(
                    task_id=created_tasks[6].id or 0,
                    author_id=designer.id or 0,
                    body="Arama kutusunda `lower()` yerine veritabanı tarafında `ilike` kullanılıyor, test edeyim.",
                    created_at=now - timedelta(hours=8),
                ),
            ]
        )

        activity_specs = [
            ("task.created", 'Erol Kaya "Servis izleme zamanlayıcısı" görevini oluşturdu', 9),
            (
                "task.status_changed",
                'Erol Kaya "Servis izleme zamanlayıcısı" görevini Devam ediyor olarak taşıdı',
                8,
            ),
            ("comment.created", 'Ayşe Demir "Servis izleme zamanlayıcısı" görevine yorum yaptı', 5),
            (
                "task.status_changed",
                'Ayşe Demir "Görev detay paneli" görevini İncelemede olarak taşıdı',
                3,
            ),
            ("member.added", "Erol Kaya, Mert Yılmaz kullanıcısını ekibe ekledi", 2),
        ]
        session.add_all(
            [
                Activity(
                    project_id=platform.id or 0,
                    actor_id=owner.id or 0,
                    action=action,
                    message=message,
                    created_at=now - timedelta(hours=hours_ago),
                )
                for action, message, hours_ago in activity_specs
            ]
        )

        session.add_all(
            [
                MonitoredService(
                    project_id=platform.id or 0,
                    name="Web uygulaması",
                    url="https://example.com",
                    interval_seconds=300,
                    created_at=now - timedelta(days=20),
                ),
                MonitoredService(
                    project_id=platform.id or 0,
                    name="Genel API",
                    url="https://www.python.org",
                    expected_status=200,
                    interval_seconds=600,
                    is_active=False,
                    created_at=now - timedelta(days=18),
                ),
                MonitoredService(
                    project_id=mobile.id or 0,
                    name="Mobil dağıtım servisi",
                    url="https://httpbin.org/status/200",
                    interval_seconds=900,
                    created_at=now - timedelta(days=10),
                ),
            ]
        )

        session.commit()

    logger.info("Demo veri oluşturuldu — giriş: %s / %s", DEMO_EMAIL, DEMO_PASSWORD)
