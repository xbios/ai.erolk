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
from app.models.decision import Decision, DecisionStatus
from app.models.notification import Notification, NotificationType
from app.models.planning import (
    Milestone,
    Release,
    ReleaseEnvironment,
    ReleaseStatus,
    TaskDependency,
)
from app.models.project import Project, ProjectMember, Role
from app.models.project_context import LinkKind, ProjectLink, ProjectNote
from app.models.service import MonitoredService
from app.models.task import Label, Task, TaskPriority, TaskStatus
from app.models.tracking import TaskChecklistItem, TimeEntry
from app.models.user import User

logger = logging.getLogger("aierol.seed")

DEMO_EMAIL = "demo@aierol.dev"
DEMO_PASSWORD = "demo1234"

SETUP_NOTE = """# Geliştirme kurulumu

## Gereksinimler
- Node.js 20+
- Python 3.12 ve `uv`

## Çalıştırma
```powershell
npm install
npm run install:all
npm run dev
```

- Arayüz: http://localhost:3000
- API dokümanı: http://localhost:8000/api/docs

## Ortam değişkenleri
`backend/.env.example` dosyasını kopyalayın. Varsayılanlar SQLite ile çalışır,
PostgreSQL için `DATABASE_URL` değerini değiştirmek yeterli.

## Testler
`npm test` backend testlerini, `npm run lint` Ruff + TypeScript kontrolünü çalıştırır.
"""

