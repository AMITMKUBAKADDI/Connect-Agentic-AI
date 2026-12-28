"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for RVCE Connect AI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core app
    app_name: str = "RVCE Connect AI"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    # Database (Supabase PostgreSQL via Psycopg 3)
    database_url: str = Field(default="", description="SQLAlchemy async URL (postgresql+psycopg://...)")
    database_migration_url: str = Field(default="", description="Direct/session pooler URL for Alembic DDL")
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_echo: bool = False

    # Supabase Auth & Storage (BACKEND ONLY)
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_issuer: str = ""
    supabase_jwt_secret: str = ""  # Optional legacy HS256 fallback only
    supabase_jwks_cache_ttl_seconds: int = 3600
    supabase_docs_bucket: str = "rvce-documents"
    supabase_reports_bucket: str = "rvce-reports"

    # Limits
    max_upload_size_mb: int = 10
    signed_url_ttl_seconds: int = 120
    rate_limit_default: str = "60/minute"

    # Phase 2: Gemini & LangGraph
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    langgraph_strict_msgpack: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_jwt_issuer(self) -> str:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1"
        return ""

    @property
    def jwks_url(self) -> str:
        if not self.supabase_url:
            return ""
        return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_db_configured(self) -> bool:
        return bool(self.database_url and "<project-ref>" not in self.database_url)

    @property
    def is_auth_configured(self) -> bool:
        return bool(self.resolved_jwt_issuer and (self.supabase_url or self.supabase_jwt_secret))

    @field_validator("database_url", "database_migration_url", mode="after")
    @classmethod
    def normalize_psycopg_scheme(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
