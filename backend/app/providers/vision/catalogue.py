from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from app.core.config import get_settings
from app.providers.vision.base import VisionProvider
from app.providers.vision.gemini_provider import GeminiVisionProvider
from app.providers.vision.groq_provider import GroqVisionProvider
from app.providers.vision.mock_provider import MockVisionProvider
from app.providers.vision.openrouter_provider import OpenRouterVisionProvider
from app.schemas.evaluation import FreeTierStatus, ModelTier


@dataclass(frozen=True)
class ModelCatalogueEntry:
    """Structured metadata for a vision-language model or local mock adapter."""

    provider: str
    display_name: str
    model_id: str
    model_family: str
    model_size: Optional[str]
    tier: ModelTier
    supports_image_input: bool
    free_tier_status: FreeTierStatus
    required_env_var: Optional[str]
    pricing_summary: Optional[str] = None
    rate_limit_summary: Optional[str] = None
    data_use_disclosure: Optional[str] = None
    docs_url: Optional[str] = None
    is_mock: bool = False
    is_exploratory_router: bool = False
    is_restricted_legacy: bool = False
    underlying_model: Optional[str] = None
    reasoning_config: Optional[dict[str, Any]] = None


FREE_ALLOWED_STATUSES: tuple[FreeTierStatus, ...] = (
    "zero_cost_model",
    "free_tier_account_access",
)


def is_free_tier_allowed(entry: ModelCatalogueEntry) -> bool:
    return entry.is_mock or entry.free_tier_status in FREE_ALLOWED_STATUSES


