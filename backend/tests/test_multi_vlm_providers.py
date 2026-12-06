from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
from PIL import Image

from app.core.config import get_settings
from app.providers.vision.catalogue import get_model_catalogue
from app.providers.vision.gemini_provider import GeminiVisionProvider
from app.providers.vision.groq_provider import GroqVisionProvider
from app.providers.vision.openrouter_provider import OpenRouterVisionProvider
from app.schemas.scene import SceneConfig
from app.schemas.task import (
    BoundingBox,
    NormalizedBoundingBox,
    NormalizedPoint,
    SceneEntity,
    SceneImage,
    VisualQuestion,
    VisualTask,
)
from app.services.evaluation import EvaluationService, build_provider_registry, list_provider_infos


def _sample_image_and_task(tmp_path: Path) -> tuple[Path, VisualTask]:
    img_path = tmp_path / "task_vlm.png"
    Image.new("RGB", (640, 480), color=(50, 75, 95)).save(img_path, format="PNG")
    entity = SceneEntity(
        id="secret_entity_human_1",
        object_class="human",
        bounding_box=BoundingBox(x=100, y=120, width=40, height=60),
        normalized_bounding_box=NormalizedBoundingBox(x=0.156, y=0.25, width=0.062, height=0.125),
        center=NormalizedPoint(x=0.187, y=0.312),
        visibility="visible",
        occlusion="none",
        ground_truth_verified=True,
    )
    q1 = VisualQuestion(
        id="q_1",
        question="How many visible human instances are in this flood scene?",
        capability="object_counting",
        reference_answer="1",
        human_readable_answer="1 visible human",
        evidence_entity_ids=["secret_entity_human_1"],
        answer_type="count",
        scoring_method="exact_match",
    )
    task = VisualTask(
        id="task_vlm_eval",
        status="completed",
        created_at="2026-12-06T00:00:00+00:00",
        description="Flood scene with one person",
        config=SceneConfig(use_real_background=True, division="normal", seed=7),
        image=SceneImage(url="http://localhost:8000/generated/task_vlm.png", width=640, height=480),
        entities=[entity],
        questions=[q1],
        source_background_id="aifloodsense_0042",
        annotation_verification_status="verified",
        lifecycle_stage="benchmark_ready",
        ground_truth_verified=True,
    )
    return img_path, task


