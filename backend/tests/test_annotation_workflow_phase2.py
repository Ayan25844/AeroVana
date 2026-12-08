from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.main import create_app
from app.repositories.task_repository import TaskRepository
from app.schemas.scene import SceneConfig
from app.schemas.task import SceneImage, VisualTask
from app.services.agnes_annotation_proposer import (
    AnnotationProposalResult,
    ProposedDetection,
    _rects_overlap,
    compute_non_overlapping_label_rects,
)


def _seed_pending_task(task_id: str = "task_phase2_e2e") -> VisualTask:
    buf = io.BytesIO()
    Image.new("RGB", (1024, 768), color=(60, 80, 95)).save(buf, format="PNG")
    gen_dir = get_settings().generated_dir
    gen_dir.mkdir(parents=True, exist_ok=True)
    (gen_dir / f"{task_id}.png").write_bytes(buf.getvalue())

    task = VisualTask(
        id=task_id,
        status="completed",
        created_at="2026-12-06T00:00:00+00:00",
        description="Two stranded humans and a rescue vessel in floodwater.",
        config=SceneConfig(use_real_background=True, division="normal", seed=42),
        image=SceneImage(url=f"http://localhost:8000/generated/{task_id}.png", width=1024, height=768),
        entities=[],
        questions=[],
        source_background_id="aifloodsense_0042",
        annotation_verification_status="pending_verification",
        lifecycle_stage="annotation_pending",
        ground_truth_verified=False,
    )
    TaskRepository().save(task, image_path=f"{task_id}.png")
    return task


def test_non_overlapping_label_rects_for_nearby_objects() -> None:
    detections = [
        ProposedDetection(
            object_id="human_1",
            object_class="human",
            bounding_box=[0.10, 0.40, 0.12, 0.43],
            visibility="partial",
            confidence=0.80,
        ),
        ProposedDetection(
            object_id="human_2",
            object_class="human",
            bounding_box=[0.11, 0.405, 0.13, 0.435],
            visibility="partial",
            confidence=0.75,
        ),
        ProposedDetection(
            object_id="rescue_vessel_1",
            object_class="rescue_vessel",
            bounding_box=[0.08, 0.39, 0.14, 0.45],
            visibility="full",
            confidence=0.95,
        ),
    ]
    rects = compute_non_overlapping_label_rects(detections, width=1024, height=768)
    assert len(rects) == 3
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not _rects_overlap(rects[i], rects[j]), f"Labels {i} and {j} overlap: {rects[i]} vs {rects[j]}"
    # Bounding boxes themselves remain unchanged
    assert detections[0].bounding_box == [0.10, 0.40, 0.12, 0.43]
    assert detections[1].bounding_box == [0.11, 0.405, 0.13, 0.435]


