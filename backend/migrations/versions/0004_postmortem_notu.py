"""Postmortem notu: projectnote -> olay gorevi bagi.

- projectnote.incident_task_id: postmortem notunun olay görevi; görev silinince NULL olur.
- uq_projectnote_incident_task: bir görevin en fazla bir postmortem notu olur.

Revizyon: 0004
Önceki: 0003
Oluşturulma: 2026-12-18 01:23:57.970466
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "fk_projectnote_incident_task_id_task"


def upgrade() -> None:
    with op.batch_alter_table("projectnote", schema=None) as batch_op:
        batch_op.add_column(sa.Column("incident_task_id", sa.Integer(), nullable=True))
        batch_op.create_unique_constraint("uq_projectnote_incident_task", ["incident_task_id"])
        batch_op.create_foreign_key(
            FK_NAME, "task", ["incident_task_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("projectnote", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_constraint("uq_projectnote_incident_task", type_="unique")
        batch_op.drop_column("incident_task_id")
