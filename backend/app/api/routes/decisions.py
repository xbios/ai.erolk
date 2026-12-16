"""Mimari karar kaydı (ADR) uç noktaları.

Yetkiler: okuma için üyelik yeterli; oluşturma ve düzenleme için `member`,
silme için kararın yazarı veya `admin`/`owner` gerekir.

Durum kuralları:
- Yeni karar `proposed` ya da `accepted` başlar.
- `superseded` durumu yalnızca yerine geçen kabul edilmiş bir kararla birlikte
  kurulur (`superseded_by_id` veya yeni kararda `supersedes_id`).
- Karar `accepted`/`rejected` olduğunda `decided_at` işlenir; `proposed`'a
  dönünce temizlenir.
- Başka bir kararın yerine geçmiş karar silinemez (geçmiş kopmasın diye).
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func
from sqlmodel import Session, select

from app.api.deps import CurrentUser, DbSession, get_project_for_user, project_role
from app.core.security import utcnow
from app.models.decision import Decision, DecisionStatus, decision_code
from app.models.notification import NotificationType
from app.models.project import Project, Role
from app.models.user import User
from app.schemas.decision import DecisionCreate, DecisionRead, DecisionUpdate
from app.services.activity import log_activity
from app.services.notifications import notify, project_members
from app.services.serializers import decision_to_read

router = APIRouter(prefix="/projects", tags=["decisions"])

STATUS_LABELS: dict[DecisionStatus, str] = {
    DecisionStatus.PROPOSED: "önerildi",
    DecisionStatus.ACCEPTED: "kabul edildi",
    DecisionStatus.REJECTED: "reddedildi",
    DecisionStatus.DEPRECATED: "kullanımdan kaldırıldı",
    DecisionStatus.SUPERSEDED: "yerine yenisi geçti",
}
DECIDED_STATUSES = {DecisionStatus.ACCEPTED, DecisionStatus.REJECTED}


def _decision_or_404(session: Session, project_id: int, decision_id: int) -> Decision:
    decision = session.get(Decision, decision_id)
    if decision is None or decision.project_id != project_id:
        raise HTTPException(status_code=404, detail="Karar bulunamadı")
    return decision


def _replacement_or_400(
    session: Session, project_id: int, replacement_id: int, *, exclude_id: int | None = None
) -> Decision:
    """Yerine geçecek kararı doğrular: aynı proje, farklı kayıt, kabul edilmiş."""
    if exclude_id is not None and replacement_id == exclude_id:
        raise HTTPException(status_code=400, detail="Karar kendi yerine geçemez")
    replacement = session.get(Decision, replacement_id)
    if replacement is None or replacement.project_id != project_id:
        raise HTTPException(status_code=400, detail="Yerine geçen karar bu projede bulunamadı")
    if replacement.status != DecisionStatus.ACCEPTED:
        raise HTTPException(
            status_code=400, detail="Yalnızca kabul edilmiş bir karar başkasının yerine geçebilir"
        )
    return replacement


def _next_number(session: Session, project: Project) -> int:
    """Proje sayacını ilerletir; silinmiş numaralar tekrar verilmez."""
    current = session.exec(
        select(func.max(Decision.number)).where(Decision.project_id == project.id)
    ).one()
    number = max(project.last_decision_number, current or 0) + 1
    project.last_decision_number = number
    return number


def _apply_decided_at(decision: Decision) -> None:
    if decision.status in DECIDED_STATUSES and decision.decided_at is None:
        decision.decided_at = utcnow()
    elif decision.status == DecisionStatus.PROPOSED:
        decision.decided_at = None


def _notify_accepted(session: Session, project: Project, decision: Decision, actor: User) -> None:
    message = (
        f'{actor.full_name} {decision_code(decision.number)} "{decision.title}" kararını kabul etti'
    )
    for member in project_members(session, project):
        notify(
            session,
            user_id=member.id,
            actor=actor,
            project_id=project.id or 0,
            task_id=None,
            notification_type=NotificationType.DECISION,
            message=message,
        )


@router.get("/{project_id}/decisions", response_model=list[DecisionRead])
def list_decisions(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[DecisionRead]:
    get_project_for_user(session, project_id, current_user)
    decisions = session.exec(
        select(Decision).where(Decision.project_id == project_id).order_by(Decision.number.desc())  # type: ignore[attr-defined]
    ).all()
    return [decision_to_read(session, decision) for decision in decisions]


@router.get("/{project_id}/decisions/{decision_id}", response_model=DecisionRead)
def get_decision(
    project_id: int, decision_id: int, current_user: CurrentUser, session: DbSession
) -> DecisionRead:
    get_project_for_user(session, project_id, current_user)
    return decision_to_read(session, _decision_or_404(session, project_id, decision_id))


@router.post(
    "/{project_id}/decisions", response_model=DecisionRead, status_code=status.HTTP_201_CREATED
)
def create_decision(
    project_id: int,
    payload: DecisionCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> DecisionRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)

    superseded: Decision | None = None
    if payload.supersedes_id is not None:
        if payload.status != DecisionStatus.ACCEPTED:
            raise HTTPException(
                status_code=400,
                detail="Başka bir kararın yerine geçen karar 'kabul edildi' olarak kaydedilmeli",
            )
        superseded = _decision_or_404(session, project_id, payload.supersedes_id)
        if superseded.status == DecisionStatus.SUPERSEDED:
            raise HTTPException(
                status_code=400, detail="Bu kararın yerine zaten başka bir karar geçmiş"
            )

    decision = Decision(
        project_id=project_id,
        number=_next_number(session, project),
        title=payload.title,
        status=payload.status,
        context=payload.context.strip(),
        decision=payload.decision.strip(),
        consequences=payload.consequences.strip(),
        author_id=current_user.id or 0,
    )
    _apply_decided_at(decision)
    project.updated_at = utcnow()
    session.add(decision)
    session.add(project)
    session.flush()

    code = decision_code(decision.number)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="decision.created",
        message=f'{current_user.full_name} {code} "{decision.title}" kararını kaydetti',
        entity_type="decision",
        entity_id=decision.id,
    )

    if superseded is not None:
        superseded.status = DecisionStatus.SUPERSEDED
        superseded.superseded_by_id = decision.id
        superseded.updated_at = utcnow()
        session.add(superseded)
        log_activity(
            session,
            project_id=project_id,
            actor=current_user,
            action="decision.superseded",
            message=(
                f"{current_user.full_name} {decision_code(superseded.number)} kararının "
                f"yerine {code} kararını geçirdi"
            ),
            entity_type="decision",
            entity_id=superseded.id,
        )

    if decision.status == DecisionStatus.ACCEPTED:
        _notify_accepted(session, project, decision, current_user)

    session.commit()
    session.refresh(decision)
    return decision_to_read(session, decision)


@router.patch("/{project_id}/decisions/{decision_id}", response_model=DecisionRead)
def update_decision(
    project_id: int,
    decision_id: int,
    payload: DecisionUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> DecisionRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    decision = _decision_or_404(session, project_id, decision_id)
    data = payload.model_dump(exclude_unset=True)
    previous_status = decision.status

    if "status" in data and data["status"] is None:
        raise HTTPException(status_code=400, detail="Karar durumu boş olamaz")
    if "title" in data and data["title"] is None:
        raise HTTPException(status_code=400, detail="Karar başlığı boş olamaz")

    new_status: DecisionStatus = data.pop("status", decision.status)
    superseded_by_id = decision.superseded_by_id
    if "superseded_by_id" in data:
        superseded_by_id = data.pop("superseded_by_id")
        if superseded_by_id is not None:
            _replacement_or_400(session, project_id, superseded_by_id, exclude_id=decision.id)
            if "status" in payload.model_fields_set and new_status != DecisionStatus.SUPERSEDED:
                raise HTTPException(
                    status_code=400,
                    detail="Yerine geçen karar seçildiğinde durum 'superseded' olmalı",
                )
            new_status = DecisionStatus.SUPERSEDED

    if new_status == DecisionStatus.SUPERSEDED and superseded_by_id is None:
        raise HTTPException(status_code=400, detail="Yerine geçen kararı seçin")
    if new_status != DecisionStatus.SUPERSEDED:
        superseded_by_id = None

    for field, value in data.items():
        if field in {"context", "decision", "consequences"} and isinstance(value, str):
            value = value.strip()
        setattr(decision, field, value)
    decision.status = new_status
    decision.superseded_by_id = superseded_by_id
    _apply_decided_at(decision)
    decision.updated_at = utcnow()
    project.updated_at = utcnow()
    session.add(decision)
    session.add(project)

    code = decision_code(decision.number)
    if new_status != previous_status:
        action = "decision.status_changed"
        message = (
            f'{current_user.full_name} {code} "{decision.title}" kararını '
            f"'{STATUS_LABELS[new_status]}' olarak işaretledi"
        )
    else:
        action = "decision.updated"
        message = f'{current_user.full_name} {code} "{decision.title}" kararını güncelledi'
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action=action,
        message=message,
        entity_type="decision",
        entity_id=decision.id,
    )

    if new_status == DecisionStatus.ACCEPTED and previous_status != DecisionStatus.ACCEPTED:
        _notify_accepted(session, project, decision, current_user)

    session.commit()
    session.refresh(decision)
    return decision_to_read(session, decision)


@router.delete("/{project_id}/decisions/{decision_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_decision(
    project_id: int, decision_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    decision = _decision_or_404(session, project_id, decision_id)
    is_manager = project_role(session, project, current_user) in {Role.ADMIN, Role.OWNER}
    if decision.author_id != current_user.id and not is_manager:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu kararı yalnızca yazarı veya proje yöneticileri silebilir",
        )

    replaced = session.exec(
        select(Decision.id).where(Decision.superseded_by_id == decision_id)
    ).first()
    if replaced is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Bu karar başka bir kararın yerine geçmiş; geçmişin kopmaması için silinemez. "
                "Bunun yerine kullanımdan kaldırın."
            ),
        )

    code = decision_code(decision.number)
    title = decision.title
    project.updated_at = utcnow()
    session.add(project)
    session.delete(decision)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="decision.deleted",
        message=f'{current_user.full_name} {code} "{title}" kararını sildi',
        entity_type="decision",
        entity_id=decision_id,
    )
    session.commit()
