"""Veritabanı motoru ve oturum yönetimi."""

from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings
from app.db.migrations import ensure_legacy_columns

connect_args = {"check_same_thread": False} if settings.is_sqlite else {}

engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)


def init_db() -> None:
    """Şemayı oluşturur. Faz 2'de yerini Alembic migration'larına bırakacak."""
    import app.models  # noqa: F401  (modellerin metadata'ya kaydolması için)

    SQLModel.metadata.create_all(engine)
    ensure_legacy_columns(engine)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