def get_model_catalogue(include_paid: bool = False) -> list[ModelCatalogueEntry]:
    """Return AeroVana's verified model catalogue; excludes paid/trial/unknown models in free-only mode."""
    settings = get_settings()
    configured_gemini = (settings.aerovana_gemini_vision_model or "gemini-3.5-flash-lite").strip()
    free_only = settings.aerovana_free_only_evaluation and not include_paid

    entries: list[ModelCatalogueEntry] = [
        # --- Frontier / High-Capability Models ---
        ModelCatalogueEntry(
            provider="openrouter",
            display_name="NVIDIA Nemotron 3.5 Super VL (Free)",
            model_id="nvidia/nemotron-3.5-super-vl:free",
            model_family="nemotron",
            model_size="Super VL",
            tier="frontier",
            supports_image_input=True,
            free_tier_status="zero_cost_model",
            pricing_summary="$0/token (OpenRouter :free)",
            rate_limit_summary="Subject to OpenRouter free-model platform rate limits",
            required_env_var="OPENROUTER_API_KEY",
            docs_url="https://openrouter.ai/models",
            underlying_model="nvidia/nemotron-3.5-super-vl",
            reasoning_config={"effort": "low"},
        ),
        # --- Mid-Tier Models ---
        ModelCatalogueEntry(
            provider="google_gemini",
            display_name="Google Gemma 4 31B (Direct)",
            model_id="gemma-4-31b-it",
            model_family="gemma-4",
            model_size="31B",
            tier="mid_tier",
            supports_image_input=True,
            free_tier_status="free_tier_account_access",
            pricing_summary="Free of charge via Google Gemini API (rate limits apply)",
            rate_limit_summary="Subject to Google AI Studio RPM/TPM/RPD limits",
            data_use_disclosure="Free-tier submitted content may be used by Google to improve its products (region-dependent).",
            required_env_var="GEMINI_API_KEY",
            docs_url="https://ai.google.dev/gemini-api/docs/pricing",
            underlying_model="google/gemma-4-31b-it",
        ),
        ModelCatalogueEntry(
            provider="groq",
            display_name="Qwen 3.8 27B Preview (Groq)",
            model_id="qwen/qwen3.8-27b",
            model_family="qwen-3.8",
            model_size="27B",
            tier="mid_tier",
            supports_image_input=True,
            free_tier_status="paid_token_pricing",
            pricing_summary="$0.80 / 1M input · $4.00 / 1M output (Preview; max 3 images/request)",
            rate_limit_summary="Published Developer Plan limits: 1K RPM · 250K TPM (not guaranteed; check your Groq organization settings)",
            required_env_var="GROQ_API_KEY",
            docs_url="https://console.groq.com/docs/models",
            underlying_model="qwen/qwen3.8-27b",
        ),
        # --- Lightweight Models ---
        ModelCatalogueEntry(
            provider="google_gemini",
            display_name=f"Google Gemini ({configured_gemini})",
            model_id=configured_gemini,
            model_family="gemini",
            model_size="Flash-Lite",
            tier="lightweight",
            supports_image_input=True,
            free_tier_status="free_tier_account_access",
            pricing_summary="Google AI Studio free tier ($0 prototyping) or paid API",
            rate_limit_summary="Subject to Google AI Studio RPM/TPM/RPD quotas",
            data_use_disclosure="Free-tier submitted content may be used by Google to improve its products (region-dependent).",
            required_env_var="GEMINI_API_KEY",
            docs_url="https://ai.google.dev/gemini-api/docs/models",
            underlying_model=f"google/{configured_gemini}",
        ),
        ModelCatalogueEntry(
            provider="google_gemini",
            display_name="Google Gemma 4 26B A4B (Direct)",
            model_id="gemma-4-26b-a4b-it",
            model_family="gemma-4",
            model_size="26B-A4B",
            tier="lightweight",
            supports_image_input=True,
            free_tier_status="free_tier_account_access",
            pricing_summary="Free of charge via Google Gemini API (rate limits apply)",
            rate_limit_summary="Subject to Google AI Studio RPM/TPM/RPD limits",
            data_use_disclosure="Free-tier submitted content may be used by Google to improve its products (region-dependent).",
            required_env_var="GEMINI_API_KEY",
            docs_url="https://ai.google.dev/gemini-api/docs/pricing",
            underlying_model="google/gemma-4-26b-a4b-it",
        ),
        ModelCatalogueEntry(
            provider="openrouter",
            display_name="NVIDIA Nemotron 3 Nano Omni 30B (Free)",
            model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            model_family="nemotron",
            model_size="30B-A3B",
            tier="lightweight",
            supports_image_input=True,
            free_tier_status="zero_cost_model",
            pricing_summary="$0/token (OpenRouter :free)",
            rate_limit_summary="Subject to OpenRouter free-model platform rate limits",
            required_env_var="OPENROUTER_API_KEY",
            docs_url="https://openrouter.ai/models",
            underlying_model="nvidia/nemotron-3-nano-omni-30b-a3b",
            reasoning_config={"effort": "low"},
        ),
        # --- Exploratory Dynamic Router (Excluded from fixed-model benchmark aggregation) ---
        ModelCatalogueEntry(
            provider="openrouter",
            display_name="OpenRouter Free Router (Exploratory)",
            model_id="openrouter/free",
            model_family="dynamic_router",
            model_size="auto",
            tier="frontier",
            supports_image_input=True,
            free_tier_status="zero_cost_model",
            pricing_summary="$0/token (routes dynamically across active free models)",
            rate_limit_summary="Subject to OpenRouter free-model platform rate limits",
            required_env_var="OPENROUTER_API_KEY",
            docs_url="https://openrouter.ai/docs",
            is_exploratory_router=True,
            underlying_model=None,
        ),
        # --- Simulated Local Mock Adapters (Testing Only) ---
        ModelCatalogueEntry(
            provider="mock",
            display_name="Mock Vision v1 (Simulated)",
            model_id="mock-vision-v1",
            model_family="mock",
            model_size="local",
            tier="lightweight",
            supports_image_input=True,
            free_tier_status="zero_cost_model",
            pricing_summary="Local deterministic mock (not a real VLM)",
            required_env_var=None,
            is_mock=True,
        ),
        ModelCatalogueEntry(
            provider="mock",
            display_name="Mock Vision Noisy (Simulated)",
            model_id="mock-vision-noisy",
            model_family="mock",
            model_size="local",
            tier="lightweight",
            supports_image_input=True,
            free_tier_status="zero_cost_model",
            pricing_summary="Local noisy mock (not a real VLM)",
            required_env_var=None,
            is_mock=True,
        ),
    ]

    seen: set[str] = set()
    unique: list[ModelCatalogueEntry] = []
    for entry in entries:
        if free_only and not is_free_tier_allowed(entry):
            continue
        if entry.model_id not in seen:
            seen.add(entry.model_id)
            unique.append(entry)
    return unique


def build_catalogue_providers() -> tuple[dict[str, VisionProvider], dict[str, ModelCatalogueEntry]]:
    """Instantiate VisionProvider adapters for active catalogue entries."""
    catalogue = get_model_catalogue(include_paid=False)
    providers: dict[str, VisionProvider] = {}
    meta_by_id: dict[str, ModelCatalogueEntry] = {}

    for entry in catalogue:
        meta_by_id[entry.model_id] = entry
        if entry.provider == "mock":
            providers[entry.model_id] = MockVisionProvider(
                model_id=entry.model_id,
                name=entry.display_name,
                noisy=("noisy" in entry.model_id),
            )
        elif entry.provider == "google_gemini":
            providers[entry.model_id] = GeminiVisionProvider(
                model_id=entry.model_id,
                name=entry.display_name,
                supports_image_input=entry.supports_image_input,
            )
        elif entry.provider == "groq":
            providers[entry.model_id] = GroqVisionProvider(
                model_id=entry.model_id,
                name=entry.display_name,
                supports_image_input=entry.supports_image_input,
            )
        elif entry.provider == "openrouter":
            providers[entry.model_id] = OpenRouterVisionProvider(
                model_id=entry.model_id,
                name=entry.display_name,
                supports_image_input=entry.supports_image_input,
                reasoning_config=entry.reasoning_config,
            )

    return providers, meta_by_id
