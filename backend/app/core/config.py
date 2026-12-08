from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BASE_DIR.parent
VALID_ENVIRONMENTS = ("development", "production")


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional root .env file."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BASE_DIR / ".env")),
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
    aerovana_sqlite_path: Optional[str] = Field(
        default=None, alias="AEROVANA_SQLITE_PATH"
    )
    aerovana_datasets_dir: str = Field(
        default="data/datasets", alias="AEROVANA_DATASETS_DIR"
    )

    @field_validator("aerovana_env")
    @classmethod
    def _validate_aerovana_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in VALID_ENVIRONMENTS:
            raise ValueError(
                f"Invalid AEROVANA_ENV={value!r}. Expected one of: {', '.join(VALID_ENVIRONMENTS)}."
            )
        return normalized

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
    aerovana_gemini_nlp_model: str = Field(
        default="gemini-2.5-flash", alias="AEROVANA_GEMINI_NLP_MODEL"
    )
    aerovana_gemini_vision_model: str = Field(
        default="gemini-3.5-flash-lite", alias="AEROVANA_GEMINI_VISION_MODEL"
    )

    groq_api_key: Optional[str] = Field(default=None, alias="GROQ_API_KEY")
    groq_vision_model: str = Field(
        default="qwen/qwen3.8-27b", alias="GROQ_VISION_MODEL"
    )

    openrouter_api_key: Optional[str] = Field(default=None, alias="OPENROUTER_API_KEY")
    openrouter_vision_model: str = Field(
        default="google/gemma-4-31b-it:free", alias="OPENROUTER_VISION_MODEL"
    )
    aerovana_free_only_evaluation: bool = Field(
        default=True, alias="AEROVANA_FREE_ONLY_EVALUATION"
    )

    cloudflare_account_id: Optional[str] = Field(
        default=None, alias="CLOUDFLARE_ACCOUNT_ID"
    )
    cloudflare_api_token: Optional[str] = Field(
        default=None, alias="CLOUDFLARE_API_TOKEN"
    )
    cloudflare_flux_model: str = Field(
        default="@cf/black-forest-labs/flux-2-klein-4b",
        alias="CLOUDFLARE_FLUX_MODEL",
    )
    cloudflare_timeout_seconds: float = Field(
        default=120.0, alias="CLOUDFLARE_TIMEOUT_SECONDS"
    )

    agnes_api_key: Optional[str] = Field(default=None, alias="AGNES_API_KEY")
    agnes_image_model: str = Field(
        default="agnes-image-2.5-flash", alias="AGNES_IMAGE_MODEL"
    )
    agnes_timeout_seconds: float = Field(
        default=180.0, alias="AGNES_TIMEOUT_SECONDS"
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

    @property
    def datasets_dir(self) -> Path:
        return self.resolve_path(self.aerovana_datasets_dir)

    @property
    def is_production(self) -> bool:
        return self.aerovana_env == "production"

    @property
    def is_development(self) -> bool:
        return self.aerovana_env == "development"

    @property
    def database_backend(self) -> Literal["sqlite", "postgres"]:
        return "postgres" if self.is_production else "sqlite"

    @property
    def storage_backend(self) -> Literal["local", "supabase"]:
        return "supabase" if self.is_production else "local"

    @property
    def sqlite_path(self) -> Path:
        if self.aerovana_sqlite_path and self.aerovana_sqlite_path.strip():
            return self.resolve_path(self.aerovana_sqlite_path.strip())
        return self.data_dir / "aerovana.sqlite3"

    def validate_production_settings(self) -> None:
        """Ensure all required PostgreSQL and Supabase Storage settings are present in production."""
        if not self.is_production:
            return
        missing: list[str] = []
        if not self.database_url or not self.database_url.strip():
            missing.append("DATABASE_URL")
        if not self.supabase_url or not self.supabase_url.strip():
            missing.append("SUPABASE_URL")
        if not self.supabase_service_role_key or not self.supabase_service_role_key.strip():
            missing.append("SUPABASE_SERVICE_ROLE_KEY")
        if not self.supabase_storage_bucket or not self.supabase_storage_bucket.strip():
            missing.append("SUPABASE_STORAGE_BUCKET")
        if missing:
            raise RuntimeError(
                "AEROVANA_ENV=production requires the following environment variables: "
                + ", ".join(missing)
            )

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
            origin.strip().rstrip("/")
            for origin in self.aerovana_cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
