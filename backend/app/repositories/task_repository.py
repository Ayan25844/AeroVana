from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from app.core.database import get_connection
from app.schemas.task import TaskSummary, VisualTask
from app.storage.image_storage import ImageStorage, ImageStorageError

logger = logging.getLogger(__name__)

_PG_UPSERT_TASK_SQL = """
INSERT INTO tasks (
    id, status, generation_stage, error, created_at,
    environment, flood_severity, weather, camera_perspective,
    capability, difficulty, validation_status, human_review_status,
    question_count, image_path, image_url, payload_json
) VALUES (
    %s, %s, %s, %s, %s::timestamptz,
    %s, %s, %s, %s,
    %s, %s, %s, %s,
    %s, %s, %s, %s::jsonb
)
ON CONFLICT(id) DO UPDATE SET
    status = EXCLUDED.status,
    generation_stage = EXCLUDED.generation_stage,
    error = EXCLUDED.error,
    validation_status = EXCLUDED.validation_status,
    human_review_status = EXCLUDED.human_review_status,
    question_count = EXCLUDED.question_count,
    image_path = COALESCE(EXCLUDED.image_path, tasks.image_path),
    image_url = EXCLUDED.image_url,
    payload_json = EXCLUDED.payload_json
"""

_SQLITE_UPSERT_TASK_SQL = """
INSERT INTO tasks (
    id, status, generation_stage, error, created_at,
    environment, flood_severity, weather, camera_perspective,
    capability, difficulty, validation_status, human_review_status,
    question_count, image_path, image_url, payload_json
) VALUES (
    ?, ?, ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?, ?, ?,
    ?, ?, ?, ?
)
ON CONFLICT(id) DO UPDATE SET
    status = EXCLUDED.status,
    generation_stage = EXCLUDED.generation_stage,
    error = EXCLUDED.error,
    validation_status = EXCLUDED.validation_status,
    human_review_status = EXCLUDED.human_review_status,
    question_count = EXCLUDED.question_count,
    image_path = COALESCE(EXCLUDED.image_path, tasks.image_path),
    image_url = EXCLUDED.image_url,
    payload_json = EXCLUDED.payload_json
"""


def _deserialize_task(raw_payload: Any) -> VisualTask:
    if isinstance(raw_payload, (dict, list)):
        return VisualTask.model_validate(raw_payload)
    return VisualTask.model_validate_json(raw_payload)


def _format_timestamp(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class TaskRepository:
    """Database persistence for generated VisualTasks (SQLite in dev, PostgreSQL in prod)."""

    def __init__(
        self,
        database_url: str | None = None,
        image_storage: ImageStorage | None = None,
        sqlite_path: Path | None = None,
    ):
        self.database_url = database_url
        self.image_storage = image_storage
        self.sqlite_path = sqlite_path

    def save(self, task: VisualTask, image_path: Path | str | None = None) -> None:
        validation_status = task.validation.status if task.validation else "pending"
        human_review_status = task.validation.human_review_status if task.validation else "unreviewed"
        image_url = task.image.url if task.image else None
        payload = task.model_dump_json()
        params = (
            task.id,
            task.status,
            task.generation_stage,
            task.error,
            task.created_at,
            task.config.environment,
            task.config.flood_severity,
            task.config.weather,
            task.config.camera_perspective,
            task.config.capability,
            task.config.difficulty,
            validation_status,
            human_review_status,
            len(task.questions),
            str(image_path) if image_path else None,
            image_url,
            payload,
        )

        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = _PG_UPSERT_TASK_SQL if conn.dialect == "postgres" else _SQLITE_UPSERT_TASK_SQL
            conn.execute(sql, params)

    def get(self, task_id: str) -> Optional[VisualTask]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = (
                "SELECT payload_json FROM tasks WHERE id = %s"
                if conn.dialect == "postgres"
                else "SELECT payload_json FROM tasks WHERE id = ?"
            )
            row = conn.fetchone(sql, (task_id,))
        if row is None:
            return None
        return _deserialize_task(row["payload_json"])

    def get_image_path(self, task_id: str) -> Optional[Path]:
        """Resolve a local PNG path from local storage/cache, or download from Supabase URL in prod."""
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = (
                "SELECT image_path, image_url FROM tasks WHERE id = %s"
                if conn.dialect == "postgres"
                else "SELECT image_path, image_url FROM tasks WHERE id = ?"
            )
            row = conn.fetchone(sql, (task_id,))
        if row is None:
            return None

        raw_path = row["image_path"]
        if raw_path:
            local_candidate = Path(raw_path)
            if local_candidate.is_file():
                return local_candidate

        storage = self.image_storage or ImageStorage()
        cached_path = storage.image_path_for_task(task_id)
        if cached_path.is_file():
            return cached_path

        image_url = row["image_url"]
        if (
            storage.mode == "supabase"
            and image_url
            and (image_url.startswith("http://") or image_url.startswith("https://"))
        ):
            try:
                return storage.download_to_cache(task_id, image_url)
            except ImageStorageError as exc:
                logger.warning("Failed to resolve remote image for task '%s': %s", task_id, exc)
                return None

        return None

    def list_summaries(
        self,
        limit: int = 50,
        offset: int = 0,
        environment: Optional[str] = None,
        capability: Optional[str] = None,
        validation_status: Optional[str] = None,
    ) -> list[TaskSummary]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            ph = "%s" if conn.dialect == "postgres" else "?"
            clauses: list[str] = []
            params: list[object] = []
            if environment:
                clauses.append(f"environment = {ph}")
                params.append(environment)
            if capability:
                clauses.append(f"capability = {ph}")
                params.append(capability)
            if validation_status:
                clauses.append(f"validation_status = {ph}")
                params.append(validation_status)

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            params.extend([limit, offset])

            rows = conn.fetchall(
                f"""
                SELECT id, status, created_at, environment, flood_severity,
                       capability, difficulty, validation_status, question_count, image_url
                FROM tasks
                {where_sql}
                ORDER BY created_at DESC
                LIMIT {ph} OFFSET {ph}
                """,
                params,
            )

        return [
            TaskSummary(
                id=r["id"],
                status=r["status"],
                created_at=_format_timestamp(r["created_at"]),
                environment=r["environment"],
                flood_severity=r["flood_severity"],
                capability=r["capability"],
                difficulty=r["difficulty"],
                validation_status=r["validation_status"],
                question_count=r["question_count"],
                thumbnail_url=r["image_url"],
            )
            for r in rows
        ]

    def list_all_tasks(self) -> list[VisualTask]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            rows = conn.fetchall(
                "SELECT payload_json FROM tasks ORDER BY created_at DESC"
            )
        return [_deserialize_task(r["payload_json"]) for r in rows]
