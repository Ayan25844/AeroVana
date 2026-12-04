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
    aerovana_db_path: str = Field(
        default="data/database/aerovana.db", alias="AEROVANA_DB_PATH"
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

    @property
    def db_path(self) -> Path:
        return self.resolve_path(self.aerovana_db_path)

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
