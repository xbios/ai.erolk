"""API yönlendiricilerini tek noktada toplar."""

from fastapi import APIRouter

from app.api.routes import auth, comments, dashboard, health, projects, services, tasks, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(projects.router)
api_router.include_router(tasks.router)
api_router.include_router(comments.router)
api_router.include_router(services.router)
api_router.include_router(dashboard.router)
