"""Veritabanı şemasını Alembic ile güncel sürüme (`head`) getirir.

Boş veritabanı, Alembic öncesi (`create_all` ile kurulmuş) veritabanı ve Alembic
ile yönetilen veritabanı aynı yoldan geçer: `alembic upgrade head`. Eski
veritabanlarının uyumu başlangıç revizyonunda (`migrations/versions/0001_*`) yapılır.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine

logger = logging.getLogger("aierol.db")

BACKEND_DIR = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"


def alembic_config(connection: Connection | None = None) -> Config:
    """Uygulama içinden kullanılacak Alembic yapılandırması (alembic.ini okunmaz).

    alembic.ini'nin logging ayarları uygulamanın log yapılandırmasını ezmesin diye
    dosya yerine yalnızca `script_location` verilir.
    """
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def head_revision() -> str | None:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def current_revision(connection: Connection) -> str | None:
    return MigrationContext.configure(connection).get_current_revision()


def upgrade_database(engine: Engine) -> None:
    with engine.begin() as connection:
        before = current_revision(connection)
        command.upgrade(alembic_config(connection), "head")
        after = current_revision(connection)
    if before != after:
        logger.info("database schema upgraded: %s -> %s", before or "empty/legacy", after)
