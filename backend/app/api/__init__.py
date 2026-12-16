"""API yönlendiricilerini tek noktada toplar."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    comments,
    dashboard,
    decisions,
    health,
    notifications,
    planning,
    project_context,
    projects,
    services,
    tasks,
    telegram,
    tracking,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(projects.router)
api_router.include_router(project_context.router)
api_router.include_router(planning.router)
api_router.include_router(decisions.router)
api_router.include_router(tasks.router)
api_router.include_router(tracking.router)
api_router.include_router(comments.router)
api_router.include_router(services.router)
api_router.include_router(notifications.router)
api_router.include_router(telegram.router)
api_router.include_router(dashboard.router)
