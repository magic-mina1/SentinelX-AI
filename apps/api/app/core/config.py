"""Application settings loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration aligned with .env.example."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "SentinelX AI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    # Authentication & Security
    jwt_secret_key: str = "dev-secret-key-change-in-production-32b"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    # Database (defaults to local SQLite async for dev/test when Neon URL is unset)
    database_url: str = "sqlite+aiosqlite:///./sentinelx_dev.db"
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Wazuh Integration
    wazuh_ingest_api_key: str = "dev-wazuh-api-key"

    # Correlation defaults
    correlation_window_minutes: int = 30

    # n8n Automation
    n8n_webhook_base_url: str = ""
    n8n_webhook_secret: str = "dev-n8n-webhook-secret"
    n8n_timeout_seconds: int = 15

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
