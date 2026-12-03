from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.core.database import init_db


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate SQLite DB and generated images per test."""
    data_dir = tmp_path / "data"
    gen_dir = data_dir / "generated"
    db_path = data_dir / "database" / "test_aerovana.db"

    monkeypatch.setenv("AEROVANA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("AEROVANA_GENERATED_DIR", str(gen_dir))
    monkeypatch.setenv("AEROVANA_DB_PATH", str(db_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    get_settings.cache_clear()
    init_db(db_path)
    yield
    get_settings.cache_clear()
