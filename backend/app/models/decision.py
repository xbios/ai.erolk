"""Mimari karar kayıtları (ADR).

Her proje kendi kararlarını sıra numarasıyla (ADR-001, ADR-002, ...) tutar.
Kararlar silinmek yerine kullanımdan kaldırılır veya yeni bir kararla
değiştirilir (`superseded_by_id`), böylece kararın geçmişi okunabilir kalır.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from app.core.security import utcnow


class DecisionStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DEPRECATED = "deprecated"
    SUPERSEDED = "superseded"


class Decision(SQLModel, table=True):
    __tablename__ = "decision"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_decision_number"),)

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    number: int
    title: str = Field(max_length=160)
    status: DecisionStatus = Field(default=DecisionStatus.PROPOSED)
    context: str = Field(default="", max_length=10000)
    decision: str = Field(default="", max_length=10000)
    consequences: str = Field(default="", max_length=10000)
    superseded_by_id: int | None = Field(default=None, foreign_key="decision.id")
    author_id: int = Field(foreign_key="user.id", index=True)
    decided_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


def decision_code(number: int) -> str:
    """Kullanıcıya gösterilen kısa kod: 7 -> `ADR-007`."""
    return f"ADR-{number:03d}"
