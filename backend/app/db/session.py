"""Veritabanı motoru ve oturum yönetimi."""

from collections.abc import Generator

from sqlmodel import Session, create_engine

from app.core.config import settings
from app.db.upgrade import upgrade_database

connect_args = {"check_same_thread": False} if settings.is_sqlite else {}

engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)


def init_db() -> None:
    """Şemayı Alembic migration'larıyla güncel sürüme getirir (`upgrade head`)."""
    upgrade_database(engine)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
