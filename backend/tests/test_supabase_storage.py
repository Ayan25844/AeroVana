from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.core.config import Settings, get_settings
from app.core.database import get_connection
from app.repositories.task_repository import TaskRepository
from app.schemas.scene import SceneConfig
from app.schemas.task import SceneImage, VisualTask
from app.services.task_pipeline import TaskPipeline
from app.storage.image_storage import ImageStorage, ImageStorageError
from scripts.migrate_local_images_to_supabase import migrate_local_images


def test_supabase_storage_configuration_and_url_construction(tmp_path: Path) -> None:
    storage = ImageStorage(
        generated_dir=tmp_path,
        supabase_url="https://example.supabase.co/rest/v1",
        service_role_key="secret-role-key",
        bucket="aerovana-scenes",
    )
    assert storage.object_path_for_task("task_abc") == "task_abc.png"
    assert (
        storage.public_url_for_object("task_abc.png")
        == "https://example.supabase.co/storage/v1/object/public/aerovana-scenes/task_abc.png"
    )
    assert (
        storage.upload_endpoint_for_object("task_abc.png")
        == "https://example.supabase.co/storage/v1/object/aerovana-scenes/task_abc.png"
    )

    unconfigured = Settings(_env_file=None, SUPABASE_URL=None, SUPABASE_SERVICE_ROLE_KEY=None)
    with pytest.raises(RuntimeError, match="SUPABASE_URL is not set"):
        unconfigured.resolved_supabase_url()
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY is not set"):
        unconfigured.resolved_supabase_service_role_key()


def test_image_upload_headers_and_failure_prevents_db_record(
    isolated_db: str, tmp_path: Path
) -> None:
    seen_headers: dict[str, str] = {}

    def _failing_handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update({k.lower(): v for k, v in request.headers.items()})
        return httpx.Response(500, json={"error": "Storage unavailable"})

    failing_client = httpx.Client(transport=httpx.MockTransport(_failing_handler))
    storage = ImageStorage(
        generated_dir=tmp_path / "gen",
        supabase_url="https://example.supabase.co",
        service_role_key="srv-key-123",
        bucket="aerovana-scenes",
        http_client=failing_client,
    )
    pipeline = TaskPipeline(image_storage=storage)

    with pytest.raises(ImageStorageError, match="HTTP 500"):
        pipeline.generate_task(SceneConfig(seed=101, capability="object_counting"))

    assert seen_headers.get("authorization") == "Bearer srv-key-123"
    assert seen_headers.get("content-type") == "image/png"
    assert seen_headers.get("x-upsert") == "true"

    assert TaskRepository().list_all_tasks() == []


def test_pipeline_stores_supabase_url_and_object_path(isolated_db: str) -> None:
    pipeline = TaskPipeline()
    task, local_path = pipeline.generate_task(SceneConfig(seed=202, capability="mixed"))

    assert local_path.is_file()
    assert task.image is not None
    assert (
        task.image.url
        == f"https://testproject.supabase.co/storage/v1/object/public/aerovana-scenes/{task.id}.png"
    )

    with get_connection() as conn:
        row = conn.execute(
            "SELECT image_path, image_url FROM tasks WHERE id = %s",
            (task.id,),
        ).fetchone()
    assert row is not None
    assert row["image_path"] == f"{task.id}.png"
    assert row["image_url"] == task.image.url


