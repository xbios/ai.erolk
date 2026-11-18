"""Alembic öncesi küçük şema uyum adımları.

`create_all` yalnızca eksik tabloları oluşturur; var olan tablolara kolon eklemez.
Yeni kolonlar burada tek seferlik `ALTER TABLE` ile tamamlanır. Alembic'e
geçildiğinde bu dosya kaldırılabilir.
"""

from sqlalchemy import Engine, inspect, text


def ensure_legacy_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "task" not in tables:
        return

    columns = {column["name"] for column in inspector.get_columns("task")}
    if "milestone_id" in columns:
        return

    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE task ADD COLUMN milestone_id INTEGER REFERENCES milestone(id)")
        )
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_task_milestone_id ON task (milestone_id)")
        )