def test_catalogue_and_provider_registration(monkeypatch) -> None:
    monkeypatch.setenv("AEROVANA_GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
    get_settings.cache_clear()
    catalogue = get_model_catalogue()
    tiers = {m.tier for m in catalogue if not m.is_mock}
    assert {"frontier", "mid_tier", "lightweight"}.issubset(tiers)
    assert all(m.supports_image_input for m in catalogue)

    registry = build_provider_registry()
    assert "meta-llama/llama-4-scout-17b-16e-instruct" not in registry
    assert "qwen/qwen3.8-27b" not in registry
    assert "google/gemma-4-31b-it:free" not in registry
    assert "google/gemma-4-26b-a4b-it:free" not in registry
    assert "nvidia/nemotron-3.5-super-vl:free" in registry
    assert "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free" in registry
    assert "openrouter/free" in registry
    assert "gemini-3.5-flash-lite" in registry
    assert "gemma-4-31b-it" in registry
    assert "gemma-4-26b-a4b-it" in registry
    assert "gemini-2.5-flash-lite" not in registry
    assert "mock-vision-v1" in registry

    infos = list_provider_infos(registry)
    real_infos = [i for i in infos if not i.is_mock]
    assert all(i.status == "api_key_missing" for i in real_infos)
    by_id = {i.model_id: i for i in infos}
    assert "qwen/qwen3.8-27b" not in by_id
    assert by_id["nvidia/nemotron-3.5-super-vl:free"].free_tier_status == "zero_cost_model"
    assert by_id["gemini-3.5-flash-lite"].free_tier_status == "free_tier_account_access"
    assert by_id["gemma-4-31b-it"].free_tier_status == "free_tier_account_access"
    assert by_id["gemma-4-26b-a4b-it"].free_tier_status == "free_tier_account_access"
    assert by_id["gemma-4-31b-it"].provider == "google_gemini"
    assert by_id["gemma-4-26b-a4b-it"].provider == "google_gemini"
    assert by_id["gemma-4-26b-a4b-it"].name == "Google Gemma 4 26B A4B (Direct)"
    assert by_id["gemini-3.5-flash-lite"].data_use_disclosure is not None
    assert by_id["openrouter/free"].is_exploratory_router is True
    assert by_id["nvidia/nemotron-3.5-super-vl:free"].is_exploratory_router is False
    mock_infos = [i for i in infos if i.is_mock]
    assert all(i.status == "available" for i in mock_infos)


def test_partial_credentials_only_enable_configured_provider(monkeypatch) -> None:
    monkeypatch.setenv("AEROVANA_GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or_test_only")
    get_settings.cache_clear()
    infos = {i.model_id: i for i in list_provider_infos()}
    # Key present -> configured but unverified, never falsely marked as verified/fully available
    assert "qwen/qwen3.8-27b" not in infos
    assert infos["nvidia/nemotron-3.5-super-vl:free"].status == "api_key_configured_unverified"
    assert infos["gemini-3.5-flash-lite"].status == "api_key_missing"
    assert infos["gemma-4-26b-a4b-it"].status == "api_key_missing"


def test_paid_and_unknown_models_blocked_by_free_only_policy(tmp_path: Path) -> None:
    img_path, task = _sample_image_and_task(tmp_path)
    called = False

    def fail_if_called(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    groq_paid = GroqVisionProvider(
        model_id="qwen/qwen3.8-27b",
        api_key="gsk_test",
        http_client=httpx.Client(transport=httpx.MockTransport(fail_if_called)),
    )
    unknown_cost = OpenRouterVisionProvider(
        model_id="openai/gpt-4o",
        api_key="or_test",
        http_client=httpx.Client(transport=httpx.MockTransport(fail_if_called)),
    )
    setattr(unknown_cost, "free_tier_status", "unknown_pricing")

    service = EvaluationService(
        registry={groq_paid.model_id: groq_paid, unknown_cost.model_id: unknown_cost}
    )
    res = service.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=[groq_paid.model_id, unknown_cost.model_id],
    )
    assert res.status == "failed"
    assert called is False
    for m in res.models:
        assert m.status == "failed"
        assert "free-only" in (m.error or "").lower()


def test_unsupported_image_input_status() -> None:
    p = GroqVisionProvider(api_key="test-key", supports_image_input=False)
    st, msg = p.status()
    assert st == "unsupported_image_input"
    assert "image" in (msg or "").lower()


def test_groq_and_openrouter_image_question_transmission_no_leakage(tmp_path: Path) -> None:
    img_path, task = _sample_image_and_task(tmp_path)
    captured_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(
            200,
            json={
                "model": "google/gemma-4-31b-it:free" if "openrouter" in str(request.url) else body["model"],
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "1"}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 2, "total_tokens": 122},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    gemma = OpenRouterVisionProvider(
        model_id="google/gemma-4-31b-it:free",
        api_key="or-secret-1",
        http_client=client,
    )
    openrouter = OpenRouterVisionProvider(
        model_id="openrouter/free",
        api_key="or-secret",
        http_client=client,
    )

    service = EvaluationService(registry={gemma.model_id: gemma, openrouter.model_id: openrouter})
    result = service.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=[gemma.model_id, openrouter.model_id],
    )

    assert result.status == "completed"
    assert len(result.models) == 2
    assert all(m.accuracy == 1.0 for m in result.models)
    assert result.models[1].actual_model_id == "google/gemma-4-31b-it:free"
    assert result.models[1].is_exploratory_router is True
    assert result.models[1].total_tokens == 122

    assert len(captured_payloads) == 2
    for payload in captured_payloads:
        dumped = json.dumps(payload)
        assert "secret_entity_human_1" not in dumped
        assert "bounding_box" not in dumped
        assert "reference_answer" not in dumped
        parts = payload["messages"][0]["content"]
        assert parts[0]["type"] == "text"
        assert task.questions[0].question in parts[0]["text"]
        assert parts[1]["type"] == "image_url"
        assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_rate_limit_model_not_found_redaction_and_isolation(tmp_path: Path) -> None:
    img_path, task = _sample_image_and_task(tmp_path)
    secret_groq = "gsk_super_secret_999"
    secret_or = "sk-or-super_secret_888"

    def groq_429(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text=f"Rate limit exceeded for key {secret_groq}")

    def or_404(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text=f"Model not found using {secret_or}")

    def or_ok(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "google/gemma-4-31b-it:free",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "1"}}],
            },
        )

    or_rate_limited = OpenRouterVisionProvider(
        model_id="google/gemma-4-26b-a4b-it:free",
        api_key=secret_groq,
        http_client=httpx.Client(transport=httpx.MockTransport(groq_429)),
    )
    or_missing_model = OpenRouterVisionProvider(
        model_id="nvidia/nemotron-3.5-super-vl:free",
        api_key=secret_or,
        http_client=httpx.Client(transport=httpx.MockTransport(or_404)),
    )
    or_working = OpenRouterVisionProvider(
        model_id="google/gemma-4-31b-it:free",
        api_key=secret_or,
        http_client=httpx.Client(transport=httpx.MockTransport(or_ok)),
    )

    # All failing -> evaluation status must be failed, secrets redacted
    all_fail_svc = EvaluationService(
        registry={or_rate_limited.model_id: or_rate_limited, or_missing_model.model_id: or_missing_model}
    )
    failed_eval = all_fail_svc.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=[or_rate_limited.model_id, or_missing_model.model_id],
    )
    assert failed_eval.status == "failed"
    for m in failed_eval.models:
        assert m.status == "failed"
        assert secret_groq not in (m.error or "")
        assert secret_or not in (m.error or "")

    # One failing + one succeeding -> failure isolated, working model scored
    mixed_svc = EvaluationService(
        registry={or_rate_limited.model_id: or_rate_limited, or_working.model_id: or_working}
    )
    mixed_eval = mixed_svc.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=[or_rate_limited.model_id, or_working.model_id],
    )
    assert mixed_eval.status == "completed"
    by_id = {m.model_id: m for m in mixed_eval.models}
    assert by_id[or_rate_limited.model_id].status == "failed"
    assert by_id[or_working.model_id].status == "completed"
    assert by_id[or_working.model_id].accuracy == 1.0


