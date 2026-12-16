"""Alembic öncesi küçük şema uyum adımları.

`create_all` yalnızca eksik tabloları oluşturur; var olan tablolara kolon eklemez.
Yeni kolonlar burada tek seferlik `ALTER TABLE` ile tamamlanır. Alembic'e
geçildiğinde bu dosya kaldırılabilir.
"""

from sqlalchemy import Connection, Engine, inspect, text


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


def ensure_legacy_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        task_number_added = False
        if "task" in tables:
            task_columns = {column["name"] for column in inspector.get_columns("task")}
            if "number" not in task_columns:
                connection.execute(
                    text("ALTER TABLE task ADD COLUMN number INTEGER NOT NULL DEFAULT 0")
                )
                # Çok eski/eksik şemalarda (yalnızca testlerde) numaralandırma atlanır.
                task_number_added = {"project_id", "created_at"} <= task_columns and (
                    "project" in tables
                )
            if "milestone_id" not in task_columns:
                connection.execute(
                    text(
                        "ALTER TABLE task ADD COLUMN milestone_id INTEGER REFERENCES milestone(id)"
                    )
                )
                connection.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_task_milestone_id ON task (milestone_id)")
                )

        if "project" in tables:
            project_columns = {column["name"] for column in inspector.get_columns("project")}
            if "last_decision_number" not in project_columns:
                connection.execute(
                    text(
                        "ALTER TABLE project ADD COLUMN "
                        "last_decision_number INTEGER NOT NULL DEFAULT 0"
                    )
                )
            if "last_task_number" not in project_columns:
                connection.execute(
                    text(
                        "ALTER TABLE project ADD COLUMN last_task_number INTEGER NOT NULL DEFAULT 0"
                    )
                )

        if task_number_added:
            _backfill_task_numbers(connection)

        if "monitoredservice" in tables:
            service_columns = {
                column["name"] for column in inspector.get_columns("monitoredservice")
            }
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

        if "servicecheck" in tables:
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_servicecheck_service_checked "
                    "ON servicecheck (service_id, checked_at)"
                )
            )

        if engine.dialect.name == "postgresql":
            enum_types = {item["name"]: item for item in inspector.get_enums()}
            enum_type = enum_types.get("notificationtype")
            if enum_type is not None:
                labels = set(enum_type["labels"])
                for label in ("SERVICE_DOWN", "SERVICE_RECOVERED", "DECISION"):
                    if label not in labels:
                        connection.execute(text(f"ALTER TYPE notificationtype ADD VALUE '{label}'"))
