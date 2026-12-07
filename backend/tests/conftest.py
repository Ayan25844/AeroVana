from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.core.database import close_pools
from app.core.migrations import apply_sqlite_migrations


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate environment, SQLite database, and generated images per test.

    Explicitly clears production PostgreSQL, Supabase, and Gemini credentials so
    tests can never connect to production services.
    """
    data_dir = tmp_path / "data"
    gen_dir = data_dir / "generated"
    sqlite_path = data_dir / "aerovana.sqlite3"

    monkeypatch.setenv("AEROVANA_ENV", "development")
    monkeypatch.setenv("AEROVANA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("AEROVANA_GENERATED_DIR", str(gen_dir))
    monkeypatch.setenv("AEROVANA_SQLITE_PATH", str(sqlite_path))
    monkeypatch.setenv("AEROVANA_PUBLIC_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "aerovana-scenes")

    for secret_var in (
        "DATABASE_URL",
        "TEST_DATABASE_URL",
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "AGNES_API_KEY",
        "CLOUDFLARE_ACCOUNT_ID",
        "CLOUDFLARE_API_TOKEN",
    ):
        monkeypatch.setenv(secret_var, "")

    get_settings.cache_clear()
    yield
    close_pools()
    get_settings.cache_clear()


@pytest.fixture()
def isolated_db(tmp_path: Path) -> Path:
    """Provision an isolated temporary SQLite database with migrations applied."""
    get_settings.cache_clear()
    settings = get_settings()
    apply_sqlite_migrations(settings.sqlite_path)
    return settings.sqlite_path


@pytest.fixture()
def curated_background_catalog(tmp_path: Path) -> Path:
    """Provision one eligible synthetic background for tests that exercise real-background flows."""
    from PIL import Image

    from app.datasets.background_metadata import (
        BackgroundMetadata,
        BackgroundMetadataCatalog,
        MaskMetrics,
    )

    curated_dir = tmp_path / "curated"
    image_path = curated_dir / "test-background.png"
    curated_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1024, 768), color=(70, 95, 110)).save(image_path, format="PNG")

    entry = BackgroundMetadata(
        background_id="test_background_001",
        source_dataset="test",
        original_filename=image_path.name,
        local_path=str(image_path),
        width=1024,
        height=768,
        sha256="test-background-sha256",
        licence_name="Test fixture",
        mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.45),
        environment_type="mixed",
        camera_view="oblique",
    )
    catalog = BackgroundMetadataCatalog(
        generated_at="2026-12-07T00:00:00+00:00",
        manifest_path=str(curated_dir / "manifest.json"),
        total_backgrounds=1,
        entries=[entry],
    )
    catalog_path = curated_dir / "background_metadata.json"
    catalog.save(catalog_path)
    return catalog_path
