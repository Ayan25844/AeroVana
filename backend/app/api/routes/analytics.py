from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.repositories.evaluation_repository import EvaluationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.evaluation import (
    AccuracyBucket,
    AnalyticsSummary,
    AnalyticsTotals,
    CountBucket,
    DivisionComparisonReport,
    ErrorCategory,
    ErrorCategoryCount,
    ModelAccuracy,
    PerformanceBucket,
)
from app.services.evaluation import build_provider_registry
from app.services.reporting import (
    build_division_report,
    render_division_csv,
    render_division_pdf,
)


router = APIRouter(prefix="/analytics", tags=["analytics"])

CAPABILITY_LABELS = {
    "object_counting": "Object Counting",
    "spatial_reasoning": "Spatial Reasoning",
    "occlusion_visibility": "Occlusion & Visibility",
    "obstacle_identification": "Obstacle Identification",
    "cross_object_reasoning": "Cross-Object Reasoning",
    "mixed": "Mixed",
}


@router.get("/summary", response_model=AnalyticsSummary)
def get_analytics_summary(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    model_id: Optional[str] = Query(default=None),
) -> AnalyticsSummary:
    task_repo = TaskRepository()
    eval_repo = EvaluationRepository()
    registry = build_provider_registry()

    all_tasks = task_repo.list_all_tasks()
    all_evals = eval_repo.list_all()

    if from_date:
        from_key = from_date[:10] if len(from_date) == 10 else from_date
        all_tasks = [t for t in all_tasks if (t.created_at[:10] if len(from_date) == 10 else t.created_at) >= from_key]
        all_evals = [e for e in all_evals if (e.created_at[:10] if len(from_date) == 10 else e.created_at) >= from_key]
    if to_date:
        to_key = to_date[:10] if len(to_date) == 10 else to_date
        all_tasks = [t for t in all_tasks if (t.created_at[:10] if len(to_date) == 10 else t.created_at) <= to_key]
        all_evals = [e for e in all_evals if (e.created_at[:10] if len(to_date) == 10 else e.created_at) <= to_key]

    validated_tasks = sum(
        1 for t in all_tasks if t.validation and t.validation.status == "passed"
    )

    cap_dist_counter = Counter(t.config.capability for t in all_tasks)
    capability_distribution = [
        CountBucket(
            key=k,
            label=CAPABILITY_LABELS.get(k, k.replace("_", " ").title()),
            count=v,
        )
        for k, v in cap_dist_counter.items()
    ]

    # Aggregate real evaluation answers
    cap_scores: dict[str, list[float]] = defaultdict(list)
    diff_scores: dict[str, list[float]] = defaultdict(list)
    env_scores: dict[str, list[float]] = defaultdict(list)
    model_scores: dict[str, list[float]] = defaultdict(list)
    error_counts: Counter[ErrorCategory] = Counter()
    all_scored_values: list[float] = []
    run_accuracies: list[float] = []

    for ev in all_evals:
        q_map = {q.id: q for q in ev.questions}
        excluded_routers = {
            m.model_id for m in ev.models if m.is_exploratory_router or m.model_id == "openrouter/free"
        }
        for m in ev.models:
            if m.model_id in excluded_routers:
                continue
            if model_id and m.model_id != model_id:
                continue
            if m.accuracy is not None:
                run_accuracies.append(m.accuracy)

        for ans in ev.answers:
            if ans.model_id in excluded_routers:
                continue
            if model_id and ans.model_id != model_id:
                continue
            if ans.error_category is not None:
                error_counts[ans.error_category] += 1
            if ans.score is not None:
                all_scored_values.append(ans.score)
                model_scores[ans.model_id].append(ans.score)
                diff_scores[ev.task.difficulty].append(ans.score)
                env_scores[ev.task.environment].append(ans.score)
                q = q_map.get(ans.question_id)
                if q is not None:
                    cap_scores[q.capability].append(ans.score)

    overall_accuracy = (
        round(sum(all_scored_values) / len(all_scored_values), 4)
        if all_scored_values
        else None
    )

    accuracy_by_capability = [
        AccuracyBucket(
            key=k,
            label=CAPABILITY_LABELS.get(k, k.replace("_", " ").title()),
            accuracy=round(sum(vals) / len(vals), 4),
            sample_size=len(vals),
        )
        for k, vals in cap_scores.items()
    ]

    accuracy_by_difficulty = [
        AccuracyBucket(
            key=k,
            label=k.title(),
            accuracy=round(sum(vals) / len(vals), 4),
            sample_size=len(vals),
        )
        for k, vals in diff_scores.items()
    ]

    accuracy_by_environment = [
        AccuracyBucket(
            key=k,
            label=k.replace("_", " ").title(),
            accuracy=round(sum(vals) / len(vals), 4),
            sample_size=len(vals),
        )
        for k, vals in env_scores.items()
    ]

    model_comparison = [
        ModelAccuracy(
            model_id=mid,
            model_name=registry[mid].name if mid in registry else mid,
            accuracy=round(sum(vals) / len(vals), 4),
            sample_size=len(vals),
        )
        for mid, vals in model_scores.items()
    ]

    error_categories = [
        ErrorCategoryCount(category=cat, count=cnt)
        for cat, cnt in error_counts.items()
    ]

    # Performance distribution buckets over real run accuracies
    buckets = {"0-25%": 0, "25-50%": 0, "50-75%": 0, "75-100%": 0}
    for acc in run_accuracies:
        pct = acc * 100.0
        if pct < 25.0:
            buckets["0-25%"] += 1
        elif pct < 50.0:
            buckets["25-50%"] += 1
        elif pct < 75.0:
            buckets["50-75%"] += 1
        else:
            buckets["75-100%"] += 1

    performance_distribution = [
        PerformanceBucket(range=rng_label, count=cnt)
        for rng_label, cnt in buckets.items()
    ]

    return AnalyticsSummary(
        generated_at=datetime.now(timezone.utc).isoformat(),
        totals=AnalyticsTotals(
            tasks=len(all_tasks),
            validated_tasks=validated_tasks,
            evaluation_runs=len(all_evals),
            overall_accuracy=overall_accuracy,
        ),
        capability_distribution=capability_distribution,
        accuracy_by_capability=accuracy_by_capability,
        accuracy_by_difficulty=accuracy_by_difficulty,
        accuracy_by_environment=accuracy_by_environment,
        model_comparison=model_comparison,
        error_categories=error_categories,
        performance_distribution=performance_distribution,
        recent_tasks=task_repo.list_summaries(limit=10),
        recent_evaluations=eval_repo.list_summaries(limit=10),
    )


@router.get("/divisions", response_model=DivisionComparisonReport)
def get_division_comparison() -> DivisionComparisonReport:
    """Return model performance comparison across Normal, Moderate, and Difficult divisions."""
    task_repo = TaskRepository()
    eval_repo = EvaluationRepository()
    return build_division_report(task_repo.list_all_tasks(), eval_repo.list_all())


@router.get("/report.csv")
def download_division_report_csv() -> Response:
    """Download the three-division benchmark report as CSV."""
    task_repo = TaskRepository()
    eval_repo = EvaluationRepository()
    report = build_division_report(task_repo.list_all_tasks(), eval_repo.list_all())
    csv_body = render_division_csv(report)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="aerovana-division-report.csv"'},
    )


@router.get("/report.pdf")
def download_division_report_pdf() -> Response:
    """Download the three-division benchmark report as PDF."""
    task_repo = TaskRepository()
    eval_repo = EvaluationRepository()
    report = build_division_report(task_repo.list_all_tasks(), eval_repo.list_all())
    pdf_bytes = render_division_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="aerovana-division-report.pdf"'},
    )
