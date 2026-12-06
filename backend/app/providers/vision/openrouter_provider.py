from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.providers.vision.base import VisionPrediction, redact_secret
from app.providers.vision.openai_compat import call_openai_compat_vision
from app.schemas.evaluation import ProviderStatus


OPENROUTER_CHAT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_KEY_ENDPOINT = "https://openrouter.ai/api/v1/key"
DEFAULT_OPENROUTER_VISION_MODEL = "google/gemma-4-31b-it:free"


def check_openrouter_key(
    api_key: Optional[str] = None,
    http_client: Optional[httpx.Client] = None,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    """Safely check OPENROUTER_API_KEY against GET /api/v1/key without exposing the secret."""
    key = (api_key if api_key is not None else get_settings().openrouter_api_key or "").strip()
    if not key:
        return {
            "status": "api_key_missing",
            "http_status": None,
            "authenticated": False,
            "detail": "OPENROUTER_API_KEY is not configured.",
        }

    client = http_client or httpx.Client(timeout=timeout_seconds)
    should_close = http_client is None
    try:
        resp = client.get(
            OPENROUTER_KEY_ENDPOINT,
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout_seconds,
        )
    except httpx.HTTPError as exc:
        return {
            "status": "temporarily_unavailable",
            "http_status": None,
            "authenticated": False,
            "detail": redact_secret(f"OpenRouter key check transport error: {type(exc).__name__}", key),
        }
    finally:
        if should_close:
            client.close()

    if resp.status_code == 200:
        data: dict[str, Any] = {}
        try:
            payload = resp.json()
            if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
                data = payload["data"]
        except ValueError:
            pass
        return {
            "status": "credentials_verified",
            "http_status": 200,
            "authenticated": True,
            "detail": "OPENROUTER_API_KEY authenticated successfully via /api/v1/key.",
            "key_label": data.get("label"),
            "is_free_tier": data.get("is_free_tier"),
        }
    if resp.status_code == 401:
        return {
            "status": "auth_error",
            "http_status": 401,
            "authenticated": False,
            "detail": "OpenRouter /api/v1/key returned HTTP 401 (invalid or inactive OPENROUTER_API_KEY).",
        }
    return {
        "status": "temporarily_unavailable",
        "http_status": resp.status_code,
        "authenticated": False,
        "detail": redact_secret(f"OpenRouter /api/v1/key returned HTTP {resp.status_code}.", key),
    }


class OpenRouterVisionProvider:
    """OpenRouter multimodal gateway adapter configurable via OPENROUTER_API_KEY."""

    provider = "openrouter"

    def __init__(
        self,
        model_id: Optional[str] = None,
        name: Optional[str] = None,
        api_key: Optional[str] = None,
        supports_image_input: bool = True,
        reasoning_config: Optional[dict[str, Any]] = None,
        endpoint_url: str = OPENROUTER_CHAT_ENDPOINT,
        timeout_seconds: float = 60.0,
        http_client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self.model_id = (
            model_id or settings.openrouter_vision_model or DEFAULT_OPENROUTER_VISION_MODEL
        ).strip()
        self.name = name or f"OpenRouter ({self.model_id})"
        self._api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.supports_image_input = supports_image_input
        self.reasoning_config = reasoning_config
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        if not self.supports_image_input:
            return "unsupported_image_input", f"Model '{self.model_id}' does not support image inputs."
        if not (self._api_key or "").strip():
            return "api_key_missing", "Set OPENROUTER_API_KEY to enable OpenRouter vision evaluation."
        if not self.model_id:
            return "invalid_configuration", "OpenRouter model_id is empty."
        return (
            "api_key_configured_unverified",
            f"OPENROUTER_API_KEY configured for {self.model_id}; credentials and image inference not yet verified.",
        )

    def answer_question(
        self, image_path: Path, question: str, answer_type: Optional[str] = None
    ) -> VisionPrediction:
        current_status, msg = self.status()
        if current_status in ("api_key_missing", "unsupported_image_input", "invalid_configuration", "temporarily_unavailable"):
            return VisionPrediction(
                status="provider_unavailable",
                execution_ms=0,
                error=msg or "OpenRouter provider is not available.",
                error_code=current_status,
            )

        # Never silently substitute another model if the requested model fails.
        return call_openai_compat_vision(
            endpoint_url=self.endpoint_url,
            api_key=(self._api_key or "").strip(),
            model_id=self.model_id,
            provider_label="OpenRouter",
            image_path=image_path,
            question=question,
            answer_type=answer_type,
            timeout_seconds=self.timeout_seconds,
            extra_headers={"X-Title": "AeroVana Visual Reasoning Benchmark"},
            reasoning_config=self.reasoning_config,
            http_client=self._http_client,
        )
