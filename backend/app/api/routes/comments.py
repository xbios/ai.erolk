"""Görev yorumları."""

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import (
    CurrentUser,
    DbSession,
    get_task_for_user,
    project_role,
)
from app.core.security import utcnow
from app.models.comment import Comment
from app.models.project import ROLE_LEVEL, Role
from app.schemas.comment import CommentCreate, CommentRead
from app.services.activity import log_activity
from app.services.serializers import comment_to_read

router = APIRouter(tags=["comments"])


@router.get("/tasks/{task_id}/comments", response_model=list[CommentRead])
def list_comments(task_id: int, current_user: CurrentUser, session: DbSession) -> list[CommentRead]:
    get_task_for_user(session, task_id, current_user)
    comments = session.exec(
        select(Comment).where(Comment.task_id == task_id).order_by(Comment.created_at)
    ).all()
    return [comment_to_read(session, comment) for comment in comments]


@router.post(
    "/tasks/{task_id}/comments", response_model=CommentRead, status_code=status.HTTP_201_CREATED
)
def create_comment(
    task_id: int, payload: CommentCreate, current_user: CurrentUser, session: DbSession
) -> CommentRead:
    task, _ = get_task_for_user(session, task_id, current_user, Role.MEMBER)

    comment = Comment(task_id=task_id, author_id=current_user.id or 0, body=payload.body.strip())
    session.add(comment)

    task.updated_at = utcnow()
    session.add(task)
    log_activity(
        session,
        project_id=task.project_id,
        actor=current_user,
        action="comment.created",
        message=f'{current_user.full_name} "{task.title}" görevine yorum yaptı',
        entity_type="task",
        entity_id=task.id,
    )
    session.commit()
    session.refresh(comment)
    return comment_to_read(session, comment)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(comment_id: int, current_user: CurrentUser, session: DbSession) -> None:
    comment = session.get(Comment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail="Yorum bulunamadı")

    task, project = get_task_for_user(session, comment.task_id, current_user)
    role = project_role(session, project, current_user)
    is_admin = role is not None and ROLE_LEVEL[role] >= ROLE_LEVEL[Role.ADMIN]
    if comment.author_id != current_user.id and not is_admin:
        raise HTTPException(status_code=403, detail="Yalnızca yorum sahibi veya yönetici silebilir")

    session.delete(comment)
    session.commit()
