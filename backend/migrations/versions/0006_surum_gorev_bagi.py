"""Surum-gorev bagi: task.release_id (tek surum, fix version).

- task.release_id: görevin çıktığı sürüm; sürüm silinince NULL olur. Changelog bu bağdan
  üretilir (bkz. app/services/changelog.py).

Revizyon: 0006
Önceki: 0005
Oluşturulma: 2026-12-18 01:56:43.341910
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "fk_task_release_id_release"


def upgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("release_id", sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f("ix_task_release_id"), ["release_id"], unique=False)
        batch_op.create_foreign_key(FK_NAME, "release", ["release_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_task_release_id"))
        batch_op.drop_column("release_id")
