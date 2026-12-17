"""Görev numarası ve pano sırası yardımcıları (route'lar ve izleme ortak kullanır)."""

from sqlalchemy import func
from sqlmodel import Session, select

from app.models.project import Project
from app.models.task import Task, TaskStatus


def next_task_position(session: Session, project_id: int, task_status: TaskStatus) -> int:
    """Kolonun sonundaki konum."""
    current = session.exec(
        select(func.max(Task.position)).where(
            Task.project_id == project_id, Task.status == task_status
        )
    ).one()
    return 0 if current is None else current + 1


def next_task_number(session: Session, project: Project) -> int:
    """Proje görev sayacını ilerletir; silinmiş numaralar tekrar verilmez."""
    current = session.exec(select(func.max(Task.number)).where(Task.project_id == project.id)).one()
    number = max(project.last_task_number, current or 0) + 1
    project.last_task_number = number
    session.add(project)
    return number
