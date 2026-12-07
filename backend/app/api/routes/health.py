from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import check_connection
from app.schemas.evaluation import (
    HealthResponse,
    ImageProviderInfo,
    PipelineStatusEntry,
)
from app.services.evaluation import list_provider_infos


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    settings = get_settings()
    vision_models = list_provider_infos()
    now_iso = datetime.now(timezone.utc).isoformat()
    database_connected = check_connection()

    has_real_provider = any(
        m.provider != "mock"
        and m.status in ("available", "api_key_configured_unverified", "credentials_verified", "image_inference_verified")
        for m in vision_models
    )

    pipeline = [
        PipelineStatusEntry(
            component="database",
            status="operational" if database_connected else "unavailable",
            last_run_at=now_iso,
            message=(
                "Database connection is active."
                if database_connected
                else "Database connection unavailable; persistence may be affected."
            ),
        ),
        PipelineStatusEntry(
            component="scene_generation",
            status="operational",
            last_run_at=now_iso,
            message="Deterministic Pillow procedural flood renderer active.",
        ),
        PipelineStatusEntry(
            component="ground_truth_generation",
            status="operational",
            last_run_at=now_iso,
            message="Independent scene-graph ground truth active.",
        ),
        PipelineStatusEntry(
            component="question_generation",
            status="operational",
            last_run_at=now_iso,
            message="Template-based evidence-backed question generator active.",
        ),
        PipelineStatusEntry(
            component="reference_answer_validation",
            status="operational",
            last_run_at=now_iso,
            message="Deterministic reference answer & 10-point validator active.",
        ),
        PipelineStatusEntry(
            component="model_evaluation",
            status="operational" if has_real_provider else "degraded",
            last_run_at=now_iso,
            message=(
                "External VLM provider(s) configured and ready alongside local mock adapters."
                if has_real_provider
                else "Mock vision adapters active; set GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY to enable real VLMs."
            ),
        ),
    ]

    return HealthResponse(
        status="ok" if database_connected else "degraded",
        version=settings.aerovana_version,
        environment=settings.aerovana_env,
        image_provider=ImageProviderInfo(
            name="procedural_pillow",
            model="procedural-flood-v1",
            status="available",
            status_message="Deterministic local Pillow flood-scene renderer.",
        ),
        vision_models=vision_models,
        pipeline=pipeline,
    )