def test_repository_downloads_caches_and_supports_legacy_local_paths(
    isolated_db: str, tmp_path: Path
) -> None:
    get_count = 0
    png_bytes = b"\x89PNG\r\n\x1a\nfake-png-content"

    def _download_handler(request: httpx.Request) -> httpx.Response:
        nonlocal get_count
        if request.method == "GET":
            get_count += 1
            return httpx.Response(200, content=png_bytes, headers={"Content-Type": "image/png"})
        return httpx.Response(404)

    storage = ImageStorage(
        generated_dir=tmp_path / "cache",
        supabase_url="https://example.supabase.co",
        service_role_key="srv-key",
        bucket="aerovana-scenes",
        http_client=httpx.Client(transport=httpx.MockTransport(_download_handler)),
    )
    repo = TaskRepository(image_storage=storage)

    # 1. Supabase URL: downloads once, then reuses cached file
    remote_task = VisualTask(
        id="task_remote_1",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        description="Remote scene",
        config=SceneConfig(seed=1),
        image=SceneImage(
            url="https://example.supabase.co/storage/v1/object/public/aerovana-scenes/task_remote_1.png",
            width=1024,
            height=768,
        ),
    )
    repo.save(remote_task, image_path="task_remote_1.png")

    resolved_1 = repo.get_image_path("task_remote_1")
    assert resolved_1 is not None and resolved_1.is_file()
    assert resolved_1.read_bytes() == png_bytes
    assert get_count == 1

    resolved_2 = repo.get_image_path("task_remote_1")
    assert resolved_2 == resolved_1
    assert get_count == 1  # Reused cache without second HTTP GET

    # 2. Legacy local path compatibility
    legacy_file = tmp_path / "legacy" / "task_legacy_1.png"
    legacy_file.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), color=(10, 20, 30)).save(legacy_file, format="PNG")

    legacy_task = VisualTask(
        id="task_legacy_1",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        description="Legacy scene",
        config=SceneConfig(seed=2),
        image=SceneImage(url="http://localhost:8000/generated/task_legacy_1.png", width=32, height=32),
    )
    repo.save(legacy_task, image_path=legacy_file)

    resolved_legacy = repo.get_image_path("task_legacy_1")
    assert resolved_legacy == legacy_file


def test_migrate_local_images_dry_run_and_actual(isolated_db: str, tmp_path: Path) -> None:
    repo = TaskRepository()
    legacy_png = tmp_path / "legacy_scene.png"
    Image.new("RGB", (32, 32), color=(0, 128, 255)).save(legacy_png, format="PNG")

    legacy_task = VisualTask(
        id="task_mig_1",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        description="Legacy task to migrate",
        config=SceneConfig(seed=3),
        image=SceneImage(url="http://localhost:8000/generated/task_mig_1.png", width=32, height=32),
    )
    repo.save(legacy_task, image_path=legacy_png)

    already_supabase_task = VisualTask(
        id="task_mig_2",
        status="completed",
        created_at="2026-01-01T00:00:00+00:00",
        description="Already on Supabase",
        config=SceneConfig(seed=4),
        image=SceneImage(
            url="https://testproject.supabase.co/storage/v1/object/public/aerovana-scenes/task_mig_2.png",
            width=32,
            height=32,
        ),
    )
    repo.save(already_supabase_task, image_path="task_mig_2.png")

    dry_stats = migrate_local_images(
        database_url=get_settings().resolved_database_url(),
        dry_run=True,
    )
    assert dry_stats == {
        "scanned": 2,
        "migrated": 1,
        "skipped_supabase": 1,
        "missing_local": 0,
        "failed": 0,
    }
    # Dry run must not mutate DB
    assert repo.get("task_mig_1").image.url == "http://localhost:8000/generated/task_mig_1.png"

    actual_stats = migrate_local_images(
        database_url=get_settings().resolved_database_url(),
        dry_run=False,
    )
    assert actual_stats == {
        "scanned": 2,
        "migrated": 1,
        "skipped_supabase": 1,
        "missing_local": 0,
        "failed": 0,
    }

    migrated = repo.get("task_mig_1")
    expected_url = (
        "https://testproject.supabase.co/storage/v1/object/public/aerovana-scenes/task_mig_1.png"
    )
    assert migrated is not None
    assert migrated.id == "task_mig_1"
    assert migrated.description == "Legacy task to migrate"
    assert migrated.image is not None and migrated.image.url == expected_url

    with get_connection() as conn:
        row = conn.execute(
            "SELECT image_path, image_url FROM tasks WHERE id = %s",
            ("task_mig_1",),
        ).fetchone()
    assert row["image_path"] == "task_mig_1.png"
    assert row["image_url"] == expected_url