def test_gemini_missing_key_and_secret_redaction(tmp_path: Path) -> None:
    img_path, _ = _sample_image_and_task(tmp_path)
    p = GeminiVisionProvider(model_id="gemini-3.5-flash-lite", api_key="")
    st, _ = p.status()
    assert st == "api_key_missing"
    pred = p.answer_question(img_path, "How many humans?")
    assert pred.status == "provider_unavailable"


def test_gemini_nlp_and_vision_config_isolation_shared_key(monkeypatch) -> None:
    from app.services.nlp_scene_parser import GeminiNLPSceneParser

    monkeypatch.setenv("GEMINI_API_KEY", "shared-gemini-key")
    monkeypatch.setenv("AEROVANA_GEMINI_NLP_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("AEROVANA_GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
    get_settings.cache_clear()

    nlp = GeminiNLPSceneParser()
    vis = GeminiVisionProvider()
    assert nlp.model_id == "gemini-2.5-flash"
    assert vis.model_id == "gemini-3.5-flash-lite"
    assert nlp._api_key == "shared-gemini-key"
    assert vis.api_key == "shared-gemini-key"


def test_gemini_fenced_json_box2d_conversion_and_type_mismatch(tmp_path: Path) -> None:
    from app.services.evaluation import score_response

    _, task = _sample_image_and_task(tmp_path)
    q_count = task.questions[0]
    score, ok, st, err = score_response(q_count, '```json\n{"count": 1}\n```')
    assert (score, ok, st, err) == (1.0, True, "scored", None)

    q_bbox = VisualQuestion(
        id="q_bbox",
        question="Provide the normalized bounding box {x, y, width, height} of human_1 (human).",
        capability="spatial_reasoning",
        reference_answer='{"x": 0.303, "y": 0.859, "width": 0.018, "height": 0.023}',
        evidence_entity_ids=["secret_entity_human_1"],
        answer_type="spatial_relation",
        scoring_method="normalized_text",
    )
    q_bool = VisualQuestion(
        id="q_bool",
        question="Is human_1 partially occluded or submerged?",
        capability="occlusion_visibility",
        reference_answer="true",
        evidence_entity_ids=["secret_entity_human_1"],
        answer_type="boolean",
        scoring_method="exact_match",
    )

    # Boolean question receiving a bounding box must remain a format_error
    b_score, b_ok, b_st, b_err = score_response(q_bool, '{"box_2d": [859, 303, 882, 321]}')
    assert b_score is None
    assert b_ok is None
    assert b_st == "manual_review"
    assert b_err == "format_error"

    # Full evaluate_task run verifying box_2d conversion metadata and partial coverage
    img_path, _ = _sample_image_and_task(tmp_path)
    task.questions = [q_bbox, q_count]

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        text = body["messages"][0]["content"][0]["text"]
        if "provide the normalized bounding box" in text.lower():
            return httpx.Response(
                200,
                json={
                    "model": "google/gemma-4-31b-it:free",
                    "choices": [{"index": 0, "message": {"content": '{"box_2d": [859, 303, 882, 321]}'}}],
                },
            )
        return httpx.Response(429, headers={"Retry-After": "10"}, json={"error": {"message": "rate limit"}})

    provider = OpenRouterVisionProvider(
        model_id="google/gemma-4-31b-it:free",
        api_key="or-key",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    res = EvaluationService(registry={provider.model_id: provider}).evaluate_task(
        task=task, image_path=img_path, model_ids=[provider.model_id]
    )
    assert res.status == "completed"
    run = res.models[0]
    assert run.status == "partial"
    assert run.total_questions == 2
    assert run.scored_questions == 1
    assert run.correct_count == 1
    assert run.provider_error_count == 1
    bbox_ans = next(a for a in res.answers if a.question_id == "q_bbox")
    assert bbox_ans.response == '{"box_2d": [859, 303, 882, 321]}'
    assert bbox_ans.conversion_metadata is not None
    assert bbox_ans.conversion_metadata["format"] == "gemini_box_2d_1000"
    assert bbox_ans.is_correct is True


def test_openrouter_empty_content_diagnosis_and_upstream_429(tmp_path: Path) -> None:
    img_path, _ = _sample_image_and_task(tmp_path)

    def empty_reasoning_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "nvidia/nemotron-3.5-super-vl:free",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "length",
                        "message": {"role": "assistant", "content": "", "reasoning": "thinking..."},
                    }
                ],
            },
        )

    p_empty = OpenRouterVisionProvider(
        model_id="nvidia/nemotron-3.5-super-vl:free",
        api_key="or-key",
        http_client=httpx.Client(transport=httpx.MockTransport(empty_reasoning_handler)),
    )
    pred = p_empty.answer_question(img_path, "How many humans?")
    assert pred.status == "error"
    assert "finish_reason=length" in (pred.error or "")
    assert "reasoning tokens" in (pred.error or "")

    calls = 0

    def upstream_429_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            headers={"Retry-After": "0"},
            json={
                "error": {
                    "message": "Provider returned error",
                    "code": 429,
                    "metadata": {"provider_name": "Google AI Studio", "raw": "temporarily rate-limited upstream"},
                }
            },
        )

    p_429 = OpenRouterVisionProvider(
        model_id="google/gemma-4-26b-a4b-it:free",
        api_key="or-key",
        http_client=httpx.Client(transport=httpx.MockTransport(upstream_429_handler)),
    )
    pred_429 = p_429.answer_question(img_path, "How many humans?")
    assert calls == 2  # 1 initial + 1 bounded retry on Retry-After: 0
    assert pred_429.error_code == "upstream_rate_limit"
    assert "Google AI Studio" in (pred_429.error or "")


