from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
from PIL import Image
import pytest

from app.main import create_app
from app.providers.image.agnes_image_provider import (
    AgnesConfigError,
    AgnesEditResult,
    AgnesImageProvider,
)
from app.renderers.difficulty_transforms import apply_difficulty_transforms
from app.services.task_pipeline import TaskPipeline
from app.storage.image_storage import ImageStorage
from app.schemas.evaluation import (
    EvaluationResult,
    ModelAnswer,
    ModelRunResult,
)
from app.schemas.scene import SceneConfig, default_transform_for_division
from app.schemas.task import (
    BoundingBox,
    NormalizedBoundingBox,
    NormalizedPoint,
    SceneEntity,
    TaskSummary,
    VisualQuestion,
    VisualTask,
)
from app.services.evaluation import EvaluationService, compute_bbox_iou, score_response
from app.services.question_generator import QuestionGenerator
from app.services.reporting import (
    build_division_report,
    render_division_csv,
    render_division_pdf,
)


def _sample_boat_entity() -> SceneEntity:
    return SceneEntity(
        id="rescue_boat_1",
        object_class="rescue_boat",
        bounding_box=BoundingBox(x=500.0, y=300.0, width=80.0, height=40.0),
        normalized_bounding_box=NormalizedBoundingBox(x=0.5, y=0.375, width=0.08, height=0.05),
        center=NormalizedPoint(x=0.54, y=0.4),
        visibility="partially_visible",
        occlusion="partial",
        visibility_ratio=0.82,
        ground_truth_verified=False,
    )


def test_difficulty_transforms_preserve_dimensions() -> None:
    img = Image.new("RGB", (1024, 768), color=(80, 110, 120))
    for div in ("normal", "moderate", "difficult"):
        cfg = default_transform_for_division(div)  # type: ignore[arg-type]
        out = apply_difficulty_transforms(img, cfg, seed=42)
        assert out.size == (1024, 768)
        assert out.mode == "RGB"


def test_question_templates_and_iou_uncertainty_scoring() -> None:
    entity = _sample_boat_entity()
    qgen = QuestionGenerator()
    questions = qgen.generate([entity], requested_capability="mixed", max_questions=5)
    assert len(questions) == 5

    # IoU scoring for localization
    loc_q = next(q for q in questions if q.answer_type == "spatial_relation")
    exact_score, exact_ok, _, _ = score_response(
        loc_q, json.dumps({"x": 0.5, "y": 0.375, "width": 0.08, "height": 0.05})
    )
    assert exact_score == 1.0 and exact_ok is True

    far_score, far_ok, _, err_cat = score_response(
        loc_q, json.dumps({"x": 0.05, "y": 0.05, "width": 0.08, "height": 0.05})
    )
    assert far_score == 0.0 and far_ok is False and err_cat == "spatial_misjudgment"
    assert compute_bbox_iou((0.0, 0.0, 0.2, 0.2), (0.0, 0.0, 0.2, 0.2)) == 1.0

    # Uncertainty handling & unscorable questions
    unc_score, unc_ok, unc_status, _ = score_response(loc_q, "uncertain")
    assert unc_score is None and unc_ok is None and unc_status == "manual_review"

    unscorable_q = loc_q.model_copy(update={"is_scorable": False})
    u_score, _, u_status, _ = score_response(unscorable_q, "anything")
    assert u_score is None and u_status == "manual_review"


def test_manual_submission_and_three_division_reporting() -> None:
    entity = _sample_boat_entity().model_copy(update={"ground_truth_verified": True})
    questions = QuestionGenerator().generate([entity], max_questions=5)
    tasks: list[VisualTask] = []
    evals: list[EvaluationResult] = []
    svc = EvaluationService()

    for idx, div in enumerate(("normal", "moderate", "difficult")):
        task = VisualTask(
            id=f"task_{div}_{idx}",
            status="completed",
            created_at="2026-12-06T00:00:00+00:00",
            description=f"{div} task",
            config=SceneConfig(division=div),  # type: ignore[arg-type]
            entities=[entity],
            questions=questions,
            division=div,  # type: ignore[arg-type]
            annotation_verification_status="verified",
            lifecycle_stage="benchmark_ready",
            ground_truth_verified=True,
        )
        tasks.append(task)

        # Model A gets all right in normal/moderate, misses 1 in difficult
        ans_a = {q.id: q.reference_answer for q in questions}
        if div == "difficult":
            ans_a[questions[0].id] = "999"
        evals.append(svc.evaluate_manual_submission(task, "model-a", "Model A", ans_a))

        # Model B gets fewer right in difficult
        ans_b = {q.id: q.reference_answer for q in questions}
        if div in ("moderate", "difficult"):
            ans_b[questions[0].id] = "999"
            ans_b[questions[1].id] = "false" if questions[1].reference_answer == "true" else "true"
        evals.append(svc.evaluate_manual_submission(task, "model-b", "Model B", ans_b))

    report = build_division_report(tasks, evals)
    assert report.is_demo_data is False
    assert report.strongest_difficult_model_id == "model-a"
    assert len(report.rows) == 2
    assert report.rows[0].model_id == "model-a"
    assert report.rows[0].rank == 1
    assert report.rows[0].performance_degradation is not None

    csv_text = render_division_csv(report)
    assert "Normal,Moderate,Difficult,Overall" in csv_text
    assert "model-a" in csv_text

    pdf_bytes = render_division_pdf(report)
    assert pdf_bytes.startswith(b"%PDF-1.4")


