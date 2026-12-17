"""Surum-izleme: geri alma adayi ve olay gorevinin supheli surumu.

- release.rollback_candidate: production deploy'undan kısa süre sonra servis düştü;
  mevcut sürümler aday değildir (server_default false).
- task.suspected_release_id: olay görevinin şüpheli sürümü; sürüm silinince NULL olur.

Revizyon: 0005
Önceki: 0004
Oluşturulma: 2026-12-18 01:44:52.632304
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "fk_task_suspected_release_id_release"


def upgrade() -> None:
    with op.batch_alter_table("release", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("rollback_candidate", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("suspected_release_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_task_suspected_release_id"), ["suspected_release_id"], unique=False
        )
        batch_op.create_foreign_key(
            FK_NAME, "release", ["suspected_release_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_task_suspected_release_id"))
        batch_op.drop_column("suspected_release_id")

    with op.batch_alter_table("release", schema=None) as batch_op:
        batch_op.drop_column("rollback_candidate")
