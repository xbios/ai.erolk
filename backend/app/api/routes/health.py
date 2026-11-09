"""Sağlık kontrolü uç noktası."""

from fastapi import APIRouter

from app.core.config import settings
from app.core.security import utcnow

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
        "version": "0.1.0",
        "time": utcnow().isoformat(),
    }
