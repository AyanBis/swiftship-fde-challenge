"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """Raised when required application configuration is missing or invalid."""


class Settings(BaseSettings):
    """Centralized settings for the SWIFTSHIP backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="SWIFTSHIP", alias="APP_NAME")
    app_env: Literal["development", "staging", "production", "test"] = Field(
        default="development", alias="APP_ENV"
    )
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    debug: bool = Field(default=False, alias="DEBUG")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")

    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="CORS_ORIGINS",
    )

    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    direct_database_url: str | None = Field(default=None, alias="DIRECT_DATABASE_URL")

    db_pool_mode: Literal["serverless", "pooled"] = Field(
        default="serverless", alias="DB_POOL_MODE"
    )
    db_pool_size: int = Field(default=5, ge=1, le=20, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=2, ge=0, le=10, alias="DB_MAX_OVERFLOW")
    db_pool_timeout: int = Field(default=10, ge=1, le=60, alias="DB_POOL_TIMEOUT")

    require_db_on_startup: bool = Field(default=False, alias="REQUIRE_DB_ON_STARTUP")
    blob_read_write_token: str | None = Field(default=None, alias="BLOB_READ_WRITE_TOKEN")
    admin_api_key: str | None = Field(default=None, alias="ADMIN_API_KEY")
    trust_proxy_headers: bool = Field(default=False, alias="TRUST_PROXY_HEADERS")
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")

    @field_validator("database_url", "direct_database_url", "blob_read_write_token", "admin_api_key", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_vercel(self) -> bool:
        import os

        return bool(os.getenv("VERCEL"))

    def effective_database_url(self) -> str:
        """Return normalized SQLAlchemy psycopg URL or raise ConfigurationError."""
        if not self.database_url:
            raise ConfigurationError(
                "Missing required environment variable: DATABASE_URL. "
                "Set DATABASE_URL in backend/.env (see backend/.env.example) to your "
                "Supabase PostgreSQL transaction-pooler connection string."
            )
        return _normalize_postgres_url(self.database_url)

    def effective_direct_database_url(self) -> str:
        """Return normalized direct URL for migrations, falling back to DATABASE_URL."""
        raw_url = self.direct_database_url or self.database_url
        if not raw_url:
            raise ConfigurationError(
                "Missing required environment variables: DIRECT_DATABASE_URL / DATABASE_URL. "
                "Set DIRECT_DATABASE_URL (port 5432) or DATABASE_URL in backend/.env "
                "before running Alembic migrations."
            )
        return _normalize_postgres_url(raw_url)

    def validate_startup(self) -> None:
        """Fail fast with an actionable message if required startup config is missing."""
        missing: list[str] = []
        if self.require_db_on_startup and not self.database_url:
            missing.append("DATABASE_URL")
        if self.app_env == "production" and not self.admin_api_key:
            missing.append("ADMIN_API_KEY")
        if missing:
            raise ConfigurationError(
                f"Startup blocked. Missing required environment variables: {', '.join(missing)}. "
                "Copy backend/.env.example to backend/.env and configure valid values."
            )
        if self.app_env == "production" and "*" in self.cors_origin_list:
            raise ConfigurationError(
                "Startup blocked. Wildcard '*' CORS origin is not permitted in production."
            )


def _normalize_postgres_url(url: str) -> str:
    """Ensure PostgreSQL URLs use the psycopg v3 SQLAlchemy dialect."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
