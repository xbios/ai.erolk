"""Baslangic semasi (Alembic oncesi tum tablolar).

Alembic ilk satırı açılışta logladığı için ASCII tutulur (Windows konsol kodlaması).

Revizyon: 0001
Önceki: -
Oluşturulma: 2026-12-17

Bu revizyon iki durumu da aynı şemaya getirir:

- Boş veritabanı: tüm tablolar oluşturulur.
- Alembic öncesi (`create_all` ile kurulmuş) veritabanı: yalnızca eksik tablolar
  oluşturulur, var olan tablolara sonradan eklenen kolonlar/indeksler tamamlanır
  (eski `ensure_legacy_columns` adımları, aşağıda `_upgrade_legacy_schema`).

Bu dosya dondurulmuştur: yeni şema değişiklikleri yeni bir revizyonla yapılır.
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op
from sqlalchemy import Connection, text
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUM_TYPES = (
    "projectstatus",
    "decisionstatus",
    "servicestatus",
    "linkkind",
    "role",
    "releaseenvironment",
    "releasestatus",
    "taskstatus",
    "taskpriority",
    "notificationtype",
)


def _backfill_task_numbers(connection: Connection) -> None:
    """Var olan görevlere proje içinde oluşturulma sırasına göre 1'den numara verir."""
    rows = connection.execute(
        text("SELECT id, project_id FROM task ORDER BY project_id, created_at, id")
    ).all()
    counters: dict[int, int] = {}
    for task_id, project_id in rows:
        counters[project_id] = counters.get(project_id, 0) + 1
        connection.execute(
            text("UPDATE task SET number = :number WHERE id = :id"),
            {"number": counters[project_id], "id": task_id},
        )
    connection.execute(
        text(
            "UPDATE project SET last_task_number = "
            "(SELECT COALESCE(MAX(number), 0) FROM task WHERE task.project_id = project.id)"
        )
    )
    connection.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_task_number ON task (project_id, number)")
    )


def _upgrade_legacy_schema(connection: Connection, existing: set[str]) -> None:
    """Alembic öncesi tablolara sonradan eklenen kolon ve indeksleri tamamlar (idempotent)."""
    inspector = sa.inspect(connection)

    task_number_added = False
    if "task" in existing:
        task_columns = {column["name"] for column in inspector.get_columns("task")}
        if "number" not in task_columns:
            connection.execute(
                text("ALTER TABLE task ADD COLUMN number INTEGER NOT NULL DEFAULT 0")
            )
            # Çok eski/eksik şemalarda (yalnızca testlerde) numaralandırma atlanır.
            task_number_added = {"project_id", "created_at"} <= task_columns and (
                "project" in existing
            )
        if "milestone_id" not in task_columns:
            connection.execute(
                text("ALTER TABLE task ADD COLUMN milestone_id INTEGER REFERENCES milestone(id)")
            )
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_task_milestone_id ON task (milestone_id)")
            )

    if "project" in existing:
        project_columns = {column["name"] for column in inspector.get_columns("project")}
        if "last_decision_number" not in project_columns:
            connection.execute(
                text(
                    "ALTER TABLE project ADD COLUMN last_decision_number INTEGER NOT NULL DEFAULT 0"
                )
            )
        if "last_task_number" not in project_columns:
            connection.execute(
                text("ALTER TABLE project ADD COLUMN last_task_number INTEGER NOT NULL DEFAULT 0")
            )

    if task_number_added:
        _backfill_task_numbers(connection)

    if "monitoredservice" in existing:
        service_columns = {column["name"] for column in inspector.get_columns("monitoredservice")}
        if "consecutive_failures" not in service_columns:
            connection.execute(
                text(
                    "ALTER TABLE monitoredservice ADD COLUMN "
                    "consecutive_failures INTEGER NOT NULL DEFAULT 0"
                )
            )
        if "alert_active" not in service_columns:
            connection.execute(
                text(
                    "ALTER TABLE monitoredservice ADD COLUMN "
                    "alert_active BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )

    if "servicecheck" in existing:
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_servicecheck_service_checked "
                "ON servicecheck (service_id, checked_at)"
            )
        )

    if connection.dialect.name == "postgresql":
        enum_type = {item["name"]: item for item in inspector.get_enums()}.get("notificationtype")
        if enum_type is not None:
            labels = set(enum_type["labels"])
            for label in ("SERVICE_DOWN", "SERVICE_RECOVERED", "DECISION"):
                if label not in labels:
                    connection.execute(text(f"ALTER TYPE notificationtype ADD VALUE '{label}'"))