ARCHITECTURE_NOTE = """# Mimari kararlar

## Neden SQLModel?
Tek model tanımıyla hem tablo hem API sözleşmesi üretiliyor; küçük ekipte
şema tekrarını önlüyor.

## Neden servis izleme uygulama içinde?
İlk sürümde ayrı bir worker ve kuyruk maliyetine girmemek için asyncio döngüsü
kullanılıyor. Ölçek gerekirse ARQ/Celery'ye taşınacak.

## Bilinen ödünleşimler
- JWT `localStorage` içinde; üretimde httpOnly cookie + refresh token gerekli.
- Şema Alembic migration'larıyla yönetiliyor; açılışta `upgrade head` çalışır.
- Görev listesinde N+1 sorgu var; veri büyüdüğünde `selectinload` eklenecek.
"""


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
            email="ayse@aierol.dev",
            full_name="Ayşe Demir",
            hashed_password=hash_password("demo1234"),
        )
        designer = User(
            email="mert@aierol.dev",
            full_name="Mert Yılmaz",
            hashed_password=hash_password("demo1234"),
        )
        session.add_all([owner, backend_dev, designer])
        session.commit()
        for user in (owner, backend_dev, designer):
            session.refresh(user)

        platform = Project(
            key="DEVT",
            name="aierol Platform",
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

        core = Milestone(
            project_id=platform.id or 0,
            title="v1.0 çekirdek",
            description="İlk sürüm için gerekli görev panosu, izleme ve iş birliği akışları.",
            due_date=(now + timedelta(days=14)).date(),
            created_at=now - timedelta(days=20),
            updated_at=now - timedelta(days=3),
        )
        polish = Milestone(
            project_id=platform.id or 0,
            title="v1.1 iyileştirmeler",
            description="Arama, erişilebilirlik ve performans iyileştirmeleri.",
            due_date=(now + timedelta(days=35)).date(),
            created_at=now - timedelta(days=10),
            updated_at=now - timedelta(days=1),
        )
        mobile_launch = Milestone(
            project_id=mobile.id or 0,
            title="Mağaza sürümü",
            description="İlk mağaza yayını için kalan akışlar.",
            due_date=(now + timedelta(days=21)).date(),
            created_at=now - timedelta(days=15),
            updated_at=now - timedelta(hours=4),
        )
        session.add_all([core, polish, mobile_launch])
        session.commit()
        for milestone in (core, polish, mobile_launch):
            session.refresh(milestone)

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

        session.add_all(
            [
                ProjectLink(
                    project_id=platform.id or 0,
                    label="Depo (GitHub)",
                    url="https://github.com/erolk/aierol",
                    kind=LinkKind.REPO,
                ),
                ProjectLink(
                    project_id=platform.id or 0,
                    label="Staging",
                    url="https://staging.aierol.dev",
                    kind=LinkKind.DEPLOY,
                ),
                ProjectLink(
                    project_id=platform.id or 0,
                    label="API dokümanı",
                    url="http://localhost:8000/api/docs",
                    kind=LinkKind.DOCS,
                ),
                ProjectLink(
                    project_id=mobile.id or 0,
                    label="Tasarım dosyası",
                    url="https://www.figma.com/file/aierol-mobil",
                    kind=LinkKind.DESIGN,
                ),
            ]
        )

        session.add_all(
            [
                ProjectNote(
                    project_id=platform.id or 0,
                    title="Geliştirme kurulumu",
                    body=SETUP_NOTE,
                    author_id=owner.id or 0,
                    created_at=now - timedelta(days=12),
                    updated_at=now - timedelta(days=2),
                ),
                ProjectNote(
                    project_id=platform.id or 0,
                    title="Mimari kararlar",
                    body=ARCHITECTURE_NOTE,
                    author_id=backend_dev.id or 0,
                    created_at=now - timedelta(days=8),
                    updated_at=now - timedelta(hours=6),
                ),
            ]
        )

        decision_specs = [
            # (başlık, durum, yazar, gün önce, bağlam, karar, sonuçlar)
            (
                "Varsayılan veritabanı SQLite, üretimde PostgreSQL",
                DecisionStatus.ACCEPTED,
                owner,
                40,
                "Platform tek komutla ayağa kalkmalı; ekip üyeleri harici servis kurmadan "
                "geliştirme yapabilmeli.",
                "Varsayılan `DATABASE_URL` SQLite dosyasıdır. Üretimde aynı modellerle "
                "PostgreSQL kullanılır; geçiş yalnızca bağlantı adresini değiştirir.",
                "- Sıfır kurulumla başlangıç\n- Eşzamanlı yazmada SQLite sınırları var\n"
                "- Dialect farkları için migration adımları iki veritabanında denenmeli",
            ),
            (
                "Servis kontrolleri doğrudan httpx ile",
                DecisionStatus.SUPERSEDED,
                backend_dev,
                30,
                "İlk sürümde servis sağlığını basitçe ölçmek istiyoruz.",
                "Her kontrol `httpx.get(url)` ile yapılır, yönlendirmeler otomatik izlenir.",
                "- Hızlı uygulanır\n- İç ağ adreslerine istek atılabilir (SSRF riski)",
            ),
            (
                "SSRF korumalı izleme istemcisi",
                DecisionStatus.ACCEPTED,
                backend_dev,
                20,
                "Kullanıcı tanımlı URL'ler sunucunun iç ağına erişim için kullanılabilir.",
                "DNS yalnızca genel IP'lere çözülür, bağlantı çözülen IP'ye sabitlenir, "
                "yönlendirmeler tek tek yeniden doğrulanır ve ortam proxy'leri kapatılır.",
                "- İç ağ ve metadata uç noktaları korunur\n"
                "- Özel ağdaki servisler izlenemez; gerekirse ayrı bir ajan gerekir",
            ),
            (
                "Zamanlayıcı uygulama süreci içinde",
                DecisionStatus.ACCEPTED,
                owner,
                18,
                "Periyodik sağlık kontrolleri için ayrı worker ve kuyruk maliyetine "
                "ilk sürümde girmek istemiyoruz.",
                "Kontrol döngüsü FastAPI lifespan'ında asyncio görevi olarak çalışır.",
                "- Ek servis yok\n- Tek instance varsayımı; ölçekte ARQ/Celery'ye taşınmalı",
            ),
            (
                "Oturum için httpOnly cookie ve refresh token",
                DecisionStatus.PROPOSED,
                owner,
                2,
                "JWT şu an `localStorage` içinde tutuluyor; XSS durumunda token çalınabilir.",
                "Erişim token'ı kısa ömürlü olur, refresh token httpOnly + SameSite "
                "cookie'de tutulur.",
                "- XSS'e karşı daha dayanıklı\n- CSRF koruması ve cookie ayarları gerekir",
            ),
        ]
        decisions: list[Decision] = []
        for number, (title, status, author, days_ago, context, body, consequences) in enumerate(
            decision_specs, start=1
        ):
            decided = status in {DecisionStatus.ACCEPTED, DecisionStatus.SUPERSEDED}
            decisions.append(
                Decision(
                    project_id=platform.id or 0,
                    number=number,
                    title=title,
                    status=status,
                    context=context,
                    decision=body,
                    consequences=consequences,
                    author_id=author.id or 0,
                    decided_at=now - timedelta(days=days_ago - 1) if decided else None,
                    created_at=now - timedelta(days=days_ago),
                    updated_at=now - timedelta(days=days_ago - 1),
                )
            )
        platform.last_decision_number = len(decisions)
        session.add_all([*decisions, platform])
        session.flush()
        decisions[1].superseded_by_id = decisions[2].id
        session.add(decisions[1])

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
                number=index + 1,
                title=title,
                description=f"{title} için kabul kriterleri ve teknik notlar burada yer alacak.",
                status=status,
                priority=priority,
                assignee_id=assignee.id if assignee else None,
                milestone_id=core.id if index < 5 else polish.id,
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
                    number=index + 1,
                    title=title,
                    description=f"{title} — mobil istemci kapsamı.",
                    status=status,
                    priority=priority,
                    assignee_id=assignee.id if assignee else None,
                    milestone_id=mobile_launch.id,
                    created_by_id=owner.id or 0,
                    estimate_hours=3.0,
                    position=index,
                    completed_at=(now - timedelta(days=1)) if status == TaskStatus.DONE else None,
                    created_at=now - timedelta(days=days_ago),
                    updated_at=now - timedelta(days=1),
                )
            )
        platform.last_task_number = len(task_specs)
        mobile.last_task_number = len(mobile_tasks)
        session.add(platform)
        session.add(mobile)

        session.commit()

        session.add_all(
            [
                Release(
                    project_id=platform.id or 0,
                    version="v0.3.0",
                    environment=ReleaseEnvironment.PRODUCTION,
                    status=ReleaseStatus.DEPLOYED,
                    commit_ref="a1b2c3d",
                    notes="Panoda sürükle-bırak ve servis izleme temel akışı.",
                    deployed_at=now - timedelta(days=12),
                    created_by_id=owner.id or 0,
                    created_at=now - timedelta(days=13),
                ),
                Release(
                    project_id=platform.id or 0,
                    version="v0.4.0-rc.1",
                    environment=ReleaseEnvironment.STAGING,
                    status=ReleaseStatus.DEPLOYED,
                    commit_ref="f7e8d9c",
                    notes="Sürüm adayı: proje genel bakışı, bağlantılar ve notlar.",
                    deployed_at=now - timedelta(hours=18),
                    created_by_id=backend_dev.id or 0,
                    created_at=now - timedelta(days=2),
                ),
                Release(
                    project_id=platform.id or 0,
                    version="v0.4.0",
                    environment=ReleaseEnvironment.PRODUCTION,
                    status=ReleaseStatus.PLANNED,
                    notes="Genel bakış ve notlar sonrası ilk üretim sürümü.",
                    created_by_id=owner.id or 0,
                    created_at=now - timedelta(hours=20),
                ),
                Release(
                    project_id=mobile.id or 0,
                    version="1.0.0-beta",
                    environment=ReleaseEnvironment.STAGING,
                    status=ReleaseStatus.DEPLOYED,
                    commit_ref="b9c1d2e",
                    notes="TestFlight beta dağıtımı.",
                    deployed_at=now - timedelta(days=4),
                    created_by_id=designer.id or 0,
                    created_at=now - timedelta(days=5),
                ),
            ]
        )

        session.add_all(
            [
                TaskDependency(
                    task_id=created_tasks[6].id or 0,
                    blocked_by_task_id=created_tasks[3].id or 0,
                ),
                TaskDependency(
                    task_id=created_tasks[9].id or 0,
                    blocked_by_task_id=created_tasks[6].id or 0,
                ),
            ]
        )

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

        session.add_all(
            [
                TaskChecklistItem(
                    task_id=created_tasks[3].id or 0,
                    title="HTTP istemcisi ve timeout",
                    is_done=True,
                    position=0,
                ),
                TaskChecklistItem(
                    task_id=created_tasks[3].id or 0,
                    title="Servis başına aralık sınırı",
                    is_done=True,
                    position=1,
                ),
                TaskChecklistItem(
                    task_id=created_tasks[3].id or 0,
                    title="Hata durumunda tekrar deneme",
                    is_done=False,
                    position=2,
                ),
                TaskChecklistItem(
                    task_id=created_tasks[2].id or 0,
                    title="Yorum listesi ve form",
                    is_done=True,
                    position=0,
                ),
                TaskChecklistItem(
                    task_id=created_tasks[2].id or 0,
                    title="Mobil drawer davranışı",
                    is_done=False,
                    position=1,
                ),
            ]
        )

        session.add_all(
            [
                TimeEntry(
                    task_id=created_tasks[3].id or 0,
                    user_id=owner.id or 0,
                    hours=3.5,
                    note="Zamanlayıcı iskeleti",
                    spent_on=(now - timedelta(days=2)).date(),
                ),
                TimeEntry(
                    task_id=created_tasks[3].id or 0,
                    user_id=backend_dev.id or 0,
                    hours=2.0,
                    note="Timeout ve hata yönetimi",
                    spent_on=(now - timedelta(days=1)).date(),
                ),
                TimeEntry(
                    task_id=created_tasks[4].id or 0,
                    user_id=designer.id or 0,
                    hours=4.0,
                    note="Metrik kart yerleşimi",
                    spent_on=(now - timedelta(days=3)).date(),
                ),
                TimeEntry(
                    task_id=created_tasks[2].id or 0,
                    user_id=backend_dev.id or 0,
                    hours=1.5,
                    note="Drawer düzeni",
                    spent_on=(now - timedelta(days=4)).date(),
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
                Notification(
                    user_id=owner.id or 0,
                    actor_id=backend_dev.id or 0,
                    project_id=platform.id or 0,
                    task_id=created_tasks[9].id or 0,
                    type=NotificationType.ASSIGNED,
                    message='Ayşe Demir sana "Uptime grafiğinde 24 saatlik pencere" görevini atadı',
                    is_read=False,
                    created_at=now - timedelta(hours=3),
                ),
                Notification(
                    user_id=owner.id or 0,
                    actor_id=designer.id or 0,
                    project_id=platform.id or 0,
                    task_id=created_tasks[2].id or 0,
                    type=NotificationType.MENTION,
                    message='Mert Yılmaz, "Görev detay paneli" görevinde senden bahsetti',
                    is_read=False,
                    created_at=now - timedelta(hours=6),
                ),
                Notification(
                    user_id=owner.id or 0,
                    actor_id=backend_dev.id or 0,
                    project_id=platform.id or 0,
                    task_id=created_tasks[3].id or 0,
                    type=NotificationType.COMMENT,
                    message='Ayşe Demir, "Servis izleme zamanlayıcısı" görevine yorum yaptı',
                    is_read=True,
                    created_at=now - timedelta(days=1),
                ),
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

    logger.info("Demo data created - login: %s / %s", DEMO_EMAIL, DEMO_PASSWORD)
