from __future__ import annotations

from typing import Any, Optional

from app.core.database import get_connection
from app.schemas.evaluation import EvaluationResult, EvaluationSummary


def _deserialize_evaluation(raw_payload: Any) -> EvaluationResult:
    if isinstance(raw_payload, (dict, list)):
        return EvaluationResult.model_validate(raw_payload)
    return EvaluationResult.model_validate_json(raw_payload)


def _format_timestamp(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class EvaluationRepository:
    """PostgreSQL persistence for multimodal model evaluation runs."""

    def __init__(self, database_url: str | None = None):
        self.database_url = database_url

    def save(self, evaluation: EvaluationResult) -> None:
        scored_accuracies = [m.accuracy for m in evaluation.models if m.accuracy is not None]
        overall_acc = (
            round(sum(scored_accuracies) / len(scored_accuracies), 4)
            if scored_accuracies
            else None
        )
        payload = evaluation.model_dump_json()

        with get_connection(self.database_url) as conn:
            conn.execute(
                """
                INSERT INTO evaluations (
                    id, task_id, status, created_at, model_count, accuracy, payload_json
                ) VALUES (%s, %s, %s, %s::timestamptz, %s, %s, %s::jsonb)
                ON CONFLICT(id) DO UPDATE SET
                    status = EXCLUDED.status,
                    model_count = EXCLUDED.model_count,
                    accuracy = EXCLUDED.accuracy,
                    payload_json = EXCLUDED.payload_json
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
        with get_connection(self.database_url) as conn:
            row = conn.execute(
                "SELECT payload_json FROM evaluations WHERE id = %s",
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return None
        return _deserialize_evaluation(row["payload_json"])

    def list_all(self) -> list[EvaluationResult]:
        with get_connection(self.database_url) as conn:
            rows = conn.execute(
                "SELECT payload_json FROM evaluations ORDER BY created_at DESC"
            ).fetchall()
        return [_deserialize_evaluation(r["payload_json"]) for r in rows]

    def list_summaries(self, limit: int = 20) -> list[EvaluationSummary]:
        with get_connection(self.database_url) as conn:
            rows = conn.execute(
                """
                SELECT id, task_id, created_at, status, model_count, accuracy
                FROM evaluations
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
        return [
            EvaluationSummary(
                id=r["id"],
                task_id=r["task_id"],
                created_at=_format_timestamp(r["created_at"]),
                status=r["status"],
                model_count=r["model_count"],
                accuracy=r["accuracy"],
            )
            for r in rows
        ]
