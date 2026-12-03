from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.core.database import get_connection
from app.schemas.task import TaskSummary, VisualTask


class TaskRepository:
    """SQLite persistence for generated VisualTasks."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path

    def save(self, task: VisualTask, image_path: Path | None = None) -> None:
        validation_status = task.validation.status if task.validation else "pending"
        human_review_status = task.validation.human_review_status if task.validation else "unreviewed"
        image_url = task.image.url if task.image else None
        payload = task.model_dump_json()

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    id, status, generation_stage, error, created_at,
                    environment, flood_severity, weather, camera_perspective,
                    capability, difficulty, validation_status, human_review_status,
                    question_count, image_path, image_url, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    generation_stage = excluded.generation_stage,
                    error = excluded.error,
                    validation_status = excluded.validation_status,
                    human_review_status = excluded.human_review_status,
                    question_count = excluded.question_count,
                    image_path = excluded.image_path,
                    image_url = excluded.image_url,
                    payload_json = excluded.payload_json
                """,
                (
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
                ),
            )

    def get(self, task_id: str) -> Optional[VisualTask]:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT payload_json FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if row is None:
            return None
        return VisualTask.model_validate_json(row["payload_json"])

    def get_image_path(self, task_id: str) -> Optional[Path]:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT image_path FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if row is None or not row["image_path"]:
            return None
        return Path(row["image_path"])

    def list_summaries(
        self,
        limit: int = 50,
        offset: int = 0,
        environment: Optional[str] = None,
        capability: Optional[str] = None,
        validation_status: Optional[str] = None,
    ) -> list[TaskSummary]:
        clauses: list[str] = []
        params: list[object] = []
        if environment:
            clauses.append("environment = ?")
            params.append(environment)
        if capability:
            clauses.append("capability = ?")
            params.append(capability)
        if validation_status:
            clauses.append("validation_status = ?")
            params.append(validation_status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])

        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT id, status, created_at, environment, flood_severity,
                       capability, difficulty, validation_status, question_count, image_url
                FROM tasks
                {where_sql}
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()

        return [
            TaskSummary(
                id=r["id"],
                status=r["status"],
                created_at=r["created_at"],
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
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT payload_json FROM tasks ORDER BY created_at DESC"
            ).fetchall()
        return [VisualTask.model_validate_json(r["payload_json"]) for r in rows]
