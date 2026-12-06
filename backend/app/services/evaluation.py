from __future__ import annotations

import inspect
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.config import get_settings
from app.providers.vision.base import VisionProvider, strip_code_fences
from app.providers.vision.catalogue import (
    build_catalogue_providers,
    get_model_catalogue,
    is_free_tier_allowed,
)
from app.schemas.evaluation import (
    ErrorCategory,
    EvaluationResult,
    ModelAnswer,
    ModelProviderInfo,
    ModelRunResult,
)
from app.schemas.task import TaskSummary, VisualQuestion, VisualTask


def build_provider_registry() -> dict[str, VisionProvider]:
    providers, _ = build_catalogue_providers()
    return providers


def list_provider_infos(registry: dict[str, VisionProvider] | None = None) -> list[ModelProviderInfo]:
    if registry is None:
        reg, meta_by_id = build_catalogue_providers()
    else:
        reg = registry
        meta_by_id = {m.model_id: m for m in get_model_catalogue(include_paid=True)}

    free_only = get_settings().aerovana_free_only_evaluation
    infos: list[ModelProviderInfo] = []
    for p in reg.values():
        meta = meta_by_id.get(p.model_id)
        if free_only and meta is not None and not is_free_tier_allowed(meta):
            continue
        st, msg = p.status()
        infos.append(
            ModelProviderInfo(
                model_id=p.model_id,
                name=p.name,
                provider=p.provider,
                status=st,
                status_message=msg,
                model_family=meta.model_family if meta else "unknown",
                model_size=meta.model_size if meta else None,
                tier=meta.tier if meta else "mid_tier",
                supports_image_input=meta.supports_image_input if meta else True,
                free_tier_status=meta.free_tier_status if meta else "unknown_pricing",
                pricing_summary=meta.pricing_summary if meta else None,
                rate_limit_summary=meta.rate_limit_summary if meta else None,
                data_use_disclosure=meta.data_use_disclosure if meta else None,
                required_env_var=meta.required_env_var if meta else None,
                docs_url=meta.docs_url if meta else None,
                is_mock=meta.is_mock if meta else (p.provider == "mock"),
                is_exploratory_router=meta.is_exploratory_router if meta else False,
                is_restricted_legacy=meta.is_restricted_legacy if meta else False,
                underlying_model=meta.underlying_model if meta else None,
            )
        )
    return infos


def _normalize_bool(text: str) -> Optional[str]:
    clean = re.sub(r"[^a-z0-9]", "", strip_code_fences(text).lower())
    if clean in ("true", "yes", "y", "1"):
        return "true"
    if clean in ("false", "no", "n", "0"):
        return "false"
    return None


def _normalize_int(text: str) -> Optional[int]:
    stripped = strip_code_fences(text)
    if re.fullmatch(r"-?\d+", stripped):
        return int(stripped)
    try:
        obj = json.loads(stripped)
        if isinstance(obj, dict) and "count" in obj and isinstance(obj["count"], (int, float)):
            return int(obj["count"])
    except (ValueError, TypeError):
        pass
    matches = re.findall(r"\b\d+\b", stripped)
    if len(matches) == 1:
        return int(matches[0])
    return None


def _parse_bbox_with_metadata(
    text: str,
) -> tuple[Optional[tuple[float, float, float, float]], Optional[str], Optional[dict[str, Any]]]:
    """Parse normalized bbox or Gemini documented box_2d [ymin, xmin, ymax, xmax] (0..1000)."""
    stripped = strip_code_fences(text)
    try:
        obj = json.loads(stripped)
        if isinstance(obj, dict) and all(k in obj for k in ("x", "y", "width", "height")):
            box = (float(obj["x"]), float(obj["y"]), float(obj["width"]), float(obj["height"]))
            return box, None, None
        if isinstance(obj, dict) and "box_2d" in obj and isinstance(obj["box_2d"], list) and len(obj["box_2d"]) == 4:
            ymin, xmin, ymax, xmax = [float(v) for v in obj["box_2d"]]
            x = round(xmin / 1000.0, 6)
            y = round(ymin / 1000.0, 6)
            width = round((xmax - xmin) / 1000.0, 6)
            height = round((ymax - ymin) / 1000.0, 6)
            norm_json = json.dumps({"x": x, "y": y, "width": width, "height": height})
            meta = {
                "format": "gemini_box_2d_1000",
                "box_2d": [ymin, xmin, ymax, xmax],
                "x": x,
                "y": y,
                "width": width,
                "height": height,
            }
            return (x, y, width, height), norm_json, meta
        if isinstance(obj, list) and len(obj) == 4:
            return (float(obj[0]), float(obj[1]), float(obj[2]), float(obj[3])), None, None
    except (ValueError, TypeError):
        pass
    nums = re.findall(r"-?\d+(?:\.\d+)?", stripped)
    if len(nums) == 4:
        return (float(nums[0]), float(nums[1]), float(nums[2]), float(nums[3])), None, None
    return None, None, None


