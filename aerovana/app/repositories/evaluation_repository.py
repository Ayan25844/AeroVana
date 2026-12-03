from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.core.database import get_connection
from app.schemas.evaluation import EvaluationResult, EvaluationSummary


class EvaluationRepository:
    """SQLite persistence for multimodal model evaluation runs."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path

    def save(self, evaluation: EvaluationResult) -> None:
        scored_accuracies = [m.accuracy for m in evaluation.models if m.accuracy is not None]
        overall_acc = (
            round(sum(scored_accuracies) / len(scored_accuracies), 4)
            if scored_accuracies
            else None
        )
        payload = evaluation.model_dump_json()

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO evaluations (
                    id, task_id, status, created_at, model_count, accuracy, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    model_count = excluded.model_count,
                    accuracy = excluded.accuracy,
                    payload_json = excluded.payload_json
                """,
                (
                    evaluation.id,
                    evaluation.task.id,
                    evaluation.status,
                    evaluation.created_at,
                    len(evaluation.models),
                    overall_acc,
                    payload,
                ),
            )

    def get(self, evaluation_id: str) -> Optional[EvaluationResult]:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT payload_json FROM evaluations WHERE id = ?",
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return None
        return EvaluationResult.model_validate_json(row["payload_json"])

    def list_all(self) -> list[EvaluationResult]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT payload_json FROM evaluations ORDER BY created_at DESC"
            ).fetchall()
        return [EvaluationResult.model_validate_json(r["payload_json"]) for r in rows]

    def list_summaries(self, limit: int = 20) -> list[EvaluationSummary]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT id, task_id, created_at, status, model_count, accuracy
                FROM evaluations
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            EvaluationSummary(
                id=r["id"],
                task_id=r["task_id"],
                created_at=r["created_at"],
                status=r["status"],
                model_count=r["model_count"],
                accuracy=r["accuracy"],
            )
            for r in rows
        ]
