"""Olay gorevi: proje ayari, kesinti baslangici ve gorev-servis bagi.

Servis düşünce açılan olay görevleri için (bkz. app/services/incidents.py):
- project.incident_tasks_enabled: varsayılan açık; mevcut projeler de açık başlar.
- monitoredservice.down_since: süren kesintinin ilk başarısız kontrolü.
- task.incident_service_id: olay görevinin servisi; servis silinince NULL olur.

Revizyon: 0003
Önceki: 0002
Oluşturulma: 2026-12-18 01:10:47.859472
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK_NAME = "fk_task_incident_service_id_monitoredservice"


def upgrade() -> None:
    with op.batch_alter_table("monitoredservice", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("down_since", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True)
        )

    with op.batch_alter_table("project", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "incident_tasks_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
            )
        )

    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("incident_service_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_task_incident_service_id"), ["incident_service_id"], unique=False
        )
        batch_op.create_foreign_key(
            FK_NAME, "monitoredservice", ["incident_service_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_task_incident_service_id"))
        batch_op.drop_column("incident_service_id")

    with op.batch_alter_table("project", schema=None) as batch_op:
        batch_op.drop_column("incident_tasks_enabled")

    with op.batch_alter_table("monitoredservice", schema=None) as batch_op:
        batch_op.drop_column("down_since")