def test_nemotron_reasoning_config_upstream_429_stops_remaining_and_router_excluded(
    tmp_path: Path,
) -> None:
    from app.services.reporting import build_division_report

    img_path, task = _sample_image_and_task(tmp_path)
    q1 = task.questions[0]
    q2 = q1.model_copy(update={"id": "q_2"})
    q3 = q1.model_copy(update={"id": "q_3"})
    task.questions = [q1, q2, q3]

    # 1. Nemotron sends reasoning={"effort": "low"} from catalogue and records metadata
    nemotron_payloads: list[dict] = []

    def nemotron_ok(request: httpx.Request) -> httpx.Response:
        nemotron_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "model": "nvidia/nemotron-3.5-super-vl:free",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"content": "1"}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 5, "total_tokens": 55},
            },
        )

    registry = build_provider_registry()
    nemotron = registry["nvidia/nemotron-3.5-super-vl:free"]
    assert isinstance(nemotron, OpenRouterVisionProvider)
    assert nemotron.reasoning_config == {"effort": "low"}
    nemotron._api_key = "or-key"
    nemotron._http_client = httpx.Client(transport=httpx.MockTransport(nemotron_ok))

    # 2. Gemma hits upstream 429 on Q2 after Q1 succeeds -> Q3 is NOT sent
    gemma_calls = 0

    def gemma_partial_429(_request: httpx.Request) -> httpx.Response:
        nonlocal gemma_calls
        gemma_calls += 1
        if gemma_calls == 1:
            return httpx.Response(
                200,
                json={
                    "model": "google/gemma-4-26b-a4b-it:free",
                    "choices": [{"index": 0, "finish_reason": "stop", "message": {"content": "1"}}],
                },
            )
        return httpx.Response(
            429,
            headers={"Retry-After": "15"},
            json={
                "error": {
                    "message": "Provider returned error",
                    "code": 429,
                    "metadata": {"provider_name": "Google AI Studio", "raw": "temporarily rate-limited upstream"},
                }
            },
        )

    gemma = OpenRouterVisionProvider(
        model_id="google/gemma-4-26b-a4b-it:free",
        api_key="or-key",
        http_client=httpx.Client(transport=httpx.MockTransport(gemma_partial_429)),
    )

    # 3. Exploratory router returns actual underlying model ID
    def router_ok(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"content": "1"}}],
            },
        )

    router = OpenRouterVisionProvider(
        model_id="openrouter/free",
        api_key="or-key",
        http_client=httpx.Client(transport=httpx.MockTransport(router_ok)),
    )

    svc = EvaluationService(
        registry={nemotron.model_id: nemotron, gemma.model_id: gemma, router.model_id: router}
    )
    res = svc.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=[nemotron.model_id, gemma.model_id, router.model_id],
    )

    assert len(nemotron_payloads) == 3
    assert nemotron_payloads[0]["reasoning"] == {"effort": "low"}

    by_id = {m.model_id: m for m in res.models}
    assert by_id[nemotron.model_id].reasoning_config == {"effort": "low"}
    assert by_id[nemotron.model_id].status == "completed"

    # Gemma stopped after Q2 429 (did not send Q3), preserved Q1
    assert gemma_calls == 2
    assert by_id[gemma.model_id].rate_limited is True
    assert by_id[gemma.model_id].status == "partial"
    assert by_id[gemma.model_id].correct_count == 1
    assert by_id[gemma.model_id].scored_questions == 1
    assert by_id[gemma.model_id].total_questions == 3

    # Exploratory router keeps actual underlying model ID, but is excluded from fixed leaderboard
    assert by_id["openrouter/free"].actual_model_id == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
    report = build_division_report([task], [res])
    leaderboard_ids = {r.model_id for r in report.rows}
    assert "openrouter/free" not in leaderboard_ids
    assert nemotron.model_id in leaderboard_ids


