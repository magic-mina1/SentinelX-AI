"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration aligned with .env.example."""

    # Settings precedence: process env > root .env > apps/api/.env > current dir .env.
    # Use lru_cache on get_settings(); any .env edit requires a backend restart.
    _repo_root = Path(__file__).resolve().parents[4]
    model_config = SettingsConfigDict(
        env_file=(
            _repo_root / ".env",
            _repo_root / "apps" / "api" / ".env",
            Path(".env"),
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "SentinelX AI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    seed_demo_users: bool = True
    enable_docs_in_prod: bool = False
    trusted_proxy_enabled: bool = False
    trusted_proxy_ips: str = ""

    # Rate limiting
    rate_limit_enabled: bool = True
    api_rate_limit_requests: int = Field(default=300, ge=1)
    api_rate_limit_window_seconds: int = Field(default=60, ge=1)
    login_rate_limit_attempts: int = Field(default=5, ge=1)
    login_rate_limit_window_seconds: int = Field(default=300, ge=1)
    search_rate_limit_requests: int = Field(default=60, ge=1)
    search_rate_limit_window_seconds: int = Field(default=60, ge=1)

    # Authentication & Security
    jwt_secret_key: str = "dev-secret-key-change-in-production-32b"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    # "scrypt" (default) or "argon2" when argon2-cffi is installed.
    password_hash_scheme: str = "scrypt"
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: SecretStr | None = None
    bootstrap_admin_name: str = "SentinelX Administrator"

    # Database (defaults to local SQLite async for dev/test when Neon URL is unset)
    database_url: str = "sqlite+aiosqlite:///./sentinelx_dev.db"
    database_migration_url: str = ""
    database_pool_size: int = 10
    database_max_overflow: int = 20

    # Wazuh Integration
    wazuh_ingest_api_key: str = "dev-wazuh-api-key"

    # Optional import path for a trusted AgentRegistry factory.
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr | None = None
    llm_fallback_model: str = ""
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_retry_backoff_seconds: float = Field(default=0.5, ge=0, le=60)
    llm_retry_max_backoff_seconds: float = Field(default=8.0, ge=0, le=300)
    # Optional attribution headers, sent only when the base URL is OpenRouter.
    llm_http_referer: str = ""
    llm_x_title: str = ""
    # Optional NVIDIA NIM API key (used when LLM_PROVIDER=nvidia).
    nvidia_api_key: SecretStr | None = None
    # JarvisAI OpenAI-compatible backup provider.
    jarvisai_api_key: SecretStr | None = None
    jarvisai_base_url: str = "https://jarvisai.to/v1"
    jarvisai_model: str = "gpt-6.1-sol"
    jarvisai_fallback_model: str = "gpt-6-astra"

    # Anthropic four-agent MAS (Phase 6). Never log or expose the API key.
    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-sonnet-4-5"
    anthropic_version: str = "2023-06-01"
    anthropic_timeout_seconds: float = Field(default=60, gt=0)
    anthropic_max_retries: int = Field(default=2, ge=0, le=5)
    anthropic_retry_backoff_seconds: float = Field(default=0.5, ge=0, le=60)
    anthropic_max_tokens: int = Field(default=2048, ge=256, le=8192)
    # Log Analyst triage cache & alert-burst compression (deterministic, offline).
    # The cache is bounded and short-lived; disable it to always call the LLM.
    log_analyst_cache_enabled: bool = True
    log_analyst_cache_ttl_seconds: int = Field(default=600, ge=1)
    log_analyst_cache_max_entries: int = Field(default=256, ge=1)
    log_analyst_burst_threshold: int = Field(default=3, ge=1)
    investigation_agent_registry: str = ""
    investigation_checkpoint_path: str = "./sentinelx_checkpoints.db"
    # Dev-only escape hatch: when True and no LLM is configured, the
    # investigation pipeline and /assistant/chat may return the deterministic
    # fallback (marked honestly). Defaults to False (fail closed with 503).
    enable_dev_fallback: bool = False

    # Correlation defaults
    correlation_window_minutes: int = 30

    # n8n Automation
    n8n_webhook_base_url: str = ""
    n8n_webhook_secret: str = "dev-n8n-webhook-secret"
    n8n_timeout_seconds: int = 15

    @model_validator(mode="after")
    def validate_deployed_settings(self) -> "Settings":
        if self.app_env.casefold() in {"development", "local", "test"}:
            return self

        secrets = {
            "JWT_SECRET_KEY": self.jwt_secret_key,
            "WAZUH_INGEST_API_KEY": self.wazuh_ingest_api_key,
        }
        if self.n8n_webhook_base_url:
            secrets["N8N_WEBHOOK_SECRET"] = self.n8n_webhook_secret
            if not self.n8n_webhook_base_url.startswith("https://"):
                raise ValueError("N8N_WEBHOOK_BASE_URL must use HTTPS")
        for name, secret in secrets.items():
            if len(secret.strip()) < 32 or secret.startswith(("dev-", "replace-with-")):
                raise ValueError(f"{name} must use a dedicated secret of at least 32 characters")
        if self.database_url.strip().casefold().startswith("sqlite"):
            raise ValueError(
                "DATABASE_URL must be PostgreSQL outside development/local/test (SQLite loses data and checkpoints on restart)"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
