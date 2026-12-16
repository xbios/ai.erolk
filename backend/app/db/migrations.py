"""Alembic öncesi küçük şema uyum adımları.

`create_all` yalnızca eksik tabloları oluşturur; var olan tablolara kolon eklemez.
Yeni kolonlar burada tek seferlik `ALTER TABLE` ile tamamlanır. Alembic'e
geçildiğinde bu dosya kaldırılabilir.
"""

from sqlalchemy import Engine, inspect, text


def ensure_legacy_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        if "task" in tables:
            task_columns = {column["name"] for column in inspector.get_columns("task")}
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
                        connection.execute(
                            text(f"ALTER TYPE notificationtype ADD VALUE '{label}'")
                        )
