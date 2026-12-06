from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from app.core.database import get_connection
from app.schemas.evaluation import EvaluationResult, EvaluationSummary

_PG_UPSERT_EVAL_SQL = """
INSERT INTO evaluations (
    id, task_id, status, created_at, model_count, accuracy, payload_json
) VALUES (%s, %s, %s, %s::timestamptz, %s, %s, %s::jsonb)
ON CONFLICT(id) DO UPDATE SET
    status = EXCLUDED.status,
    model_count = EXCLUDED.model_count,
    accuracy = EXCLUDED.accuracy,
    payload_json = EXCLUDED.payload_json
"""

_SQLITE_UPSERT_EVAL_SQL = """
INSERT INTO evaluations (
    id, task_id, status, created_at, model_count, accuracy, payload_json
) VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
    status = EXCLUDED.status,
    model_count = EXCLUDED.model_count,
    accuracy = EXCLUDED.accuracy,
    payload_json = EXCLUDED.payload_json
"""


def _deserialize_evaluation(raw_payload: Any) -> EvaluationResult:
    if isinstance(raw_payload, (dict, list)):
        return EvaluationResult.model_validate(raw_payload)
    return EvaluationResult.model_validate_json(raw_payload)


def _format_timestamp(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class EvaluationRepository:
    """Database persistence for multimodal model evaluation runs (SQLite in dev, PostgreSQL in prod)."""

    def __init__(self, database_url: str | None = None, sqlite_path: Path | None = None):
        self.database_url = database_url
        self.sqlite_path = sqlite_path

    def save(self, evaluation: EvaluationResult) -> None:
        scored_accuracies = [m.accuracy for m in evaluation.models if m.accuracy is not None]
        overall_acc = (
            round(sum(scored_accuracies) / len(scored_accuracies), 4)
            if scored_accuracies
            else None
        )
        payload = evaluation.model_dump_json()
        params = (
            evaluation.id,
            evaluation.task.id,
            evaluation.status,
            evaluation.created_at,
            len(evaluation.models),
            overall_acc,
            payload,
        )

        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = _PG_UPSERT_EVAL_SQL if conn.dialect == "postgres" else _SQLITE_UPSERT_EVAL_SQL
            conn.execute(sql, params)

    def get(self, evaluation_id: str) -> Optional[EvaluationResult]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = (
                "SELECT payload_json FROM evaluations WHERE id = %s"
                if conn.dialect == "postgres"
                else "SELECT payload_json FROM evaluations WHERE id = ?"
            )
            row = conn.fetchone(sql, (evaluation_id,))
        if row is None:
            return None
        return _deserialize_evaluation(row["payload_json"])

    def list_all(self) -> list[EvaluationResult]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            rows = conn.fetchall(
                "SELECT payload_json FROM evaluations ORDER BY created_at DESC"
            )
        return [_deserialize_evaluation(r["payload_json"]) for r in rows]

    def list_for_task(self, task_id: str) -> list[EvaluationResult]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            sql = (
                "SELECT payload_json FROM evaluations WHERE task_id = %s ORDER BY created_at DESC"
                if conn.dialect == "postgres"
                else "SELECT payload_json FROM evaluations WHERE task_id = ? ORDER BY created_at DESC"
            )
            rows = conn.fetchall(sql, (task_id,))
        return [_deserialize_evaluation(r["payload_json"]) for r in rows]

    def list_summaries(self, limit: int = 20) -> list[EvaluationSummary]:
        with get_connection(self.database_url, sqlite_path=self.sqlite_path) as conn:
            ph = "%s" if conn.dialect == "postgres" else "?"
            rows = conn.fetchall(
                f"""
                SELECT id, task_id, created_at, status, model_count, accuracy
                FROM evaluations
                ORDER BY created_at DESC
                LIMIT {ph}
                """,
                (limit,),
            )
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
