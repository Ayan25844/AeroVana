from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.providers.vision.base import VisionProvider
from app.providers.vision.gemini_provider import GeminiVisionProvider
from app.providers.vision.mock_provider import MockVisionProvider
from app.schemas.evaluation import (
    ErrorCategory,
    EvaluationResult,
    ModelAnswer,
    ModelProviderInfo,
    ModelRunResult,
)
from app.schemas.task import TaskSummary, VisualQuestion, VisualTask


def build_provider_registry() -> dict[str, VisionProvider]:
    settings = get_settings()
    providers: list[VisionProvider] = [
        MockVisionProvider(
            model_id="mock-vision-v1",
            name="Mock Vision v1 (Deterministic)",
            noisy=False,
        ),
        MockVisionProvider(
            model_id="mock-vision-noisy",
            name="Mock Vision Noisy (Baseline Error)",
            noisy=True,
        ),
        GeminiVisionProvider(model_id=settings.aerovana_gemini_model),
    ]
    return {p.model_id: p for p in providers}


def list_provider_infos(registry: dict[str, VisionProvider] | None = None) -> list[ModelProviderInfo]:
    reg = registry or build_provider_registry()
    infos: list[ModelProviderInfo] = []
    for p in reg.values():
        st, msg = p.status()
        infos.append(
            ModelProviderInfo(
                model_id=p.model_id,
                name=p.name,
                provider=p.provider,
                status=st,
                status_message=msg,
            )
        )
    return infos


def _normalize_bool(text: str) -> Optional[str]:
    clean = re.sub(r"[^a-z0-9]", "", text.strip().lower())
    if clean in ("true", "yes", "y", "1"):
        return "true"
    if clean in ("false", "no", "n", "0"):
        return "false"
    return None


def _normalize_int(text: str) -> Optional[int]:
    stripped = text.strip()
    if re.fullmatch(r"-?\d+", stripped):
        return int(stripped)
    matches = re.findall(r"\b\d+\b", stripped)
    if len(matches) == 1:
        return int(matches[0])
    return None


def score_response(
    question: VisualQuestion,
    raw_response: Optional[str],
) -> tuple[Optional[float], Optional[bool], str, Optional[ErrorCategory]]:
    """Deterministically score a model response against a VisualQuestion's reference answer.

    Returns: (score, is_correct, evaluation_status, error_category)
    """
    if raw_response is None or not raw_response.strip():
        return 0.0, False, "scored", "no_answer"

    ref = question.reference_answer.strip().lower()
    resp = raw_response.strip().lower()

    if question.answer_type == "count":
        expected_int = _normalize_int(ref)
        actual_int = _normalize_int(resp)
        if actual_int is None:
            return None, None, "manual_review", "format_error"
        correct = actual_int == expected_int
        return (1.0 if correct else 0.0), correct, "scored", (None if correct else "counting_error")

    if question.answer_type == "boolean":
        expected_bool = _normalize_bool(ref)
        actual_bool = _normalize_bool(resp)
        if actual_bool is None:
            return None, None, "manual_review", "format_error"
        correct = actual_bool == expected_bool
        if correct:
            return 1.0, True, "scored", None
        err_cat: ErrorCategory = (
            "occlusion_missed"
            if question.capability == "occlusion_visibility"
            else ("obstacle_misidentified" if question.capability == "obstacle_identification" else "spatial_misjudgment")
        )
        return 0.0, False, "scored", err_cat

    if question.answer_type == "spatial_relation":
        # Canonicalize common spatial phrases ("to the left" -> "left")
        tokens = re.findall(r"\b(left|right|above|below|north|south|east|west)\b", resp)
        if len(tokens) == 1:
            correct = tokens[0] == ref
            return (1.0 if correct else 0.0), correct, "scored", (None if correct else "spatial_misjudgment")
        if resp == ref:
            return 1.0, True, "scored", None
        return None, None, "manual_review", "format_error"

    # Categorical / general normalized text
    norm_resp = re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", "", resp)).strip()
    norm_ref = re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", "", ref)).strip()
    if norm_resp == norm_ref:
        return 1.0, True, "scored", None
    if len(norm_resp.split()) > 4:
        return None, None, "manual_review", None
    return 0.0, False, "scored", "spatial_misjudgment"