def _parse_bbox(text: str) -> Optional[tuple[float, float, float, float]]:
    box, _, _ = _parse_bbox_with_metadata(text)
    return box


def compute_bbox_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    if aw <= 0 or ah <= 0 or bw <= 0 or bh <= 0:
        return 0.0
    ix0 = max(ax, bx)
    iy0 = max(ay, by)
    ix1 = min(ax + aw, bx + bw)
    iy1 = min(ay + ah, by + bh)
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    union = aw * ah + bw * bh - inter
    return round(inter / union, 4) if union > 0 else 0.0


def score_response(
    question: VisualQuestion,
    raw_response: Optional[str],
) -> tuple[Optional[float], Optional[bool], str, Optional[ErrorCategory]]:
    """Deterministically score a model response against a VisualQuestion's reference answer.

    Returns: (score, is_correct, evaluation_status, error_category)
    """
    if not question.is_scorable:
        return None, None, "manual_review", None

    if raw_response is None or not raw_response.strip():
        return 0.0, False, "scored", "no_answer"

    ref = question.reference_answer.strip().lower()
    resp = strip_code_fences(raw_response).lower()

    if resp in ("uncertain", "unknown", "cannot determine", "unsure"):
        return None, None, "manual_review", None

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
        ref_box = _parse_bbox(ref)
        if ref_box is not None:
            resp_box = _parse_bbox(resp)
            if resp_box is None:
                return None, None, "manual_review", "format_error"
            iou = compute_bbox_iou(ref_box, resp_box)
            correct = iou >= 0.5
            return (1.0 if correct else 0.0), correct, "scored", (None if correct else "spatial_misjudgment")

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
        if not task.ground_truth_verified or task.annotation_verification_status == "draft":
            raise ValueError(
                "Task annotations are unverified. Verify generated-image annotations before scoring."
            )
        selected_questions = (
            [q for q in task.questions if q.id in set(question_ids)]
            if question_ids
            else list(task.questions)
        )
        if not selected_questions:
            raise ValueError("No matching questions found for evaluation.")

        settings = get_settings()
        free_only = settings.aerovana_free_only_evaluation
        meta_by_id = {m.model_id: m for m in get_model_catalogue(include_paid=True)}

        model_runs: list[ModelRunResult] = []
        all_answers: list[ModelAnswer] = []

        for model_id in model_ids:
            provider = self.registry.get(model_id)
            meta = meta_by_id.get(model_id)
            if free_only and provider is not None and provider.provider != "mock":
                is_paid_or_unknown = (
                    (meta is not None and not is_free_tier_allowed(meta))
                    or provider.provider == "groq"
                    or getattr(provider, "free_tier_status", None) in ("paid_token_pricing", "trial_credits", "unknown_pricing")
                )
                if is_paid_or_unknown:
                    block_msg = (
                        f"Model '{model_id}' is blocked by free-only evaluation policy "
                        "(paid, trial, or unknown pricing)."
                    )
                    model_runs.append(
                        ModelRunResult(
                            model_id=model_id,
                            model_name=provider.name,
                            status="failed",
                            accuracy=None,
                            execution_ms=0,
                            error=block_msg,
                            provider=provider.provider,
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
                                evaluation_status="provider_unavailable",
                                error=block_msg,
                                error_category="provider_error",
                            )
                        )
                    continue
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
            if prov_status not in (
                "available",
                "api_key_configured_unverified",
                "credentials_verified",
                "image_inference_verified",
            ):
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
            ok_count = 0
            total_tokens = 0
            has_token_counts = False
            actual_model_used: Optional[str] = None
            first_error: Optional[str] = None
            rate_limited = False
            reasoning_cfg_used: Optional[dict[str, Any]] = getattr(provider, "reasoning_config", None)

            for q_idx, q in enumerate(selected_questions):
                # Send ONLY image_path and question text
                try:
                    sig = inspect.signature(provider.answer_question)
                    if "answer_type" in sig.parameters:
                        pred = provider.answer_question(
                            image_path=image_path, question=q.question, answer_type=q.answer_type
                        )
                    else:
                        pred = provider.answer_question(image_path=image_path, question=q.question)
                except Exception as exc:
                    pred_error = f"{type(exc).__name__}: {exc}"
                    if first_error is None:
                        first_error = pred_error
                    all_answers.append(
                        ModelAnswer(
                            question_id=q.id,
                            model_id=provider.model_id,
                            response=None,
                            reference_answer=q.reference_answer,
                            score=None,
                            is_correct=None,
                            scoring_method=q.scoring_method,
                            evaluation_status="error",
                            execution_ms=0,
                            error=pred_error,
                            error_category="provider_error",
                        )
                    )
                    continue

                total_ms += pred.execution_ms
                if pred.actual_model_id:
                    actual_model_used = pred.actual_model_id
                if pred.reasoning_config is not None:
                    reasoning_cfg_used = pred.reasoning_config
                if pred.token_usage and "total_tokens" in pred.token_usage:
                    total_tokens += pred.token_usage["total_tokens"]
                    has_token_counts = True

                if pred.status != "ok":
                    if first_error is None and pred.error:
                        first_error = pred.error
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
                            actual_model_id=pred.actual_model_id,
                            finish_reason=pred.finish_reason,
                            reasoning_config=pred.reasoning_config,
                            token_usage=pred.token_usage,
                            original_dimensions=pred.original_dimensions,
                            effective_dimensions=pred.effective_dimensions,
                            image_transformation=pred.image_transformation,
                        )
                    )
                    if pred.error_code in ("upstream_rate_limit", "rate_limit", "quota_exhausted"):
                        rate_limited = True
                        for rem_q in selected_questions[q_idx + 1 :]:
                            all_answers.append(
                                ModelAnswer(
                                    question_id=rem_q.id,
                                    model_id=provider.model_id,
                                    response=None,
                                    reference_answer=rem_q.reference_answer,
                                    score=None,
                                    is_correct=None,
                                    scoring_method=rem_q.scoring_method,
                                    evaluation_status="provider_unavailable",
                                    execution_ms=0,
                                    error="Skipped after confirmed upstream rate limit (HTTP 429).",
                                    error_category="provider_error",
                                    reasoning_config=reasoning_cfg_used,
                                )
                            )
                        break
                    continue

                ok_count += 1
                norm_resp_str: Optional[str] = None
                conv_meta: Optional[dict[str, Any]] = None
                if q.answer_type == "spatial_relation" and pred.response:
                    _, norm_resp_str, conv_meta = _parse_bbox_with_metadata(pred.response)

                score, is_correct, eval_st, err_cat = score_response(q, pred.response)
                if score is not None:
                    scored_values.append(score)
                    cap_scores.setdefault(q.capability, []).append(score)

                all_answers.append(
                    ModelAnswer(
                        question_id=q.id,
                        model_id=provider.model_id,
                        response=pred.response,
                        normalized_response=norm_resp_str,
                        conversion_metadata=conv_meta,
                        reference_answer=q.reference_answer,
                        score=score,
                        is_correct=is_correct,
                        scoring_method=q.scoring_method,
                        evaluation_status=eval_st,  # type: ignore[arg-type]
                        execution_ms=pred.execution_ms,
                        error=None,
                        error_category=err_cat,
                        actual_model_id=pred.actual_model_id,
                        finish_reason=pred.finish_reason,
                        reasoning_config=pred.reasoning_config,
                        token_usage=pred.token_usage,
                        original_dimensions=pred.original_dimensions,
                        effective_dimensions=pred.effective_dimensions,
                        image_transformation=pred.image_transformation,
                    )
                )

            accuracy = round(sum(scored_values) / len(scored_values), 4) if scored_values else None
            acc_by_cap = {
                cap: round(sum(vals) / len(vals), 4)
                for cap, vals in cap_scores.items()
                if vals
            }
            model_ans = [a for a in all_answers if a.model_id == provider.model_id]
            correct_cnt = sum(1 for a in model_ans if a.is_correct is True)
            incorrect_cnt = sum(1 for a in model_ans if a.is_correct is False and a.error_category != "provider_error")
            fmt_err_cnt = sum(1 for a in model_ans if a.error_category == "format_error")
            prov_err_cnt = sum(1 for a in model_ans if a.evaluation_status in ("error", "provider_unavailable"))
            total_q = len(selected_questions)
            scored_q = len(scored_values)
            if ok_count == 0 or scored_q == 0 and prov_err_cnt == total_q:
                run_status = "failed"
            elif prov_err_cnt > 0 or ok_count < total_q:
                run_status = "partial"
            else:
                run_status = "completed"

            model_runs.append(
                ModelRunResult(
                    model_id=provider.model_id,
                    model_name=provider.name,
                    status=run_status,  # type: ignore[arg-type]
                    accuracy=None if run_status == "failed" else accuracy,
                    execution_ms=total_ms,
                    error=first_error if run_status != "completed" else None,
                    accuracy_by_capability={} if run_status == "failed" else acc_by_cap,
                    provider=provider.provider,
                    actual_model_id=actual_model_used,
                    is_mock=(provider.provider == "mock"),
                    is_exploratory_router=(provider.model_id == "openrouter/free"),
                    rate_limited=rate_limited,
                    reasoning_config=reasoning_cfg_used,
                    total_tokens=total_tokens if has_token_counts else None,
                    total_questions=total_q,
                    scored_questions=scored_q,
                    correct_count=correct_cnt,
                    incorrect_count=incorrect_cnt,
                    format_error_count=fmt_err_cnt,
                    provider_error_count=prov_err_cnt,
                )
            )

        any_completed = any(m.status in ("completed", "partial") for m in model_runs)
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
            division=task.division,
            source_background_id=task.source_background_id,
            ground_truth_verified=task.ground_truth_verified,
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

    def evaluate_manual_submission(
        self,
        task: VisualTask,
        model_id: str,
        model_name: str,
        responses: dict[str, str],
    ) -> EvaluationResult:
        """Score manually submitted responses from external models (e.g. ChatGPT, Gemini UI)."""
        if not task.ground_truth_verified or task.annotation_verification_status == "draft":
            raise ValueError(
                "Task annotations are unverified. Verify generated-image annotations before scoring."
            )
        selected_questions = [q for q in task.questions if q.id in responses]
        if not selected_questions:
            raise ValueError("No matching question IDs provided in manual submission.")

        answers: list[ModelAnswer] = []
        scored_values: list[float] = []
        cap_scores: dict[str, list[float]] = {}

        for question in selected_questions:
            raw_resp = responses.get(question.id)
            score, is_correct, eval_status, err_cat = score_response(question, raw_resp)
            if score is not None:
                scored_values.append(score)
                cap_scores.setdefault(question.capability, []).append(score)

            answers.append(
                ModelAnswer(
                    question_id=question.id,
                    model_id=model_id,
                    response=raw_resp,
                    reference_answer=question.reference_answer,
                    score=score,
                    is_correct=is_correct,
                    scoring_method=question.scoring_method,
                    evaluation_status=eval_status,
                    execution_ms=0,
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
        correct_cnt = sum(1 for a in answers if a.is_correct is True)
        incorrect_cnt = sum(1 for a in answers if a.is_correct is False and a.error_category != "provider_error")
        fmt_err_cnt = sum(1 for a in answers if a.error_category == "format_error")
        run_result = ModelRunResult(
            model_id=model_id,
            model_name=model_name,
            status="completed",
            accuracy=accuracy,
            execution_ms=0,
            error=None,
            accuracy_by_capability=acc_by_cap,
            provider="manual_external",
            total_questions=len(selected_questions),
            scored_questions=len(scored_values),
            correct_count=correct_cnt,
            incorrect_count=incorrect_cnt,
            format_error_count=fmt_err_cnt,
            provider_error_count=0,
        )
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
            division=task.division,
            source_background_id=task.source_background_id,
            ground_truth_verified=task.ground_truth_verified,
        )
        return EvaluationResult(
            id=f"eval_{uuid.uuid4().hex[:12]}",
            status="completed",
            created_at=datetime.now(timezone.utc).isoformat(),
            task=task_summary,
            questions=selected_questions,
            models=[run_result],
            answers=answers,
        )