def test_historical_evaluation_deserializes_without_new_coverage_fields(
    isolated_db: str,
) -> None:
    from app.repositories.evaluation_repository import EvaluationRepository
    from app.repositories.task_repository import TaskRepository
    from app.schemas.evaluation import EvaluationResult

    TaskRepository().save(
        VisualTask(
            id="task_130e655b810e",
            status="completed",
            created_at="2026-12-06T00:00:00+00:00",
            description="Legacy task",
            config=SceneConfig(division="normal"),
        )
    )

    legacy_payload = {
        "id": "eval_legacy_compat",
        "status": "completed",
        "created_at": "2026-12-06T00:00:00+00:00",
        "task": {
            "id": "task_130e655b810e",
            "status": "completed",
            "created_at": "2026-12-06T00:00:00+00:00",
            "environment": "rural_village",
            "flood_severity": "moderate",
            "capability": "mixed",
            "difficulty": "easy",
            "validation_status": "passed",
            "question_count": 1,
        },
        "questions": [
            {
                "id": "q_1",
                "question": "How many visible human instances are in this flood scene?",
                "capability": "object_counting",
                "reference_answer": "2",
                "evidence_entity_ids": ["human_1", "human_2"],
                "answer_type": "count",
                "scoring_method": "exact_match",
                "validation_status": "passed",
            }
        ],
        "models": [
            {
                "model_id": "google/gemma-4-31b-it:free",
                "model_name": "Google Gemma 4 31B IT (Free)",
                "status": "completed",
                "accuracy": 1.0,
                "execution_ms": 14038,
                "error": None,
                "accuracy_by_capability": {"object_counting": 1.0},
            }
        ],
        "answers": [
            {
                "question_id": "q_1",
                "model_id": "google/gemma-4-31b-it:free",
                "response": "2",
                "reference_answer": "2",
                "score": 1.0,
                "is_correct": True,
                "scoring_method": "exact_match",
                "evaluation_status": "scored",
            }
        ],
    }

    parsed = EvaluationResult.model_validate(legacy_payload)
    assert parsed.models[0].total_questions == 0
    assert parsed.models[0].rate_limited is False
    assert parsed.answers[0].response == "2"

    repo = EvaluationRepository()
    repo.save(parsed)
    loaded = repo.get("eval_legacy_compat")
    assert loaded is not None
    assert loaded.models[0].accuracy == 1.0
    assert loaded.answers[0].response == "2"


