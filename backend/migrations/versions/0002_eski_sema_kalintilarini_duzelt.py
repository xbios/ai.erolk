"""Eski sema kalintilarini duzelt (create_all doneminden kalan farklar).

Alembic ilk satırı açılışta logladığı için ASCII tutulur (Windows konsol kodlaması).

Revizyon: 0002
Önceki: 0001
Oluşturulma: 2026-12-17

Alembic öncesi kurulmuş veritabanlarında model ile birebir uyuşmayan iki kalıntı
kalabiliyordu; işlevi bozmasalar da `alembic check` ve autogenerate her seferinde
sahte değişiklik önerir:

- `uq_task_number` eski yolda benzersiz *index* olarak oluşturuldu; model bunu
  *unique constraint* olarak tanımlar.
- SQLite'ta `notification.type`, enum'da 3 değer varken `VARCHAR(8)` olarak kuruldu.

Her iki adım da koşulludur: temiz kurulan veritabanlarında hiçbir şey yapmaz.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTIFICATION_TYPES = (
    "MENTION",
    "ASSIGNED",
    "COMMENT",
    "SERVICE_DOWN",
    "SERVICE_RECOVERED",
    "DECISION",
)


def _task_number_is_plain_index(inspector: sa.Inspector) -> bool:
    constraints = {item["name"] for item in inspector.get_unique_constraints("task")}
    indexes = {
        item["name"]
        for item in inspector.get_indexes("task")
        if not item.get("duplicates_constraint")
    }
    return "uq_task_number" in indexes and "uq_task_number" not in constraints


def _notification_type_too_short(inspector: sa.Inspector) -> bool:
    column = next(item for item in inspector.get_columns("notification") if item["name"] == "type")
    length = getattr(column["type"], "length", None)
    return length is not None and length < max(len(value) for value in NOTIFICATION_TYPES)


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    if _task_number_is_plain_index(inspector):
        op.drop_index("uq_task_number", table_name="task")
        with op.batch_alter_table("task") as batch_op:
            batch_op.create_unique_constraint("uq_task_number", ["project_id", "number"])

    # PostgreSQL'de tip zaten native enum; uzunluk kalıntısı yalnızca SQLite'ta olur.
    if connection.dialect.name == "sqlite" and _notification_type_too_short(inspector):
        with op.batch_alter_table("notification") as batch_op:
            batch_op.alter_column(
                "type",
                existing_type=sa.String(),
                type_=sa.Enum(*NOTIFICATION_TYPES, name="notificationtype"),
                existing_nullable=False,
            )


def downgrade() -> None:
    # Yalnızca eski kalıntıları modele uydurur; geri alınacak anlamlı bir şema farkı yok.
    pass