def test_manual_submission_rejected_for_unverified_and_draft_tasks() -> None:
    entity = _sample_boat_entity()
    questions = QuestionGenerator().generate([entity], max_questions=5)
    svc = EvaluationService()
    responses = {q.id: q.reference_answer for q in questions}

    unverified_task = VisualTask(
        id="task_unverified_guard",
        status="completed",
        created_at="2026-12-06T00:00:00+00:00",
        description="Unverified task",
        config=SceneConfig(division="normal"),
        entities=[entity],
        questions=questions,
        division="normal",
        annotation_verification_status="pending_verification",
        lifecycle_stage="annotation_pending",
        ground_truth_verified=False,
    )
    with pytest.raises(ValueError, match="unverified"):
        svc.evaluate_manual_submission(unverified_task, "model-a", "Model A", responses)

    draft_task = unverified_task.model_copy(
        update={
            "id": "task_draft_guard",
            "annotation_verification_status": "draft",
        }
    )
    with pytest.raises(ValueError, match="unverified"):
        svc.evaluate_manual_submission(draft_task, "model-a", "Model A", responses)


def test_backgrounds_endpoint_lists_curated_catalog() -> None:
    app = create_app()
    client = TestClient(app)
    resp = client.get("/api/v1/backgrounds?limit=5")
    assert resp.status_code == 200
    items = resp.json()
    assert isinstance(items, list)
    assert len(items) <= 5
    if items:
        assert "background_id" in items[0]
        assert items[0]["compositing_approved"] is False


def test_agnes_pipeline_auto_background_no_fake_gt_and_no_geometric_fallback(
    isolated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings
    from app.datasets.background_metadata import (
        BackgroundMetadata,
        BackgroundMetadataCatalog,
        MaskMetrics,
    )

    datasets_dir = tmp_path / "datasets"
    curated_dir = datasets_dir / "curated"
    curated_dir.mkdir(parents=True, exist_ok=True)
    bg_path = curated_dir / "bg_01.jpg"
    Image.new("RGB", (1024, 768), color=(50, 90, 110)).save(bg_path, format="JPEG")
    catalog = BackgroundMetadataCatalog(
        generated_at="2026-12-06T00:00:00+00:00",
        manifest_path=str(curated_dir / "manifest.json"),
        total_backgrounds=1,
        entries=[
            BackgroundMetadata(
                background_id="bg_test_01",
                source_dataset="aifloodsense",
                original_filename="bg_01.jpg",
                local_path=str(bg_path),
                image_exists=True,
                width=1024,
                height=768,
                sha256="sha_bg_01",
                licence_name="CC BY 4.0",
                mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.45),
                environment_type="agricultural",
                camera_view="top_down",
                flood_severity="medium",
            )
        ],
    )
    catalog.save(curated_dir / "background_metadata.json")
    monkeypatch.setenv("AEROVANA_DATASETS_DIR", str(datasets_dir))
    get_settings.cache_clear()
    buf = io.BytesIO()
    Image.new("RGB", (1024, 768), color=(90, 115, 120)).save(buf, format="PNG")
    fake_png = buf.getvalue()

    class _StubAgnesProvider:
        def edit_image(self, request):
            return AgnesEditResult(
                image_bytes=fake_png,
                image_format="PNG",
                width=1024,
                height=768,
                model_id="agnes-image-2.5-flash",
                prompt=request.prompt,
                input_filename=request.image_path.name,
                generated_at="2026-12-06T00:00:00+00:00",
                response_metadata={},
            )

    def _mock_supa(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"Key": "ok"})
        return httpx.Response(200, content=fake_png)

    storage = ImageStorage(
        generated_dir=tmp_path / "gen",
        supabase_url="https://testproject.supabase.co",
        service_role_key="srv-key",
        http_client=httpx.Client(transport=httpx.MockTransport(_mock_supa)),
    )
    pipeline = TaskPipeline(image_storage=storage, agnes_provider=_StubAgnesProvider())  # type: ignore[arg-type]

    task, _ = pipeline.generate_task(
        SceneConfig(use_real_background=True, division="normal", seed=2026)
    )
    assert task.source_background_id is not None
    assert task.image_generation_provider == "agnes-image-2.5-flash"
    assert task.ground_truth_verified is False
    assert task.annotation_verification_status == "pending_verification"
    # Never fabricate rescue_boat_1 annotations before verification
    assert task.entities == []
    assert task.questions == []

    # Unverified generated-image task cannot be definitively scored
    svc = EvaluationService()
    with pytest.raises(ValueError, match="unverified"):
        svc.evaluate_task(task, tmp_path / "gen" / f"{task.id}.png", ["mock-vision-v1"])

    # Failure in Agnes must raise, never silently fall back to geometric rendering
    failing_pipeline = TaskPipeline(
        image_storage=storage,
        agnes_provider=AgnesImageProvider(api_key=""),
    )
    with pytest.raises(AgnesConfigError, match="AGNES_API_KEY"):
        failing_pipeline.generate_task(
            SceneConfig(use_real_background=True, division="moderate", seed=2026)
        )