def test_propose_draft_stable_ids_approval_and_scoring_guard(
    isolated_db: str, monkeypatch
) -> None:
    task = _seed_pending_task("task_phase2_flow")
    client = TestClient(create_app())

    def fake_propose(self, image_path: Path, context: str | None = None) -> AnnotationProposalResult:
        return AnnotationProposalResult(
            image_path=str(image_path),
            image_width=1024,
            image_height=768,
            model_id="agnes-3.0-flash",
            detections=[
                ProposedDetection(
                    object_id="human_1",
                    object_class="human",
                    bounding_box=[0.10, 0.40, 0.14, 0.46],
                    visibility="partial",
                    confidence=0.82,
                    notes="on boat",
                ),
                ProposedDetection(
                    object_id="human_2",
                    object_class="human",
                    bounding_box=[0.15, 0.40, 0.19, 0.46],
                    visibility="full",
                    confidence=0.88,
                ),
                ProposedDetection(
                    object_id="rescue_vessel_1",
                    object_class="rescue_vessel",
                    bounding_box=[0.08, 0.38, 0.22, 0.48],
                    visibility="full",
                    confidence=0.95,
                ),
            ],
            generated_at="2026-12-06T00:00:00+00:00",
        )

    monkeypatch.setattr(
        "app.services.agnes_annotation_proposer.AgnesAnnotationProposer.propose",
        fake_propose,
    )

    # 1. Generate AI proposals: remains pending & unverified, no questions generated
    prop_resp = client.post(f"/api/v1/tasks/{task.id}/annotations/propose", json={})
    assert prop_resp.status_code == 200
    proposed = prop_resp.json()
    assert proposed["ground_truth_verified"] is False
    assert proposed["annotation_verification_status"] == "pending_verification"
    assert proposed["entities"] == []
    assert proposed["questions"] == []
    assert len(proposed["ai_proposals"]["detections"]) == 3

    # 2. Save draft after deleting human_1 and editing rescue_vessel_1 -> human_2 ID must stay human_2!
    draft_resp = client.put(
        f"/api/v1/tasks/{task.id}/annotations/draft",
        json={
            "entities": [
                {
                    "id": "human_2",
                    "object_class": "human",
                    "bounding_box": {"x": 154, "y": 307, "width": 41, "height": 46},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "standing in boat",
                },
                {
                    "id": "rescue_vessel_1",
                    "object_class": "rescue_vessel",
                    "bounding_box": {"x": 82, "y": 292, "width": 144, "height": 77},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "orange rescue boat",
                },
            ]
        },
    )
    assert draft_resp.status_code == 200
    drafted = draft_resp.json()
    assert drafted["ground_truth_verified"] is False
    assert drafted["annotation_verification_status"] == "draft"
    assert drafted["lifecycle_stage"] == "annotation_pending"
    assert drafted["entities"] == []
    assert drafted["questions"] == []
    assert [e["id"] for e in drafted["draft_annotations"]] == ["human_2", "rescue_vessel_1"]

    # Reload via GET confirms draft persisted and ai_proposals remained intact
    reloaded = client.get(f"/api/v1/tasks/{task.id}").json()
    assert reloaded["annotation_verification_status"] == "draft"
    assert [e["id"] for e in reloaded["draft_annotations"]] == ["human_2", "rescue_vessel_1"]
    assert reloaded["draft_annotations"][0]["attributes"]["situation"] == "standing in boat"
    assert len(reloaded["ai_proposals"]["detections"]) == 3

    # 3. Scoring is blocked while in draft state
    blocked_eval = client.post(
        "/api/v1/evaluations/run",
        json={"task_id": task.id, "model_ids": ["mock-vision-v1"], "question_ids": None},
    )
    assert blocked_eval.status_code == 400
    assert "unverified" in blocked_eval.json()["detail"].lower()

    # 4. Explicit human approval verifies ground truth, generates questions, and passes TaskValidator
    approve_resp = client.post(
        f"/api/v1/tasks/{task.id}/annotations",
        json={
            "status": "verified",
            "entities": [
                {
                    "id": "human_2",
                    "object_class": "human",
                    "bounding_box": {"x": 154, "y": 307, "width": 41, "height": 46},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "standing in boat",
                },
                {
                    "id": "rescue_vessel_1",
                    "object_class": "rescue_vessel",
                    "bounding_box": {"x": 82, "y": 292, "width": 144, "height": 77},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "orange rescue boat",
                },
            ],
        },
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["ground_truth_verified"] is True
    assert approved["annotation_verification_status"] == "verified"
    assert approved["lifecycle_stage"] == "benchmark_ready"
    assert [e["id"] for e in approved["entities"]] == ["human_2", "rescue_vessel_1"]
    assert len(approved["questions"]) >= 3
    assert approved["validation"]["status"] == "passed"

    # 5. Scoring now succeeds
    q1 = approved["questions"][0]
    eval_resp = client.post(
        "/api/v1/evaluations/manual",
        json={
            "task_id": task.id,
            "model_id": "chatgpt-web",
            "model_name": "ChatGPT",
            "responses": {q1["id"]: q1["reference_answer"]},
        },
    )
    assert eval_resp.status_code == 201
    assert eval_resp.json()["models"][0]["accuracy"] == 1.0


def test_approved_submerged_humans_generate_questions_and_pass_validation(
    isolated_db: str,
) -> None:
    task = _seed_pending_task("task_130e655b810e")
    client = TestClient(create_app())

    # Unapproved draft with submerged humans must NOT generate questions
    draft_resp = client.put(
        f"/api/v1/tasks/{task.id}/annotations/draft",
        json={
            "entities": [
                {
                    "id": "human_1",
                    "object_class": "human",
                    "bounding_box": {"x": 307, "y": 656, "width": 23, "height": 33},
                    "visibility": "submerged",
                    "occlusion": "none",
                },
                {
                    "id": "human_2",
                    "object_class": "human",
                    "bounding_box": {"x": 487, "y": 672, "width": 25, "height": 28},
                    "visibility": "submerged",
                    "occlusion": "none",
                },
            ]
        },
    )
    assert draft_resp.status_code == 200
    assert draft_resp.json()["questions"] == []

    # Explicit human approval generates count, location, and submerged visibility questions
    approve_resp = client.post(
        f"/api/v1/tasks/{task.id}/annotations",
        json={
            "status": "verified",
            "entities": [
                {
                    "id": "human_1",
                    "object_class": "human",
                    "bounding_box": {"x": 307, "y": 656, "width": 23, "height": 33},
                    "visibility": "submerged",
                    "occlusion": "none",
                },
                {
                    "id": "human_2",
                    "object_class": "human",
                    "bounding_box": {"x": 487, "y": 672, "width": 25, "height": 28},
                    "visibility": "submerged",
                    "occlusion": "none",
                },
            ],
        },
    )
    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["lifecycle_stage"] == "benchmark_ready"
    assert approved["validation"]["status"] == "passed"
    questions = approved["questions"]
    assert len(questions) == 5

    count_q = next(q for q in questions if "how many visible human" in q["question"].lower())
    assert count_q["reference_answer"] == "2"
    assert count_q["evidence_entity_ids"] == ["human_1", "human_2"]

    locate_q = next(q for q in questions if "normalized bounding box" in q["question"].lower())
    assert locate_q["evidence_entity_ids"] == ["human_1"]

    vis_q = next(q for q in questions if "visibility status" in q["question"].lower())
    assert vis_q["reference_answer"] == "submerged"
    assert vis_q["evidence_entity_ids"] == ["human_1"]

    occ_q = next(q for q in questions if "partially occluded or submerged" in q["question"].lower())
    assert occ_q["reference_answer"] == "true"
    assert occ_q["evidence_entity_ids"] == ["human_1"]


def test_zero_generated_questions_still_fails_validation(isolated_db: str) -> None:
    task = _seed_pending_task("task_zero_q_fail")
    client = TestClient(create_app())

    # no_target_visible produces 0 questions and must fail sufficient_evidence validation
    resp = client.post(
        f"/api/v1/tasks/{task.id}/annotations",
        json={"status": "no_target_visible", "entities": []},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["questions"] == []
    assert data["validation"]["status"] == "failed"
    checks = {c["id"]: c for c in data["validation"]["checks"]}
    assert checks["sufficient_evidence"]["status"] == "failed"
    assert "no questions generated" in checks["sufficient_evidence"]["detail"].lower()


def test_generate_task_pending_validation_proposals_and_three_divisions(
    isolated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pytest
    from app.datasets.background_metadata import (
        BackgroundMetadata,
        BackgroundMetadataCatalog,
        MaskMetrics,
    )
    from app.providers.image.agnes_image_provider import AgnesEditResult
    from app.services.question_generator import QuestionGenerator
    from app.services.task_pipeline import TaskPipeline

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
    Image.new("RGB", (1024, 768), color=(70, 95, 110)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    class StubAgnesImage:
        def edit_image(self, request):
            return AgnesEditResult(
                image_bytes=png_bytes,
                image_format="PNG",
                width=1024,
                height=768,
                model_id="agnes-image-2.5-flash",
                prompt=request.prompt,
                input_filename=request.image_path.name,
                generated_at="2026-12-06T00:00:00+00:00",
                response_metadata={},
            )

    class StubProposer:
        def propose(self, image_path: Path, context: str | None = None) -> AnnotationProposalResult:
            return AnnotationProposalResult(
                image_path=str(image_path),
                image_width=1024,
                image_height=768,
                model_id="agnes-3.0-flash",
                detections=[
                    ProposedDetection(
                        object_id="human_1",
                        object_class="human",
                        bounding_box=[0.40, 0.41, 0.43, 0.45],
                        visibility="full",
                        confidence=0.9,
                    )
                ],
                generated_at="2026-12-06T00:00:00+00:00",
            )

    pipeline = TaskPipeline(
        agnes_provider=StubAgnesImage(),  # type: ignore[arg-type]
        annotation_proposer=StubProposer(),  # type: ignore[arg-type]
    )
    for div in ("normal", "moderate", "difficult"):
        task, _ = pipeline.generate_task(
            SceneConfig(use_real_background=True, division=div, seed=11)  # type: ignore[arg-type]
        )
        assert task.lifecycle_stage == "annotation_pending"
        assert task.ground_truth_verified is False
        assert task.entities == []
        assert task.questions == []
        assert task.ai_proposals is not None
        assert len(task.ai_proposals.detections) == 1
        assert task.validation is not None
        # Pending annotation tasks must be "pending", not falsely marked "failed"
        assert task.validation.status == "pending"
        checks = {c.id: c for c in task.validation.checks}
        assert checks["sufficient_evidence"].status == "pending"

    # Empty verified entities must be rejected (HTTP 400)
    client = TestClient(create_app())
    empty_resp = client.post(
        f"/api/v1/tasks/{task.id}/annotations",
        json={"status": "verified", "entities": []},
    )
    assert empty_resp.status_code == 400

    # QuestionGenerator.generate_strict raises explanatory error when 0 questions produced
    with pytest.raises(ValueError, match="zero questions"):
        from app.schemas.task import BoundingBox, NormalizedBoundingBox, NormalizedPoint, SceneEntity

        QuestionGenerator().generate_strict(
            [
                SceneEntity(
                    id="unknown_1",
                    object_class="unknown_class",
                    bounding_box=BoundingBox(x=10, y=10, width=20, height=20),
                    normalized_bounding_box=NormalizedBoundingBox(x=0.01, y=0.01, width=0.02, height=0.02),
                    center=NormalizedPoint(x=0.02, y=0.02),
                    visibility="visible",
                    occlusion="none",
                    ground_truth_verified=True,
                )
            ]
        )