def test_task_scoped_evaluations_endpoint_excludes_other_tasks(
    isolated_db: str, tmp_path: Path
) -> None:
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.repositories.evaluation_repository import EvaluationRepository
    from app.repositories.task_repository import TaskRepository
    from app.schemas.evaluation import EvaluationResult, ModelAnswer, ModelRunResult
    from app.schemas.task import TaskSummary

    _, task_a = _sample_image_and_task(tmp_path)
    task_a.id = "task_analytics_a"
    task_b = task_a.model_copy(update={"id": "task_analytics_b"})
    TaskRepository().save(task_a)
    TaskRepository().save(task_b)

    summary_a = TaskSummary(
        id=task_a.id,
        status="completed",
        created_at=task_a.created_at,
        environment=task_a.config.environment,
        flood_severity=task_a.config.flood_severity,
        capability=task_a.config.capability,
        difficulty=task_a.config.difficulty,
        validation_status="passed",
        question_count=1,
    )
    summary_b = summary_a.model_copy(update={"id": task_b.id})

    eval_repo = EvaluationRepository()
    eval_repo.save(
        EvaluationResult(
            id="eval_a_1",
            status="completed",
            created_at="2026-12-06T01:00:00+00:00",
            task=summary_a,
            questions=task_a.questions,
            models=[
                ModelRunResult(
                    model_id="gemini-3.5-flash-lite",
                    model_name="Google Gemini",
                    status="completed",
                    accuracy=1.0,
                    total_questions=1,
                    scored_questions=1,
                    correct_count=1,
                )
            ],
            answers=[
                ModelAnswer(
                    question_id="q_1",
                    model_id="gemini-3.5-flash-lite",
                    response='{"count": 1}',
                    normalized_response="1",
                    reference_answer="1",
                    score=1.0,
                    is_correct=True,
                    scoring_method="exact_match",
                    evaluation_status="scored",
                )
            ],
        )
    )
    eval_repo.save(
        EvaluationResult(
            id="eval_b_1",
            status="completed",
            created_at="2026-12-06T02:00:00+00:00",
            task=summary_b,
            questions=task_b.questions,
            models=[],
            answers=[],
        )
    )

    client = TestClient(create_app())
    resp_a = client.get(f"/api/v1/tasks/{task_a.id}/evaluations")
    assert resp_a.status_code == 200
    items = resp_a.json()
    assert [e["id"] for e in items] == ["eval_a_1"]
    assert items[0]["answers"][0]["response"] == '{"count": 1}'
    assert items[0]["answers"][0]["normalized_response"] == "1"

    missing = client.get("/api/v1/tasks/nonexistent_task/evaluations")
    assert missing.status_code == 404

    # Task with no evaluations returns empty list
    task_c = task_a.model_copy(update={"id": "task_no_evals"})
    TaskRepository().save(task_c)
    empty_evals = client.get(f"/api/v1/tasks/{task_c.id}/evaluations")
    assert empty_evals.status_code == 200
    assert empty_evals.json() == []

    # Global analytics is derived from persisted data
    analytics_resp = client.get("/api/v1/analytics/summary")
    assert analytics_resp.status_code == 200
    summary = analytics_resp.json()
    assert summary["totals"]["tasks"] == 3
    assert summary["totals"]["evaluation_runs"] == 2
    assert summary["totals"]["overall_accuracy"] == 1.0


