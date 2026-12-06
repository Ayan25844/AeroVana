from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import io
from typing import Optional

from app.schemas.evaluation import (
    DivisionComparisonReport,
    DivisionComparisonRow,
    ErrorCategory,
    ErrorCategoryCount,
    EvaluationResult,
)
from app.schemas.task import VisualTask


def _resolve_division(ev: EvaluationResult, task_by_id: dict[str, VisualTask]) -> str:
    if ev.task.division in ("normal", "moderate", "difficult"):
        return ev.task.division
    task = task_by_id.get(ev.task.id)
    if task and task.division in ("normal", "moderate", "difficult"):
        return task.division
    # Fallback mapping from legacy difficulty when division is unset
    diff = ev.task.difficulty
    if diff == "easy":
        return "normal"
    if diff == "medium":
        return "moderate"
    return "difficult"


def _avg(vals: list[float]) -> Optional[float]:
    return round(sum(vals) / len(vals), 4) if vals else None


def build_division_report(
    all_tasks: list[VisualTask],
    all_evals: list[EvaluationResult],
) -> DivisionComparisonReport:
    """Aggregate real evaluation results across Normal, Moderate, and Difficult divisions."""
    task_by_id = {t.id: t for t in all_tasks}

    model_names: dict[str, str] = {}
    div_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    all_scores: dict[str, list[float]] = defaultdict(list)
    det_scores: dict[str, list[float]] = defaultdict(list)
    cnt_scores: dict[str, list[float]] = defaultdict(list)
    loc_scores: dict[str, list[float]] = defaultdict(list)
    occ_scores: dict[str, list[float]] = defaultdict(list)
    error_counts: Counter[ErrorCategory] = Counter()

    for ev in all_evals:
        division = _resolve_division(ev, task_by_id)
        q_map = {q.id: q for q in ev.questions}
        excluded_routers = {
            m.model_id for m in ev.models if m.is_exploratory_router or m.model_id == "openrouter/free"
        }
        for m in ev.models:
            if m.model_id in excluded_routers:
                continue
            model_names[m.model_id] = m.model_name

        for ans in ev.answers:
            if ans.model_id in excluded_routers:
                continue
            if ans.error_category is not None:
                error_counts[ans.error_category] += 1
            if ans.score is None:
                continue
            mid = ans.model_id
            all_scores[mid].append(ans.score)
            div_scores[mid][division].append(ans.score)

            q = q_map.get(ans.question_id)
            if q is not None:
                if q.answer_type == "boolean" and q.capability == "object_counting":
                    det_scores[mid].append(ans.score)
                elif q.answer_type == "count":
                    cnt_scores[mid].append(ans.score)
                elif q.answer_type == "spatial_relation":
                    loc_scores[mid].append(ans.score)
                if q.capability == "occlusion_visibility":
                    occ_scores[mid].append(ans.score)

    rows: list[DivisionComparisonRow] = []
    for mid, scores in all_scores.items():
        norm = _avg(div_scores[mid].get("normal", []))
        mod = _avg(div_scores[mid].get("moderate", []))
        diff = _avg(div_scores[mid].get("difficult", []))
        overall = _avg(scores)
        degradation = (
            round(norm - diff, 4) if (norm is not None and diff is not None) else None
        )
        rows.append(
            DivisionComparisonRow(
                model_id=mid,
                model_name=model_names.get(mid, mid),
                normal_accuracy=norm,
                moderate_accuracy=mod,
                difficult_accuracy=diff,
                overall_accuracy=overall,
                detection_accuracy=_avg(det_scores[mid]),
                counting_accuracy=_avg(cnt_scores[mid]),
                localization_accuracy=_avg(loc_scores[mid]),
                occlusion_accuracy=_avg(occ_scores[mid]),
                performance_degradation=degradation,
                sample_count=len(scores),
            )
        )

    rows.sort(
        key=lambda r: (
            r.overall_accuracy if r.overall_accuracy is not None else -1.0,
            r.sample_count,
        ),
        reverse=True,
    )
    for idx, row in enumerate(rows, start=1):
        row.rank = idx

    difficult_candidates = [r for r in rows if r.difficult_accuracy is not None]
    strongest = (
        max(difficult_candidates, key=lambda r: r.difficult_accuracy or -1.0)
        if difficult_candidates
        else None
    )

    return DivisionComparisonReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        strongest_difficult_model_id=strongest.model_id if strongest else None,
        strongest_difficult_model_name=strongest.model_name if strongest else None,
        is_demo_data=False,
        rows=rows,
        error_breakdown=[
            ErrorCategoryCount(category=cat, count=cnt)
            for cat, cnt in error_counts.most_common()
        ],
    )


def render_division_csv(report: DivisionComparisonReport) -> str:
    """Serialize the three-division comparison report as CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Rank",
            "Model ID",
            "Model Name",
            "Normal",
            "Moderate",
            "Difficult",
            "Overall",
            "Detection",
            "Counting",
            "Localization",
            "Occlusion",
            "Degradation (Normal-Difficult)",
            "Samples",
        ]
    )
    for r in report.rows:
        writer.writerow(
            [
                r.rank,
                r.model_id,
                r.model_name,
                r.normal_accuracy,
                r.moderate_accuracy,
                r.difficult_accuracy,
                r.overall_accuracy,
                r.detection_accuracy,
                r.counting_accuracy,
                r.localization_accuracy,
                r.occlusion_accuracy,
                r.performance_degradation,
                r.sample_count,
            ]
        )
    return buf.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_division_pdf(report: DivisionComparisonReport) -> bytes:
    """Generate a lightweight, valid PDF 1.4 summary report with zero extra dependencies."""
    lines = [
        "AeroVana Three-Division Benchmark Report",
        f"Generated: {report.generated_at}",
        f"Data Source: {'Demo' if report.is_demo_data else 'Live PostgreSQL Evaluations'}",
        f"Strongest in Difficult Division: {report.strongest_difficult_model_name or 'N/A'}",
        "",
        "Model | Normal | Moderate | Difficult | Overall | Degrad | Samples",
        "-" * 74,
    ]
    for r in report.rows:
        def _fmt(val: Optional[float]) -> str:
            return f"{val * 100:.1f}%" if val is not None else "N/A"

        lines.append(
            f"{r.model_id[:20]:20} | {_fmt(r.normal_accuracy):6} | "
            f"{_fmt(r.moderate_accuracy):8} | {_fmt(r.difficult_accuracy):9} | "
            f"{_fmt(r.overall_accuracy):7} | {_fmt(r.performance_degradation):6} | {r.sample_count}"
        )

    if report.error_breakdown:
        lines.append("")
        lines.append("Error Breakdown:")
        for err in report.error_breakdown:
            lines.append(f"  - {err.category}: {err.count}")

    stream_ops = ["BT", "/F1 10 Tf", "40 750 Td", "14 TL"]
    for idx, line in enumerate(lines):
        if idx == 0:
            stream_ops.append(f"({_pdf_escape(line)}) Tj")
        else:
            stream_ops.append(f"T* ({_pdf_escape(line)}) Tj")
    stream_ops.append("ET")
    content_bytes = "\n".join(stream_ops).encode("latin-1", errors="replace")

    objs: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(content_bytes)} >> stream\n".encode("ascii")
        + content_bytes
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)
