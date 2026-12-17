"""Alembic migration'ları: model–şema uyumu, tek head, geri alma ve eski veritabanı geçişi.

Dialect'ten bağımsız testler `TEST_POSTGRES_URL` tanımlıysa PostgreSQL'de de çalışır
(CI'daki postgres işi). Bu veritabanının `public` şeması her testte sıfırlanır:
yalnızca test için açılmış, boş bir veritabanı verin.
"""

import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlmodel import Session, SQLModel

import app.models  # noqa: F401
from app.db.upgrade import alembic_config, current_revision, head_revision, upgrade_database
from app.models import User

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")


def _reset_postgres(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


@pytest.fixture
def sqlite_engine():
    # Bellek içi SQLite: SingletonThreadPool sayesinde aynı iş parçacığındaki bağlantılar
    # aynı veritabanını görür.
    engine = create_engine("sqlite://")
    yield engine
    engine.dispose()


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param(
            "postgresql",
            marks=pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL tanımlı değil"),
        ),
    ]
)
def engine(request):
    if request.param == "sqlite":
        engine = create_engine("sqlite://")
        yield engine
        engine.dispose()
        return

    engine = create_engine(POSTGRES_URL)
    _reset_postgres(engine)
    yield engine
    _reset_postgres(engine)
    engine.dispose()


def _schema_drift(engine: Engine) -> list:
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return compare_metadata(context, SQLModel.metadata)


def test_single_head():
    heads = ScriptDirectory.from_config(alembic_config()).get_heads()
    assert len(heads) == 1, f"Birden fazla head var, merge revizyonu gerekli: {heads}"


def test_migrations_match_models(engine):
    """Model değişip migration yazılmadıysa bu test kırılır.

    Çözüm: `uv run alembic revision --autogenerate -m "..."` ve oluşan dosyayı gözden geçirmek.
    """
    upgrade_database(engine)

    assert _schema_drift(engine) == []
    with engine.connect() as connection:
        assert current_revision(connection) == head_revision()


def test_downgrade_to_base_and_upgrade_again(engine):
    upgrade_database(engine)

    with engine.begin() as connection:
        command.downgrade(alembic_config(connection), "base")
    inspector = inspect(engine)
    assert set(inspector.get_table_names()) <= {"alembic_version"}
    if engine.dialect.name == "postgresql":
        assert inspector.get_enums() == []

    upgrade_database(engine)
    assert _schema_drift(engine) == []


def test_upgrade_is_idempotent(engine):
    upgrade_database(engine)
    upgrade_database(engine)

    with engine.connect() as connection:
        assert current_revision(connection) == head_revision()


def _create_pre_alembic_schema(engine: Engine) -> None:
    """Alembic öncesi `create_all` ile kurulmuş veritabanı: başlangıç (0001) şeması, sürüm kaydı yok.

    Bugünkü modellerle `create_all` sonraki revizyonların kolonlarını da içerirdi; Alembic öncesi
    bir veritabanında bunlar olamaz.
    """
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), "0001")
        connection.execute(text("DROP TABLE alembic_version"))


def test_create_all_database_is_adopted_without_data_loss(engine):
    """Alembic öncesi `create_all` ile kurulmuş veritabanı veri kaybetmeden sürüme bağlanır."""
    _create_pre_alembic_schema(engine)
    with Session(engine) as session:
        session.add(User(email="eski@test.dev", full_name="Eski Kullanıcı", hashed_password="x"))
        session.commit()

    upgrade_database(engine)

    with engine.connect() as connection:
        assert current_revision(connection) == head_revision()
    with Session(engine) as session:
        emails = session.execute(select(User.email)).scalars().all()
    assert emails == ["eski@test.dev"]
    assert _schema_drift(engine) == []


