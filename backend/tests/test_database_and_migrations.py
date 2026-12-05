from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.database import build_connect_kwargs, check_connection, get_connection, verify_schema
from app.core.migrations import apply_sqlite_migrations, get_applied_sqlite_migrations
from app.repositories.evaluation_repository import EvaluationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.evaluation import EvaluationResult, ModelRunResult
from app.schemas.scene import SceneConfig
from app.schemas.task import TaskSummary, VisualTask
from app.storage.image_storage import ImageStorage


def test_resolved_database_url_requires_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        settings.resolved_database_url()


def test_ssl_mode_resolution_for_supabase_and_local() -> None:
    local_settings = Settings(_env_file=None, AEROVANA_ENV="development")
    local_kwargs = build_connect_kwargs(
        "postgresql://postgres:secret@localhost:5432/aerovana",
        settings=local_settings,
    )
    assert "sslmode" not in local_kwargs

    supabase_kwargs = build_connect_kwargs(
        "postgresql://postgres:secret@db.example.supabase.co:5432/postgres",
        settings=local_settings,
    )
    assert supabase_kwargs["sslmode"] == "require"

    explicit_kwargs = build_connect_kwargs(
        "postgresql://postgres:secret@db.example.supabase.co:5432/postgres?sslmode=verify-full",
        settings=local_settings,
    )
    assert "sslmode" not in explicit_kwargs


def test_invalid_aerovana_env_fails_clearly() -> None:
    with pytest.raises(ValidationError, match="Invalid AEROVANA_ENV"):
        Settings(_env_file=None, AEROVANA_ENV="staging")


def test_development_mode_uses_sqlite_and_ignores_postgres_supabase_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AEROVANA_ENV", "development")
    monkeypatch.setenv("AEROVANA_DATA_DIR", str(tmp_path / "dev_data"))
    monkeypatch.setenv("AEROVANA_GENERATED_DIR", str(tmp_path / "dev_data" / "generated"))
    monkeypatch.setenv("AEROVANA_SQLITE_PATH", str(tmp_path / "dev_data" / "aerovana.sqlite3"))
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres@unreachable.invalid:5432/postgres")
    monkeypatch.setenv("SUPABASE_URL", "https://unreachable.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "should-be-ignored-in-dev")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.is_development is True
    assert settings.is_production is False
    assert settings.database_backend == "sqlite"
    assert settings.storage_backend == "local"

    apply_sqlite_migrations(settings.sqlite_path)
    assert settings.sqlite_path.is_file()
    assert check_connection() is True
    verify_schema()

    with get_connection() as conn:
        assert conn.dialect == "sqlite"

    storage = ImageStorage()
    assert storage.mode == "local"


def test_production_mode_requires_postgres_and_supabase_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AEROVANA_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.is_production is True
    assert settings.database_backend == "postgres"
    assert settings.storage_backend == "supabase"

    with pytest.raises(RuntimeError, match="DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY"):
        settings.validate_production_settings()

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        with get_connection():
            pass

    storage = ImageStorage()
    assert storage.mode == "supabase"


def test_production_mode_missing_partial_settings_fails_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AEROVANA_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres@localhost:5432/aerovana")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")
    get_settings.cache_clear()

    settings = get_settings()
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
        settings.validate_production_settings()


def test_migrations_are_idempotent_and_schema_verified(isolated_db: Path) -> None:
    assert check_connection() is True
    verify_schema()

    applied = get_applied_sqlite_migrations(sqlite_path=isolated_db)
    assert "0001_initial_schema.sql" in applied

    second_run = apply_sqlite_migrations(sqlite_path=isolated_db)
    assert second_run == []


def test_repositories_crud_and_cascade(isolated_db: Path) -> None:
    task_repo = TaskRepository()
    eval_repo = EvaluationRepository()

    task = VisualTask(
        id="task_sqlite_test_1",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        description="Flooded rural village test scene",
        config=SceneConfig(
            environment="rural_village",
            flood_severity="moderate",
            weather="clear",
            camera_perspective="high_angle_drone",
            capability="object_counting",
            difficulty="easy",
            seed=42,
        ),
    )
    task_repo.save(task)

    loaded = task_repo.get(task.id)
    assert loaded is not None
    assert loaded.id == task.id
    assert loaded.config.environment == "rural_village"

    summaries = task_repo.list_summaries(environment="rural_village")
    assert len(summaries) == 1
    assert summaries[0].id == task.id

    evaluation = EvaluationResult(
        id="eval_sqlite_test_1",
        created_at="2026-01-01T00:01:00+00:00",
        status="completed",
        task=TaskSummary(
            id=task.id,
            status="completed",
            created_at=task.created_at,
            environment="rural_village",
            flood_severity="moderate",
            capability="object_counting",
            difficulty="easy",
            validation_status="pending",
            question_count=0,
        ),
        questions=[],
        models=[
            ModelRunResult(
                model_id="mock-vision-v1",
                model_name="Mock Vision v1",
                status="completed",
                accuracy=0.85,
            )
        ],
        answers=[],
    )
    eval_repo.save(evaluation)

    loaded_eval = eval_repo.get(evaluation.id)
    assert loaded_eval is not None
    assert loaded_eval.task.id == task.id

    eval_summaries = eval_repo.list_summaries()
    assert len(eval_summaries) == 1
    assert eval_summaries[0].accuracy == pytest.approx(0.85)

    # Deleting the parent task must cascade to evaluations in SQLite too
    with get_connection() as conn:
        assert conn.dialect == "sqlite"
        conn.execute("DELETE FROM tasks WHERE id = ?", (task.id,))

    assert eval_repo.get(evaluation.id) is None