def upgrade() -> None:
    connection = op.get_bind()
    existing = set(sa.inspect(connection).get_table_names()) - {"alembic_version"}

    if "user" not in existing:
        op.create_table(
            "user",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
            sa.Column("full_name", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
            sa.Column("hashed_password", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("user", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_user_email"), ["email"], unique=True)

    if "project" not in existing:
        op.create_table(
            "project",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("key", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False),
            sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
            sa.Column("description", sqlmodel.sql.sqltypes.AutoString(length=2000), nullable=False),
            sa.Column(
                "status", sa.Enum("ACTIVE", "ARCHIVED", name="projectstatus"), nullable=False
            ),
            sa.Column("owner_id", sa.Integer(), nullable=False),
            sa.Column("last_decision_number", sa.Integer(), nullable=False),
            sa.Column("last_task_number", sa.Integer(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["owner_id"],
                ["user.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("project", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_project_key"), ["key"], unique=True)
            batch_op.create_index(batch_op.f("ix_project_owner_id"), ["owner_id"], unique=False)

    if "telegramlink" not in existing:
        op.create_table(
            "telegramlink",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("chat_id", sa.BigInteger(), nullable=True),
            sa.Column(
                "telegram_username", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True
            ),
            sa.Column("link_code", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
            sa.Column("code_expires_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("notifications_enabled", sa.Boolean(), nullable=False),
            sa.Column("last_notification_id", sa.Integer(), nullable=False),
            sa.Column("linked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["user.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("chat_id"),
        )
        with op.batch_alter_table("telegramlink", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_telegramlink_link_code"), ["link_code"], unique=True
            )
            batch_op.create_index(batch_op.f("ix_telegramlink_user_id"), ["user_id"], unique=True)

    if "activity" not in existing:
        op.create_table(
            "activity",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("actor_id", sa.Integer(), nullable=False),
            sa.Column("action", sqlmodel.sql.sqltypes.AutoString(length=60), nullable=False),
            sa.Column("message", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=False),
            sa.Column("entity_type", sqlmodel.sql.sqltypes.AutoString(length=40), nullable=True),
            sa.Column("entity_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["actor_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("activity", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_activity_created_at"), ["created_at"], unique=False
            )
            batch_op.create_index(
                batch_op.f("ix_activity_project_id"), ["project_id"], unique=False
            )

    if "decision" not in existing:
        op.create_table(
            "decision",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("number", sa.Integer(), nullable=False),
            sa.Column("title", sqlmodel.sql.sqltypes.AutoString(length=160), nullable=False),
            sa.Column(
                "status",
                sa.Enum(
                    "PROPOSED",
                    "ACCEPTED",
                    "REJECTED",
                    "DEPRECATED",
                    "SUPERSEDED",
                    name="decisionstatus",
                ),
                nullable=False,
            ),
            sa.Column("context", sqlmodel.sql.sqltypes.AutoString(length=10000), nullable=False),
            sa.Column("decision", sqlmodel.sql.sqltypes.AutoString(length=10000), nullable=False),
            sa.Column(
                "consequences", sqlmodel.sql.sqltypes.AutoString(length=10000), nullable=False
            ),
            sa.Column("superseded_by_id", sa.Integer(), nullable=True),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("decided_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["author_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.ForeignKeyConstraint(
                ["superseded_by_id"],
                ["decision.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "number", name="uq_decision_number"),
        )
        with op.batch_alter_table("decision", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_decision_author_id"), ["author_id"], unique=False)
            batch_op.create_index(
                batch_op.f("ix_decision_project_id"), ["project_id"], unique=False
            )

    if "label" not in existing:
        op.create_table(
            "label",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=40), nullable=False),
            sa.Column("color", sqlmodel.sql.sqltypes.AutoString(length=20), nullable=False),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("label", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_label_project_id"), ["project_id"], unique=False)

    if "milestone" not in existing:
        op.create_table(
            "milestone",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("title", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
            sa.Column("description", sqlmodel.sql.sqltypes.AutoString(length=2000), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("completed_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("milestone", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_milestone_project_id"), ["project_id"], unique=False
            )

    if "monitoredservice" not in existing:
        op.create_table(
            "monitoredservice",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
            sa.Column("url", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=False),
            sa.Column("method", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False),
            sa.Column("expected_status", sa.Integer(), nullable=False),
            sa.Column("interval_seconds", sa.Integer(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("last_checked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column(
                "last_status",
                sa.Enum("UP", "DOWN", "DEGRADED", "UNKNOWN", name="servicestatus"),
                nullable=False,
            ),
            sa.Column("last_status_code", sa.Integer(), nullable=True),
            sa.Column("last_latency_ms", sa.Integer(), nullable=True),
            sa.Column("last_error", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=True),
            sa.Column("consecutive_failures", sa.Integer(), nullable=False),
            sa.Column("alert_active", sa.Boolean(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("monitoredservice", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_monitoredservice_project_id"), ["project_id"], unique=False
            )

    if "projectlink" not in existing:
        op.create_table(
            "projectlink",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("label", sqlmodel.sql.sqltypes.AutoString(length=60), nullable=False),
            sa.Column("url", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=False),
            sa.Column(
                "kind",
                sa.Enum(
                    "REPO", "LOCAL", "DEPLOY", "DOCS", "DESIGN", "CI", "OTHER", name="linkkind"
                ),
                nullable=False,
            ),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("projectlink", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_projectlink_project_id"), ["project_id"], unique=False
            )

    if "projectmember" not in existing:
        op.create_table(
            "projectmember",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column(
                "role", sa.Enum("OWNER", "ADMIN", "MEMBER", "VIEWER", name="role"), nullable=False
            ),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["user.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "user_id", name="uq_project_member"),
        )
        with op.batch_alter_table("projectmember", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_projectmember_project_id"), ["project_id"], unique=False
            )
            batch_op.create_index(batch_op.f("ix_projectmember_user_id"), ["user_id"], unique=False)

    if "projectnote" not in existing:
        op.create_table(
            "projectnote",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("title", sqlmodel.sql.sqltypes.AutoString(length=120), nullable=False),
            sa.Column("body", sqlmodel.sql.sqltypes.AutoString(length=20000), nullable=False),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["author_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("projectnote", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_projectnote_author_id"), ["author_id"], unique=False
            )
            batch_op.create_index(
                batch_op.f("ix_projectnote_project_id"), ["project_id"], unique=False
            )

    if "release" not in existing:
        op.create_table(
            "release",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("version", sqlmodel.sql.sqltypes.AutoString(length=40), nullable=False),
            sa.Column(
                "environment",
                sa.Enum("DEVELOPMENT", "STAGING", "PRODUCTION", "OTHER", name="releaseenvironment"),
                nullable=False,
            ),
            sa.Column(
                "status",
                sa.Enum("PLANNED", "DEPLOYED", "FAILED", "ROLLED_BACK", name="releasestatus"),
                nullable=False,
            ),
            sa.Column("commit_ref", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True),
            sa.Column("notes", sqlmodel.sql.sqltypes.AutoString(length=4000), nullable=False),
            sa.Column("deployed_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_by_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["created_by_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("release", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_release_project_id"), ["project_id"], unique=False)

    if "servicecheck" not in existing:
        op.create_table(
            "servicecheck",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("service_id", sa.Integer(), nullable=False),
            sa.Column("status_code", sa.Integer(), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("ok", sa.Boolean(), nullable=False),
            sa.Column("error", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=True),
            sa.Column("checked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["service_id"],
                ["monitoredservice.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("servicecheck", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_servicecheck_checked_at"), ["checked_at"], unique=False
            )
            batch_op.create_index(
                "ix_servicecheck_service_checked", ["service_id", "checked_at"], unique=False
            )
            batch_op.create_index(
                batch_op.f("ix_servicecheck_service_id"), ["service_id"], unique=False
            )

    if "task" not in existing:
        op.create_table(
            "task",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("number", sa.Integer(), nullable=False),
            sa.Column("title", sqlmodel.sql.sqltypes.AutoString(length=240), nullable=False),
            sa.Column(
                "description", sqlmodel.sql.sqltypes.AutoString(length=10000), nullable=False
            ),
            sa.Column(
                "status",
                sa.Enum("BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "DONE", name="taskstatus"),
                nullable=False,
            ),
            sa.Column(
                "priority",
                sa.Enum("LOW", "MEDIUM", "HIGH", "URGENT", name="taskpriority"),
                nullable=False,
            ),
            sa.Column("assignee_id", sa.Integer(), nullable=True),
            sa.Column("milestone_id", sa.Integer(), nullable=True),
            sa.Column("created_by_id", sa.Integer(), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("estimate_hours", sa.Float(), nullable=True),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("completed_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["assignee_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["created_by_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["milestone_id"],
                ["milestone.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "number", name="uq_task_number"),
        )
        with op.batch_alter_table("task", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_task_assignee_id"), ["assignee_id"], unique=False)
            batch_op.create_index(
                batch_op.f("ix_task_milestone_id"), ["milestone_id"], unique=False
            )
            batch_op.create_index(batch_op.f("ix_task_priority"), ["priority"], unique=False)
            batch_op.create_index(batch_op.f("ix_task_project_id"), ["project_id"], unique=False)
            batch_op.create_index(batch_op.f("ix_task_status"), ["status"], unique=False)

    if "comment" not in existing:
        op.create_table(
            "comment",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("body", sqlmodel.sql.sqltypes.AutoString(length=5000), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["author_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["task_id"],
                ["task.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("comment", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_comment_task_id"), ["task_id"], unique=False)

    if "notification" not in existing:
        op.create_table(
            "notification",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("actor_id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=True),
            sa.Column(
                "type",
                sa.Enum(
                    "MENTION",
                    "ASSIGNED",
                    "COMMENT",
                    "SERVICE_DOWN",
                    "SERVICE_RECOVERED",
                    "DECISION",
                    name="notificationtype",
                ),
                nullable=False,
            ),
            sa.Column("message", sqlmodel.sql.sqltypes.AutoString(length=400), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["actor_id"],
                ["user.id"],
            ),
            sa.ForeignKeyConstraint(
                ["project_id"],
                ["project.id"],
            ),
            sa.ForeignKeyConstraint(
                ["task_id"],
                ["task.id"],
            ),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["user.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("notification", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_notification_is_read"), ["is_read"], unique=False)
            batch_op.create_index(
                batch_op.f("ix_notification_project_id"), ["project_id"], unique=False
            )
            batch_op.create_index(batch_op.f("ix_notification_user_id"), ["user_id"], unique=False)

    if "taskchecklistitem" not in existing:
        op.create_table(
            "taskchecklistitem",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("title", sqlmodel.sql.sqltypes.AutoString(length=200), nullable=False),
            sa.Column("is_done", sa.Boolean(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["task_id"],
                ["task.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("taskchecklistitem", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_taskchecklistitem_task_id"), ["task_id"], unique=False
            )

    if "taskdependency" not in existing:
        op.create_table(
            "taskdependency",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("blocked_by_task_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["blocked_by_task_id"],
                ["task.id"],
            ),
            sa.ForeignKeyConstraint(
                ["task_id"],
                ["task.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("task_id", "blocked_by_task_id", name="uq_task_dependency"),
        )
        with op.batch_alter_table("taskdependency", schema=None) as batch_op:
            batch_op.create_index(
                batch_op.f("ix_taskdependency_blocked_by_task_id"),
                ["blocked_by_task_id"],
                unique=False,
            )
            batch_op.create_index(
                batch_op.f("ix_taskdependency_task_id"), ["task_id"], unique=False
            )

    if "tasklabel" not in existing:
        op.create_table(
            "tasklabel",
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("label_id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["label_id"], ["label.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["task_id"], ["task.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("task_id", "label_id"),
        )

    if "timeentry" not in existing:
        op.create_table(
            "timeentry",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("hours", sa.Float(), nullable=False),
            sa.Column("note", sqlmodel.sql.sqltypes.AutoString(length=500), nullable=False),
            sa.Column("spent_on", sa.Date(), nullable=False),
            sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["task_id"],
                ["task.id"],
            ),
            sa.ForeignKeyConstraint(
                ["user_id"],
                ["user.id"],
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("timeentry", schema=None) as batch_op:
            batch_op.create_index(batch_op.f("ix_timeentry_task_id"), ["task_id"], unique=False)
            batch_op.create_index(batch_op.f("ix_timeentry_user_id"), ["user_id"], unique=False)

    if existing:
        _upgrade_legacy_schema(connection, existing)


def downgrade() -> None:
    with op.batch_alter_table("timeentry", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_timeentry_user_id"))
        batch_op.drop_index(batch_op.f("ix_timeentry_task_id"))

    op.drop_table("timeentry")
    op.drop_table("tasklabel")
    with op.batch_alter_table("taskdependency", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_taskdependency_task_id"))
        batch_op.drop_index(batch_op.f("ix_taskdependency_blocked_by_task_id"))

    op.drop_table("taskdependency")
    with op.batch_alter_table("taskchecklistitem", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_taskchecklistitem_task_id"))

    op.drop_table("taskchecklistitem")
    with op.batch_alter_table("notification", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_notification_user_id"))
        batch_op.drop_index(batch_op.f("ix_notification_project_id"))
        batch_op.drop_index(batch_op.f("ix_notification_is_read"))

    op.drop_table("notification")
    with op.batch_alter_table("comment", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_comment_task_id"))

    op.drop_table("comment")
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_task_status"))
        batch_op.drop_index(batch_op.f("ix_task_project_id"))
        batch_op.drop_index(batch_op.f("ix_task_priority"))
        batch_op.drop_index(batch_op.f("ix_task_milestone_id"))
        batch_op.drop_index(batch_op.f("ix_task_assignee_id"))

    op.drop_table("task")
    with op.batch_alter_table("servicecheck", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_servicecheck_service_id"))
        batch_op.drop_index("ix_servicecheck_service_checked")
        batch_op.drop_index(batch_op.f("ix_servicecheck_checked_at"))

    op.drop_table("servicecheck")
    with op.batch_alter_table("release", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_release_project_id"))

    op.drop_table("release")
    with op.batch_alter_table("projectnote", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_projectnote_project_id"))
        batch_op.drop_index(batch_op.f("ix_projectnote_author_id"))

    op.drop_table("projectnote")
    with op.batch_alter_table("projectmember", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_projectmember_user_id"))
        batch_op.drop_index(batch_op.f("ix_projectmember_project_id"))

    op.drop_table("projectmember")
    with op.batch_alter_table("projectlink", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_projectlink_project_id"))

    op.drop_table("projectlink")
    with op.batch_alter_table("monitoredservice", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_monitoredservice_project_id"))

    op.drop_table("monitoredservice")
    with op.batch_alter_table("milestone", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_milestone_project_id"))

    op.drop_table("milestone")
    with op.batch_alter_table("label", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_label_project_id"))

    op.drop_table("label")
    with op.batch_alter_table("decision", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_decision_project_id"))
        batch_op.drop_index(batch_op.f("ix_decision_author_id"))

    op.drop_table("decision")
    with op.batch_alter_table("activity", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_activity_project_id"))
        batch_op.drop_index(batch_op.f("ix_activity_created_at"))

    op.drop_table("activity")
    with op.batch_alter_table("telegramlink", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_telegramlink_user_id"))
        batch_op.drop_index(batch_op.f("ix_telegramlink_link_code"))

    op.drop_table("telegramlink")
    with op.batch_alter_table("project", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_project_owner_id"))
        batch_op.drop_index(batch_op.f("ix_project_key"))

    op.drop_table("project")
    with op.batch_alter_table("user", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_user_email"))

    op.drop_table("user")

    # PostgreSQL'de enum tipleri tablolarla birlikte silinmez.
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        for name in ENUM_TYPES:
            postgresql.ENUM(name=name).drop(connection, checkfirst=True)
