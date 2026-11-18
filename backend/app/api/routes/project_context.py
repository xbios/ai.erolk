"""Proje bağlantıları ve not uç noktaları.

Yetkiler: okuma için üyelik yeterli; oluşturma için `member`, düzenleme/silme için
not yazarı veya `admin`/`owner` gerekir.
"""

from fastapi import APIRouter, HTTPException, status
from sqlmodel import Session, select

from app.api.deps import (
    CurrentUser,
    DbSession,
    get_project_for_user,
    project_role,
)
from app.core.security import utcnow
from app.models.project import Project, Role
from app.models.project_context import ProjectLink, ProjectNote
from app.models.user import User
from app.schemas.project_context import (
    ProjectLinkCreate,
    ProjectLinkRead,
    ProjectLinkUpdate,
    ProjectNoteCreate,
    ProjectNoteRead,
    ProjectNoteUpdate,
)
from app.services.activity import log_activity
from app.services.serializers import user_brief

router = APIRouter(prefix="/projects", tags=["project-context"])


def _link_or_404(session: Session, project_id: int, link_id: int) -> ProjectLink:
    link = session.get(ProjectLink, link_id)
    if link is None or link.project_id != project_id:
        raise HTTPException(status_code=404, detail="Bağlantı bulunamadı")
    return link


def _note_or_404(session: Session, project_id: int, note_id: int) -> ProjectNote:
    note = session.get(ProjectNote, note_id)
    if note is None or note.project_id != project_id:
        raise HTTPException(status_code=404, detail="Not bulunamadı")
    return note


def _can_edit_note(session: Session, project: Project, note: ProjectNote, user: User) -> bool:
    return note.author_id == user.id or project_role(session, project, user) in {
        Role.ADMIN,
        Role.OWNER,
    }


def _link_to_read(link: ProjectLink) -> ProjectLinkRead:
    return ProjectLinkRead(
        id=link.id or 0,
        project_id=link.project_id,
        label=link.label,
        url=link.url,
        kind=link.kind,
        created_at=link.created_at,
    )


def _note_to_read(session: Session, note: ProjectNote) -> ProjectNoteRead:
    return ProjectNoteRead(
        id=note.id or 0,
        project_id=note.project_id,
        title=note.title,
        body=note.body,
        author=user_brief(session.get(User, note.author_id)),
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


@router.get("/{project_id}/links", response_model=list[ProjectLinkRead])
def list_links(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[ProjectLinkRead]:
    get_project_for_user(session, project_id, current_user)
    links = session.exec(
        select(ProjectLink)
        .where(ProjectLink.project_id == project_id)
        .order_by(ProjectLink.created_at)
    ).all()
    return [_link_to_read(link) for link in links]


@router.post(
    "/{project_id}/links", response_model=ProjectLinkRead, status_code=status.HTTP_201_CREATED
)
def create_link(
    project_id: int,
    payload: ProjectLinkCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> ProjectLinkRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    link = ProjectLink(
        project_id=project_id,
        label=payload.label,
        url=payload.url,
        kind=payload.kind,
    )
    project.updated_at = utcnow()
    session.add(link)
    session.add(project)
    session.flush()
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="link.created",
        message=f'{current_user.full_name} "{payload.label}" bağlantısını ekledi',
        entity_type="link",
        entity_id=link.id,
    )
    session.commit()
    session.refresh(link)
    return _link_to_read(link)


@router.patch("/{project_id}/links/{link_id}", response_model=ProjectLinkRead)
def update_link(
    project_id: int,
    link_id: int,
    payload: ProjectLinkUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> ProjectLinkRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    link = _link_or_404(session, project_id, link_id)
    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in data.items():
        setattr(link, field, value)
    project.updated_at = utcnow()
    session.add(link)
    session.add(project)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="link.updated",
        message=f'{current_user.full_name} "{link.label}" bağlantısını güncelledi',
        entity_type="link",
        entity_id=link.id,
    )
    session.commit()
    session.refresh(link)
    return _link_to_read(link)


@router.delete("/{project_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    project_id: int, link_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    link = _link_or_404(session, project_id, link_id)
    label = link.label
    project.updated_at = utcnow()
    session.add(project)
    session.delete(link)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="link.deleted",
        message=f'{current_user.full_name} "{label}" bağlantısını kaldırdı',
        entity_type="link",
        entity_id=link_id,
    )
    session.commit()


@router.get("/{project_id}/notes", response_model=list[ProjectNoteRead])
def list_notes(
    project_id: int, current_user: CurrentUser, session: DbSession
) -> list[ProjectNoteRead]:
    get_project_for_user(session, project_id, current_user)
    notes = session.exec(
        select(ProjectNote)
        .where(ProjectNote.project_id == project_id)
        .order_by(ProjectNote.updated_at.desc())
    ).all()
    return [_note_to_read(session, note) for note in notes]


@router.post(
    "/{project_id}/notes", response_model=ProjectNoteRead, status_code=status.HTTP_201_CREATED
)
def create_note(
    project_id: int,
    payload: ProjectNoteCreate,
    current_user: CurrentUser,
    session: DbSession,
) -> ProjectNoteRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    note = ProjectNote(
        project_id=project_id,
        title=payload.title,
        body=payload.body,
        author_id=current_user.id or 0,
    )
    project.updated_at = utcnow()
    session.add(note)
    session.add(project)
    session.flush()
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="note.created",
        message=f'{current_user.full_name} "{payload.title}" notunu ekledi',
        entity_type="note",
        entity_id=note.id,
    )
    session.commit()
    session.refresh(note)
    return _note_to_read(session, note)


@router.patch("/{project_id}/notes/{note_id}", response_model=ProjectNoteRead)
def update_note(
    project_id: int,
    note_id: int,
    payload: ProjectNoteUpdate,
    current_user: CurrentUser,
    session: DbSession,
) -> ProjectNoteRead:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    note = _note_or_404(session, project_id, note_id)
    if not _can_edit_note(session, project, note, current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu notu yalnızca yazarı veya proje yöneticileri düzenleyebilir",
        )

    data = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in data.items():
        setattr(note, field, value)
    note.updated_at = utcnow()
    project.updated_at = utcnow()
    session.add(note)
    session.add(project)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="note.updated",
        message=f'{current_user.full_name} "{note.title}" notunu güncelledi',
        entity_type="note",
        entity_id=note.id,
    )
    session.commit()
    session.refresh(note)
    return _note_to_read(session, note)


@router.delete("/{project_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    project_id: int, note_id: int, current_user: CurrentUser, session: DbSession
) -> None:
    project = get_project_for_user(session, project_id, current_user, Role.MEMBER)
    note = _note_or_404(session, project_id, note_id)
    if not _can_edit_note(session, project, note, current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu notu yalnızca yazarı veya proje yöneticileri silebilir",
        )
    title = note.title
    project.updated_at = utcnow()
    session.add(project)
    session.delete(note)
    log_activity(
        session,
        project_id=project_id,
        actor=current_user,
        action="note.deleted",
        message=f'{current_user.full_name} "{title}" notunu sildi',
        entity_type="note",
        entity_id=note_id,
    )
    session.commit()
