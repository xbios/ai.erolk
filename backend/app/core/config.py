"""Uygulama yapılandırması — ortam değişkenleri ve .env dosyasından okunur."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "DevTrack API"
    environment: str = "development"
    api_prefix: str = "/api"

    secret_key: str = "devtrack-dev-secret-change-me-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 12

    database_url: str = "sqlite:///./devtrack.db"

    # Virgülle ayrılmış liste: "http://localhost:3000,http://127.0.0.1:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    seed_demo_data: bool = True
    monitoring_enabled: bool = True
    monitoring_tick_seconds: int = 30
    monitoring_timeout_seconds: float = 10.0

    # Dosya ekleri
    upload_dir: str = "uploads"
    upload_max_size_mb: int = 25

    # Telegram botu: token boşsa bot devre dışıdır (BotFather'dan alınır).
    telegram_bot_token: str = ""
    telegram_poll_timeout_seconds: int = 25
    telegram_delivery_seconds: int = 5
    telegram_link_code_minutes: int = 10

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
