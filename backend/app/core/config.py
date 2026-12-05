from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    aerovana_env: str = Field(default="development", alias="AEROVANA_ENV")
    aerovana_version: str = Field(default="0.1.0", alias="AEROVANA_VERSION")
    aerovana_host: str = Field(default="0.0.0.0", alias="AEROVANA_HOST")
    aerovana_port: int = Field(default=8000, alias="AEROVANA_PORT")
    aerovana_public_base_url: str = Field(
        default="http://localhost:8000", alias="AEROVANA_PUBLIC_BASE_URL"
    )

    aerovana_data_dir: str = Field(default="data", alias="AEROVANA_DATA_DIR")
    aerovana_generated_dir: str = Field(
        default="data/generated", alias="AEROVANA_GENERATED_DIR"
    )

    database_url: Optional[str] = Field(default=None, alias="DATABASE_URL")
    test_database_url: Optional[str] = Field(default=None, alias="TEST_DATABASE_URL")
    database_ssl_mode: Optional[str] = Field(default=None, alias="DATABASE_SSL_MODE")
    database_use_pool: bool = Field(default=True, alias="DATABASE_USE_POOL")
    database_pool_min_size: int = Field(default=1, alias="DATABASE_POOL_MIN_SIZE")
    database_pool_max_size: int = Field(default=10, alias="DATABASE_POOL_MAX_SIZE")
    database_pool_timeout: float = Field(default=30.0, alias="DATABASE_POOL_TIMEOUT")
    database_prepare_threshold: Optional[int] = Field(
        default=None, alias="DATABASE_PREPARE_THRESHOLD"
    )

    supabase_url: Optional[str] = Field(default=None, alias="SUPABASE_URL")
    supabase_service_role_key: Optional[str] = Field(
        default=None, alias="SUPABASE_SERVICE_ROLE_KEY"
    )
    supabase_storage_bucket: str = Field(
        default="aerovana-scenes", alias="SUPABASE_STORAGE_BUCKET"
    )

    aerovana_cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="AEROVANA_CORS_ORIGINS",
    )

    gemini_api_key: Optional[str] = Field(default=None, alias="GEMINI_API_KEY")
    aerovana_gemini_model: str = Field(
        default="gemini-2.5-flash", alias="AEROVANA_GEMINI_MODEL"
    )

    image_width: int = 1024
    image_height: int = 768

    def resolve_path(self, raw_path: str) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path
        return BASE_DIR / path

    @property
    def data_dir(self) -> Path:
        return self.resolve_path(self.aerovana_data_dir)

    @property
    def generated_dir(self) -> Path:
        return self.resolve_path(self.aerovana_generated_dir)

    def resolved_database_url(self, *, use_test: bool = False) -> str:
        """Return the configured PostgreSQL connection URL from environment variables."""
        url = (self.test_database_url if use_test and self.test_database_url else self.database_url)
        if not url or not url.strip():
            var_name = "TEST_DATABASE_URL or DATABASE_URL" if use_test else "DATABASE_URL"
            raise RuntimeError(
                f"{var_name} is not set. Configure a PostgreSQL connection string in your environment or .env file."
            )
        return url.strip()

    def resolved_supabase_url(self) -> str:
        """Return the configured Supabase project root URL without /rest/v1 or trailing slash."""
        if not self.supabase_url or not self.supabase_url.strip():
            raise RuntimeError(
                "SUPABASE_URL is not set. Configure your Supabase project URL in the backend environment."
            )
        url = self.supabase_url.strip().rstrip("/")
        for suffix in ("/rest/v1", "/storage/v1"):
            if url.endswith(suffix):
                url = url[: -len(suffix)]
        return url.rstrip("/")

    def resolved_supabase_service_role_key(self) -> str:
        """Return the backend-only Supabase service-role key."""
        if not self.supabase_service_role_key or not self.supabase_service_role_key.strip():
            raise RuntimeError(
                "SUPABASE_SERVICE_ROLE_KEY is not set. Configure it in the backend environment."
            )
        return self.supabase_service_role_key.strip()

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.aerovana_cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
