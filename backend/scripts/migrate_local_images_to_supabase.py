from __future__ import annotations

"""One-off migration script to upload existing local scene PNGs to Supabase Storage.

Reads task rows from PostgreSQL, uploads local PNGs found at `tasks.image_path`,
validates the public Supabase object URL, and updates `image_url`, `image_path`,
and `payload_json.image.url` without modifying task IDs or other metadata.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.database import build_connect_kwargs
from app.storage.image_storage import ImageStorage, is_supabase_storage_url


def _resolve_local_png(raw_image_path: str | None, task_id: str, generated_dir: Path) -> Path | None:
    if raw_image_path:
        candidate = Path(raw_image_path)
        if not candidate.is_absolute():
            rel_candidate = (BACKEND_DIR / candidate).resolve()
            if rel_candidate.is_file():
                return rel_candidate
        if candidate.is_file():
            return candidate
    fallback = generated_dir / f"{task_id}.png"
    if fallback.is_file():
        return fallback
    return None


def migrate_local_images(
    *,
    database_url: str | None = None,
    storage: ImageStorage | None = None,
    dry_run: bool = False,
) -> dict[str, int]:
    settings = get_settings()
    resolved_db_url = database_url or settings.resolved_database_url()
    img_storage = storage or ImageStorage()

    stats = {
        "scanned": 0,
        "migrated": 0,
        "skipped_supabase": 0,
        "missing_local": 0,
        "failed": 0,
    }

    kwargs = build_connect_kwargs(database_url=resolved_db_url, settings=settings)
    with psycopg.connect(**kwargs) as conn:
        rows = conn.execute(
            "SELECT id, image_path, image_url, payload_json FROM tasks ORDER BY created_at ASC"
        ).fetchall()

        for row in rows:
            stats["scanned"] += 1
            task_id = str(row["id"])
            current_url = row["image_url"]

            if is_supabase_storage_url(current_url):
                stats["skipped_supabase"] += 1
                continue

            local_png = _resolve_local_png(row["image_path"], task_id, img_storage.generated_dir)
            if local_png is None:
                stats["missing_local"] += 1
                print(f"[SKIP] {task_id}: local PNG not found (image_path={row['image_path']!r})")
                continue

            expected_object_path = img_storage.object_path_for_task(task_id)
            if dry_run:
                print(
                    f"[DRY-RUN] {task_id}: would upload {local_png} -> "
                    f"bucket '{img_storage.bucket}' as '{expected_object_path}'"
                )
                stats["migrated"] += 1
                continue

            try:
                stored = img_storage.upload_file(task_id, local_png, upsert=True)
                if stored.object_path != expected_object_path:
                    raise RuntimeError(
                        f"Object path mismatch: expected {expected_object_path}, got {stored.object_path}"
                    )
                if not img_storage.object_exists(stored.object_path):
                    raise RuntimeError(
                        f"Uploaded image not accessible at public URL: {stored.public_url}"
                    )

                payload: dict[str, Any] = (
                    dict(row["payload_json"])
                    if isinstance(row["payload_json"], dict)
                    else json.loads(row["payload_json"])
                )
                if isinstance(payload.get("image"), dict):
                    payload["image"]["url"] = stored.public_url

                with conn.transaction():
                    conn.execute(
                        """
                        UPDATE tasks
                        SET image_url = %s,
                            image_path = %s,
                            payload_json = %s::jsonb
                        WHERE id = %s
                        """,
                        (
                            stored.public_url,
                            stored.object_path,
                            json.dumps(payload),
                            task_id,
                        ),
                    )
                stats["migrated"] += 1
                print(f"[OK] {task_id}: uploaded & updated -> {stored.public_url}")
            except Exception as exc:
                stats["failed"] += 1
                print(f"[FAIL] {task_id}: {exc}", file=sys.stderr)

    print(
        f"Summary: scanned={stats['scanned']}, migrated={stats['migrated']}, "
        f"skipped_supabase={stats['skipped_supabase']}, "
        f"missing_local={stats['missing_local']}, failed={stats['failed']}"
    )
    return stats


def main() -> int:
    load_dotenv(BACKEND_DIR / ".env")
    parser = argparse.ArgumentParser(
        description="Migrate existing local AeroVana scene PNGs to Supabase Storage."
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional PostgreSQL URL (defaults to DATABASE_URL from env/.env).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect rows and local files without uploading or modifying PostgreSQL.",
    )
    args = parser.parse_args()

    stats = migrate_local_images(database_url=args.database_url, dry_run=args.dry_run)
    return 1 if stats["failed"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