def test_direct_gemma4_gemini_api_models_shared_key_and_no_leakage(
    tmp_path: Path, monkeypatch
) -> None:
    import sys
    import types as pytypes

    img_path, task = _sample_image_and_task(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "shared-gemini-demo-key")
    get_settings.cache_clear()

    recorded_calls: list[dict] = []

    class FakeUsage:
        prompt_token_count = 80
        candidates_token_count = 3
        total_token_count = 83

    class FakeResp:
        text = "1"
        usage_metadata = FakeUsage()

    class FakeModels:
        def generate_content(self, model: str, contents: list):
            recorded_calls.append({"model": model, "contents": contents})
            return FakeResp()

    class FakeClient:
        def __init__(self, api_key: str):
            assert api_key == "shared-gemini-demo-key"
            self.models = FakeModels()

    fake_types = pytypes.SimpleNamespace(
        Part=pytypes.SimpleNamespace(from_bytes=lambda data, mime_type: {"bytes": len(data), "mime": mime_type})
    )
    fake_genai = pytypes.SimpleNamespace(Client=FakeClient, types=fake_types)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    google_pkg = sys.modules.get("google") or pytypes.ModuleType("google")
    setattr(google_pkg, "genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google", google_pkg)

    registry = build_provider_registry()
    svc = EvaluationService(registry=registry)
    res = svc.evaluate_task(
        task=task,
        image_path=img_path,
        model_ids=["gemma-4-31b-it", "gemma-4-26b-a4b-it"],
    )
    assert res.status == "completed"
    assert [m.model_id for m in res.models] == ["gemma-4-31b-it", "gemma-4-26b-a4b-it"]
    assert all(m.accuracy == 1.0 for m in res.models)
    assert len(recorded_calls) == 2
    assert recorded_calls[0]["model"] == "gemma-4-31b-it"
    assert recorded_calls[1]["model"] == "gemma-4-26b-a4b-it"
    for call in recorded_calls:
        prompt_text = call["contents"][1]
        assert "secret_entity_human_1" not in prompt_text
        assert "reference_answer" not in prompt_text


