from __future__ import annotations

import json

import pytest

from app.schemas.nlp_scene import (
    NLPEnvironmentSpec,
    NLPSceneEntity,
    NLPSceneSpecification,
    NLPSpatialRelationship,
)
from app.schemas.scene import SceneConfig
from app.schemas.task import BoundingBox, NormalizedBoundingBox, NormalizedPoint, SceneEntity
from app.services.nlp_scene_parser import GeminiNLPSceneParser, NLPConfigError
from app.services.question_generator import QuestionGenerator
from app.services.task_pipeline import _build_agnes_prompt_from_nlp


def test_division_syncs_difficulty_consistently() -> None:
    assert SceneConfig(division="normal").difficulty == "easy"
    assert SceneConfig(division="moderate").difficulty == "medium"
    assert SceneConfig(division="difficult").difficulty == "hard"


def test_nlp_parser_missing_key_raises_config_error() -> None:
    parser = GeminiNLPSceneParser(api_key="")
    with pytest.raises(NLPConfigError, match="GEMINI_API_KEY"):
        parser.parse("Two people stranded on a flooded roof.")


def test_nlp_prompt_builder_respects_requested_entities_without_forcing_boat() -> None:
    human_only = NLPSceneSpecification(
        raw_description="Two people stranded on a rooftop.",
        entities=[
            NLPSceneEntity(
                instance_id="person_group_1",
                entity_class="human",
                quantity=2,
                situation="stranded on a rooftop",
                location_in_scene="rooftop",
            )
        ],
        environment=NLPEnvironmentSpec(setting="rural"),
        division="normal",
    )
    prompt = _build_agnes_prompt_from_nlp(human_only, "normal")
    assert "2 human" in prompt
    assert "rescue boat" not in prompt.lower()


def test_multi_entity_question_generation_for_verified_annotations() -> None:
    entities = [
        SceneEntity(
            id="human_1",
            object_class="human",
            bounding_box=BoundingBox(x=200, y=300, width=30, height=50),
            normalized_bounding_box=NormalizedBoundingBox(x=0.2, y=0.39, width=0.03, height=0.065),
            center=NormalizedPoint(x=0.215, y=0.422),
            visibility="partially_visible",
            occlusion="partial",
            ground_truth_verified=True,
        ),
        SceneEntity(
            id="animal_1",
            object_class="animal",
            bounding_box=BoundingBox(x=240, y=315, width=24, height=20),
            normalized_bounding_box=NormalizedBoundingBox(x=0.234, y=0.41, width=0.023, height=0.026),
            center=NormalizedPoint(x=0.246, y=0.423),
            visibility="visible",
            occlusion="none",
            ground_truth_verified=True,
        ),
    ]
    questions = QuestionGenerator().generate(entities, requested_capability="mixed", max_questions=6)
    assert len(questions) >= 5
    q_texts = " ".join(q.question for q in questions)
    assert "human" in q_texts
    assert "animal" in q_texts


def test_annotation_verification_lifecycle_and_scoring(isolated_db: str) -> None:
    import io
    from fastapi.testclient import TestClient
    import httpx
    from PIL import Image
    from app.main import create_app
    from app.repositories.task_repository import TaskRepository
    from app.schemas.task import SceneImage, VisualTask

    buf = io.BytesIO()
    Image.new("RGB", (1024, 768), color=(70, 90, 100)).save(buf, format="PNG")
    gen_dir = Path = __import__("app.core.config", fromlist=["get_settings"]).get_settings().generated_dir
    gen_dir.mkdir(parents=True, exist_ok=True)
    task_id = "task_verify_e2e"
    (gen_dir / f"{task_id}.png").write_bytes(buf.getvalue())

    unverified_task = VisualTask(
        id=task_id,
        status="completed",
        created_at="2026-12-06T00:00:00+00:00",
        description="Pending verification task",
        config=SceneConfig(use_real_background=True, division="normal", seed=1),
        image=SceneImage(url=f"http://localhost:8000/generated/{task_id}.png", width=1024, height=768),
        entities=[],
        questions=[],
        source_background_id="aifloodsense_0042",
        annotation_verification_status="pending_verification",
        lifecycle_stage="annotation_pending",
        ground_truth_verified=False,
    )
    TaskRepository().save(unverified_task, image_path=f"{task_id}.png")

    client = TestClient(create_app())

    # Unverified task must be blocked from manual/definitive scoring
    blocked = client.post(
        "/api/v1/evaluations/manual",
        json={
            "task_id": task_id,
            "model_id": "chatgpt-web",
            "model_name": "ChatGPT",
            "responses": {"q_1": "2"},
        },
    )
    assert blocked.status_code == 400
    assert "unverified" in blocked.json()["detail"].lower()

    # Verify annotations (two humans on rooftop)
    ver_resp = client.post(
        f"/api/v1/tasks/{task_id}/annotations",
        json={
            "status": "verified",
            "entities": [
                {
                    "object_class": "human",
                    "bounding_box": {"x": 420, "y": 170, "width": 20, "height": 28},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "stranded on rooftop",
                },
                {
                    "object_class": "human",
                    "bounding_box": {"x": 442, "y": 172, "width": 20, "height": 28},
                    "visibility": "visible",
                    "occlusion": "none",
                    "situation": "stranded on rooftop",
                },
            ],
        },
    )
    assert ver_resp.status_code == 200
    verified = ver_resp.json()
    assert verified["ground_truth_verified"] is True
    assert verified["annotation_verification_status"] == "verified"
    assert verified["lifecycle_stage"] == "benchmark_ready"
    assert len(verified["entities"]) == 2
    assert len(verified["questions"]) >= 3

    # Now manual scoring succeeds
    q1_id = verified["questions"][0]["id"]
    q1_ans = verified["questions"][0]["reference_answer"]
    eval_resp = client.post(
        "/api/v1/evaluations/manual",
        json={
            "task_id": task_id,
            "model_id": "chatgpt-web",
            "model_name": "ChatGPT",
            "responses": {q1_id: q1_ans},
        },
    )
    assert eval_resp.status_code == 201
    assert eval_resp.json()["models"][0]["accuracy"] == 1.0
