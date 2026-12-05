from __future__ import annotations

from app.providers.vision.gemini_provider import GeminiVisionProvider
from app.schemas.scene import SceneConfig
from app.schemas.task import VisualQuestion
from app.services.evaluation import (
    EvaluationService,
    build_provider_registry,
    score_response,
)
from app.services.task_pipeline import TaskPipeline


def test_deterministic_scoring_rules() -> None:
    q_count = VisualQuestion(
        id="q_1",
        question="How many people?",
        capability="object_counting",
        reference_answer="3",
        evidence_entity_ids=["person_1"],
        answer_type="count",
        scoring_method="exact_match",
    )
    assert score_response(q_count, "3")[:3] == (1.0, True, "scored")
    assert score_response(q_count, "2")[:3] == (0.0, False, "scored")
    assert score_response(q_count, "there are several")[:3] == (None, None, "manual_review")

    q_bool = VisualQuestion(
        id="q_2",
        question="Is it obscured?",
        capability="occlusion_visibility",
        reference_answer="true",
        evidence_entity_ids=["person_1"],
        answer_type="boolean",
        scoring_method="exact_match",
    )
    assert score_response(q_bool, "Yes")[:3] == (1.0, True, "scored")
    assert score_response(q_bool, "false")[:3] == (0.0, False, "scored")

    q_spatial = VisualQuestion(
        id="q_3",
        question="Left or right?",
        capability="spatial_reasoning",
        reference_answer="left",
        evidence_entity_ids=["person_1", "building_1"],
        answer_type="spatial_relation",
        scoring_method="normalized_text",
    )
    assert score_response(q_spatial, "To the left")[:3] == (1.0, True, "scored")
    assert score_response(q_spatial, "right")[:3] == (0.0, False, "scored")


def test_evaluation_mock_and_unconfigured_gemini(isolated_db: str) -> None:
    pipeline = TaskPipeline()
    task, image_path = pipeline.generate_task(SceneConfig(seed=888, capability="mixed"))

    registry = build_provider_registry()
    registry["gemini-2.5-flash"] = GeminiVisionProvider(model_id="gemini-2.5-flash", api_key="")
    service = EvaluationService(registry=registry)
    result = service.evaluate_task(
        task=task,
        image_path=image_path,
        model_ids=["mock-vision-v1", "mock-vision-noisy", "gemini-2.5-flash"],
    )

    assert len(result.models) == 3
    by_id = {m.model_id: m for m in result.models}

    assert by_id["mock-vision-v1"].status == "completed"
    assert by_id["mock-vision-v1"].accuracy is not None
    assert by_id["mock-vision-noisy"].status == "completed"
    assert by_id["gemini-2.5-flash"].status == "failed"
    assert "GEMINI_API_KEY" in (by_id["gemini-2.5-flash"].error or "")