def test_openrouter_key_diagnostic_and_remote_protocol_error_retry(tmp_path: Path) -> None:
    from app.providers.vision.openrouter_provider import check_openrouter_key

    secret = "sk-or-secret-diag-999"
    assert check_openrouter_key(api_key="")["status"] == "api_key_missing"

    ok_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, json={"data": {"label": "dev", "is_free_tier": True}})
        )
    )
    ok_res = check_openrouter_key(api_key=secret, http_client=ok_client)
    assert ok_res["authenticated"] is True
    assert ok_res["status"] == "credentials_verified"
    assert secret not in json.dumps(ok_res)

    err_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(401, json={"error": {"message": "User not found."}})
        )
    )
    err_res = check_openrouter_key(api_key=secret, http_client=err_client)
    assert err_res["authenticated"] is False
    assert err_res["status"] == "auth_error"
    assert secret not in json.dumps(err_res)

    # RemoteProtocolError triggers at most 1 retry and records sanitized diagnostics
    img_path, _ = _sample_image_and_task(tmp_path)
    attempts = 0

    def proto_fail(_req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    p = OpenRouterVisionProvider(
        model_id="google/gemma-4-26b-a4b-it:free",
        api_key=secret,
        http_client=httpx.Client(transport=httpx.MockTransport(proto_fail)),
    )
    pred = p.answer_question(img_path, "How many humans?")
    assert attempts == 2
    assert pred.status == "error"
    assert pred.error_code == "transport_protocol_error"
    assert "RemoteProtocolError" in (pred.error or "")
    assert "headers_received=False" in (pred.error or "")
    assert secret not in (pred.error or "")


def test_api_evaluation_dispatches_direct_gemma_26b_to_google_not_openrouter(
    isolated_db: str, tmp_path: Path, monkeypatch
) -> None:
    import sys
    import types as pytypes
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.repositories.task_repository import TaskRepository

    img_path, task = _sample_image_and_task(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "shared-gemini-key-only")
    get_settings.cache_clear()

    gen_dir = get_settings().generated_dir
    gen_dir.mkdir(parents=True, exist_ok=True)
    (gen_dir / f"{task.id}.png").write_bytes(img_path.read_bytes())
    TaskRepository().save(task, image_path=f"{task.id}.png")

    google_calls: list[dict] = []

    class FakeUsage:
        prompt_token_count = 50
        candidates_token_count = 2
        total_token_count = 52

    class FakeResp:
        text = "1"
        usage_metadata = FakeUsage()

    class FakeModels:
        def generate_content(self, model: str, contents: list):
            google_calls.append({"model": model, "contents": contents})
            return FakeResp()

    class FakeClient:
        def __init__(self, api_key: str):
            assert api_key == "shared-gemini-key-only"
            self.models = FakeModels()

    fake_types = pytypes.SimpleNamespace(
        Part=pytypes.SimpleNamespace(from_bytes=lambda data, mime_type: {"bytes": len(data), "mime": mime_type})
    )
    fake_genai = pytypes.SimpleNamespace(Client=FakeClient, types=fake_types)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    google_pkg = sys.modules.get("google") or pytypes.ModuleType("google")
    setattr(google_pkg, "genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google", google_pkg)

    openrouter_called = False

    def fail_if_openrouter(*args, **kwargs):
        nonlocal openrouter_called
        openrouter_called = True
        raise AssertionError("OpenRouterVisionProvider must NOT be invoked for gemma-4-26b-a4b-it")

    monkeypatch.setattr(OpenRouterVisionProvider, "answer_question", fail_if_openrouter)

    client = TestClient(create_app())
    resp = client.post(
        "/api/v1/evaluations/run",
        json={"task_id": task.id, "model_ids": ["gemma-4-26b-a4b-it"], "question_ids": None},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "completed"
    assert openrouter_called is False
    assert len(google_calls) == 1
    assert google_calls[0]["model"] == "gemma-4-26b-a4b-it"
    assert "secret_entity_human_1" not in google_calls[0]["contents"][1]
    assert "reference_answer" not in google_calls[0]["contents"][1]
    assert data["models"][0]["provider"] == "google_gemini"
    assert data["models"][0]["model_id"] == "gemma-4-26b-a4b-it"
    assert data["models"][0]["accuracy"] == 1.0