class EvaluationService:
    """Runs multimodal model evaluations using only image + question inputs."""

    def __init__(self, registry: dict[str, VisionProvider] | None = None):
        self.registry = registry or build_provider_registry()

    def evaluate_task(
        self,
        task: VisualTask,
        image_path: Path,
        model_ids: list[str],
        question_ids: Optional[list[str]] = None,
    ) -> EvaluationResult:
        selected_questions = (
            [q for q in task.questions if q.id in set(question_ids)]
            if question_ids
            else list(task.questions)
        )
        if not selected_questions:
            raise ValueError("No matching questions found for evaluation.")

        model_runs: list[ModelRunResult] = []
        all_answers: list[ModelAnswer] = []

        for model_id in model_ids:
            provider = self.registry.get(model_id)
            if provider is None:
                model_runs.append(
                    ModelRunResult(
                        model_id=model_id,
                        model_name=model_id,
                        status="failed",
                        accuracy=None,
                        execution_ms=0,
                        error=f"Unknown model_id '{model_id}'.",
                    )
                )
                for q in selected_questions:
                    all_answers.append(
                        ModelAnswer(
                            question_id=q.id,
                            model_id=model_id,
                            response=None,
                            reference_answer=q.reference_answer,
                            score=None,
                            is_correct=None,
                            scoring_method=q.scoring_method,
                            evaluation_status="error",
                            error=f"Unknown model_id '{model_id}'.",
                            error_category="provider_error",
                        )
                    )
                continue

            prov_status, prov_msg = provider.status()
            if prov_status != "available":
                model_runs.append(
                    ModelRunResult(
                        model_id=provider.model_id,
                        model_name=provider.name,
                        status="failed",
                        accuracy=None,
                        execution_ms=0,
                        error=prov_msg or f"Provider {provider.model_id} is {prov_status}.",
                    )
                )
                for q in selected_questions:
                    all_answers.append(
                        ModelAnswer(
                            question_id=q.id,
                            model_id=provider.model_id,
                            response=None,
                            reference_answer=q.reference_answer,
                            score=None,
                            is_correct=None,
                            scoring_method=q.scoring_method,
                            evaluation_status="provider_unavailable",
                            error=prov_msg or f"Provider {provider.model_id} is {prov_status}.",
                            error_category="provider_error",
                        )
                    )
                continue

            total_ms = 0
            cap_scores: dict[str, list[float]] = {}
            scored_values: list[float] = []

            for q in selected_questions:
                # Send ONLY image_path and question text
                pred = provider.answer_question(image_path=image_path, question=q.question)
                total_ms += pred.execution_ms

                if pred.status != "ok":
                    eval_st = "provider_unavailable" if pred.status == "provider_unavailable" else "error"
                    all_answers.append(
                        ModelAnswer(
                            question_id=q.id,
                            model_id=provider.model_id,
                            response=None,
                            reference_answer=q.reference_answer,
                            score=None,
                            is_correct=None,
                            scoring_method=q.scoring_method,
                            evaluation_status=eval_st,
                            execution_ms=pred.execution_ms,
                            error=pred.error,
                            error_category="provider_error",
                        )
                    )
                    continue

                score, is_correct, eval_st, err_cat = score_response(q, pred.response)
                if score is not None:
                    scored_values.append(score)
                    cap_scores.setdefault(q.capability, []).append(score)

                all_answers.append(
                    ModelAnswer(
                        question_id=q.id,
                        model_id=provider.model_id,
                        response=pred.response,
                        reference_answer=q.reference_answer,
                        score=score,
                        is_correct=is_correct,
                        scoring_method=q.scoring_method,
                        evaluation_status=eval_st,  # type: ignore[arg-type]
                        execution_ms=pred.execution_ms,
                        error=None,
                        error_category=err_cat,
                    )
                )

            accuracy = round(sum(scored_values) / len(scored_values), 4) if scored_values else None
            acc_by_cap = {
                cap: round(sum(vals) / len(vals), 4)
                for cap, vals in cap_scores.items()
                if vals
            }
            model_runs.append(
                ModelRunResult(
                    model_id=provider.model_id,
                    model_name=provider.name,
                    status="completed",
                    accuracy=accuracy,
                    execution_ms=total_ms,
                    error=None,
                    accuracy_by_capability=acc_by_cap,
                )
            )

        any_completed = any(m.status == "completed" for m in model_runs)
        eval_status = "completed" if any_completed else "failed"

        task_summary = TaskSummary(
            id=task.id,
            status=task.status,
            created_at=task.created_at,
            environment=task.config.environment,
            flood_severity=task.config.flood_severity,
            capability=task.config.capability,
            difficulty=task.config.difficulty,
            validation_status=task.validation.status if task.validation else "pending",
            question_count=len(task.questions),
            thumbnail_url=task.image.url if task.image else None,
        )

        return EvaluationResult(
            id=f"eval_{uuid.uuid4().hex[:12]}",
            status=eval_status,
            created_at=datetime.now(timezone.utc).isoformat(),
            task=task_summary,
            questions=selected_questions,
            models=model_runs,
            answers=all_answers,
        )
