"""DevTrack API — uygulama giriş noktası."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.config import settings
from app.db.seed import seed_demo_data
from app.db.session import init_db
from app.services.monitoring import monitoring_loop
from app.telegram.runtime import telegram_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("devtrack")
# httpx her istegin URL'sini INFO seviyesinde yazar; Telegram URL'leri bot token'i icerir.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    if settings.seed_demo_data:
        seed_demo_data()

    stop_event = asyncio.Event()
    background: list[asyncio.Task[None]] = []
    if settings.monitoring_enabled:
        background.append(asyncio.create_task(monitoring_loop(stop_event)))
    if settings.telegram_enabled:
        background.append(asyncio.create_task(telegram_loop(stop_event)))

    logger.info("%s ready - environment: %s", settings.app_name, settings.environment)
    try:
        yield
    finally:
        stop_event.set()
        for task in background:
            try:
                await asyncio.wait_for(task, timeout=5)
            except TimeoutError:
                task.cancel()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Proje takip, geliştirme ve izleme platformu API'si.",
    lifespan=lifespan,
    openapi_url=f"{settings.api_prefix}/openapi.json",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "docs": f"{settings.api_prefix}/docs",
    }