def test_legacy_database_missing_tables_gets_them(sqlite_engine):
    """Eski bir sürümden kalan, sonradan eklenen tabloları içermeyen veritabanı tamamlanır."""
    engine = sqlite_engine
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE user (id INTEGER PRIMARY KEY, email VARCHAR(255) NOT NULL, "
                "full_name VARCHAR(120) NOT NULL, hashed_password VARCHAR NOT NULL, "
                "is_active BOOLEAN NOT NULL, created_at DATETIME NOT NULL)"
            )
        )

    upgrade_database(engine)

    tables = set(inspect(engine).get_table_names())
    assert {"decision", "telegramlink", "milestone", "task"} <= tables


# Alembic öncesi gerçek bir veritabanındaki DDL: enum 3 değerliyken kurulan `notification.type`
# ve sonradan `ALTER TABLE` + `CREATE UNIQUE INDEX` ile eklenen görev numarası.
_LEGACY_TASK_DDL = (
    "CREATE TABLE task (id INTEGER NOT NULL, project_id INTEGER NOT NULL, "
    "title VARCHAR(240) NOT NULL, description VARCHAR(10000) NOT NULL, "
    "status VARCHAR(11) NOT NULL, priority VARCHAR(6) NOT NULL, assignee_id INTEGER, "
    "created_by_id INTEGER NOT NULL, due_date DATE, estimate_hours FLOAT, "
    "position INTEGER NOT NULL, completed_at DATETIME, created_at DATETIME NOT NULL, "
    "updated_at DATETIME NOT NULL, milestone_id INTEGER REFERENCES milestone(id), "
    "number INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (id), "
    "FOREIGN KEY(project_id) REFERENCES project (id), "
    "FOREIGN KEY(assignee_id) REFERENCES user (id), "
    "FOREIGN KEY(created_by_id) REFERENCES user (id))"
)
_LEGACY_NOTIFICATION_DDL = (
    "CREATE TABLE notification (id INTEGER NOT NULL, user_id INTEGER NOT NULL, "
    "actor_id INTEGER NOT NULL, project_id INTEGER NOT NULL, task_id INTEGER, "
    "type VARCHAR(8) NOT NULL, message VARCHAR(400) NOT NULL, is_read BOOLEAN NOT NULL, "
    "created_at DATETIME NOT NULL, PRIMARY KEY (id), "
    "FOREIGN KEY(user_id) REFERENCES user (id), FOREIGN KEY(actor_id) REFERENCES user (id), "
    "FOREIGN KEY(project_id) REFERENCES project (id), "
    "FOREIGN KEY(task_id) REFERENCES task (id))"
)


def test_legacy_schema_leftovers_are_normalized(sqlite_engine):
    """Eski DDL kalıntıları (index olarak uq_task_number, VARCHAR(8) tip) modele uydurulur."""
    engine = sqlite_engine
    _create_pre_alembic_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE notification"))
        connection.execute(text("DROP TABLE task"))
        connection.execute(text(_LEGACY_TASK_DDL))
        connection.execute(text(_LEGACY_NOTIFICATION_DDL))
        connection.execute(text("CREATE UNIQUE INDEX uq_task_number ON task (project_id, number)"))
        for table in ("task", "notification"):
            columns = {column["name"] for column in inspect(connection).get_columns(table)}
            for index in SQLModel.metadata.tables[table].indexes:
                if {column.name for column in index.columns} <= columns:
                    index.create(connection)
        connection.execute(
            text(
                "INSERT INTO task (id, project_id, title, description, status, priority, "
                "created_by_id, position, created_at, updated_at, number) VALUES "
                "(7, 1, 'Eski görev', '', 'TODO', 'MEDIUM', 1, 0, '2026-01-01', '2026-01-01', 3)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO notification (id, user_id, actor_id, project_id, type, message, "
                "is_read, created_at) VALUES "
                "(1, 1, 1, 1, 'SERVICE_RECOVERED', 'Servis düzeldi', 0, '2026-01-01')"
            )
        )

    upgrade_database(engine)

    assert _schema_drift(engine) == []
    with engine.connect() as connection:
        task = connection.execute(text("SELECT title, number FROM task WHERE id = 7")).one()
        kind = connection.execute(text("SELECT type FROM notification WHERE id = 1")).scalar()
    assert tuple(task) == ("Eski görev", 3)
    assert kind == "SERVICE_RECOVERED"
