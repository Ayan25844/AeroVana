from __future__ import annotations

from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings
from app.providers.vision.base import VisionPrediction
from app.providers.vision.openai_compat import call_openai_compat_vision
from app.schemas.evaluation import ProviderStatus


GROQ_CHAT_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_VISION_MODEL = "qwen/qwen3.8-27b"


class GroqVisionProvider:
    """Groq multimodal vision adapter configurable via GROQ_API_KEY."""

    provider = "groq"

    def __init__(
        self,
        model_id: Optional[str] = None,
        name: Optional[str] = None,
        api_key: Optional[str] = None,
        supports_image_input: bool = True,
        endpoint_url: str = GROQ_CHAT_ENDPOINT,
        timeout_seconds: float = 60.0,
        http_client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self.model_id = (model_id or settings.groq_vision_model or DEFAULT_GROQ_VISION_MODEL).strip()
        self.name = name or f"Groq ({self.model_id})"
        self._api_key = api_key if api_key is not None else settings.groq_api_key
        self.supports_image_input = supports_image_input
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        if not self.supports_image_input:
            return "unsupported_image_input", f"Model '{self.model_id}' does not support image inputs."
        if not (self._api_key or "").strip():
            return "api_key_missing", "Set GROQ_API_KEY to enable Groq vision evaluation."
        if not self.model_id:
            return "invalid_configuration", "Groq model_id is empty."
        return (
            "api_key_configured_unverified",
            f"GROQ_API_KEY configured for {self.model_id}; credentials and image inference not yet verified.",
        )

    def answer_question(
        self, image_path: Path, question: str, answer_type: Optional[str] = None
    ) -> VisionPrediction:
        current_status, msg = self.status()
        if current_status in ("api_key_missing", "unsupported_image_input", "invalid_configuration", "temporarily_unavailable"):
            return VisionPrediction(
                status="provider_unavailable",
                execution_ms=0,
                error=msg or "Groq provider is not available.",
                error_code=current_status,
            )

        return call_openai_compat_vision(
            endpoint_url=self.endpoint_url,
            api_key=(self._api_key or "").strip(),
            model_id=self.model_id,
            provider_label="Groq",
            image_path=image_path,
            question=question,
            answer_type=answer_type,
            timeout_seconds=self.timeout_seconds,
            http_client=self._http_client,
        )
