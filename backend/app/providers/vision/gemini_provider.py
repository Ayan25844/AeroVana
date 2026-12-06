from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.providers.vision.base import (
    VisionPrediction,
    build_benchmark_question_prompt,
    inspect_image_for_vlm,
    redact_secret,
)
from app.schemas.evaluation import ProviderStatus


DEFAULT_GEMINI_VISION_MODEL = "gemini-3.5-flash-lite"


class GeminiVisionProvider:
    """Google Gemini multimodal vision adapter configurable via GEMINI_API_KEY."""

    provider = "google_gemini"

    def __init__(
        self,
        model_id: Optional[str] = None,
        name: Optional[str] = None,
        api_key: Optional[str] = None,
        supports_image_input: bool = True,
    ):
        settings = get_settings()
        self.model_id = (
            model_id or settings.aerovana_gemini_vision_model or DEFAULT_GEMINI_VISION_MODEL
        ).strip()
        self.name = name or f"Gemini ({self.model_id})"
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.supports_image_input = supports_image_input

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        if not self.supports_image_input:
            return "unsupported_image_input", f"Model '{self.model_id}' does not support image inputs."
        if not (self.api_key or "").strip():
            return "api_key_missing", "Set GEMINI_API_KEY to enable Google Gemini multimodal evaluation."
        try:
            import google.genai  # noqa: F401
        except ImportError:
            return "invalid_configuration", "google-genai SDK is not installed."
        return (
            "api_key_configured_unverified",
            f"GEMINI_API_KEY configured for {self.model_id}; credentials and image inference not yet verified.",
        )

    def answer_question(
        self, image_path: Path, question: str, answer_type: Optional[str] = None
    ) -> VisionPrediction:
        current_status, msg = self.status()
        if current_status in ("api_key_missing", "unsupported_image_input", "invalid_configuration", "temporarily_unavailable"):
            return VisionPrediction(
                status="provider_unavailable",
                execution_ms=0,
                error=msg or "Gemini provider is not configured.",
                error_code=current_status,
            )

        try:
            image_bytes, mime, _, width, height = inspect_image_for_vlm(image_path)
        except FileNotFoundError as exc:
            return VisionPrediction(status="error", execution_ms=0, error=str(exc), error_code="image_not_found")
        except ValueError as exc:
            return VisionPrediction(status="error", execution_ms=0, error=str(exc), error_code="invalid_image")

        dims = [width, height]
        key = (self.api_key or "").strip()
        t0 = time.perf_counter()
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=key)
            prompt = build_benchmark_question_prompt(question, answer_type=answer_type)
            response = client.models.generate_content(
                model=self.model_id,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime),
                    prompt,
                ],
            )
            elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
            text = (response.text or "").strip()
            if not text:
                return VisionPrediction(
                    status="error",
                    execution_ms=elapsed_ms,
                    error="Gemini returned an empty response.",
                    error_code="invalid_response",
                    original_dimensions=dims,
                    effective_dimensions=dims,
                    image_transformation="none",
                )

            token_usage: Optional[dict[str, int]] = None
            usage_meta = getattr(response, "usage_metadata", None)
            if usage_meta is not None:
                pt = getattr(usage_meta, "prompt_token_count", None)
                ct = getattr(usage_meta, "candidates_token_count", None)
                tt = getattr(usage_meta, "total_token_count", None)
                if any(v is not None for v in (pt, ct, tt)):
                    token_usage = {
                        k: int(v)
                        for k, v in (
                            ("prompt_tokens", pt),
                            ("completion_tokens", ct),
                            ("total_tokens", tt),
                        )
                        if v is not None
                    }

            return VisionPrediction(
                status="ok",
                response=text,
                execution_ms=elapsed_ms,
                actual_model_id=self.model_id,
                token_usage=token_usage,
                original_dimensions=dims,
                effective_dimensions=dims,
                image_transformation="none",
            )
        except Exception as exc:
            elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
            safe_err = redact_secret(str(exc), key)
            lower = safe_err.lower()
            err_code = "provider_error"
            if "429" in lower or "rate" in lower or "resource_exhausted" in lower:
                err_code = "rate_limit"
            elif "401" in lower or "403" in lower or "api_key" in lower or "permission" in lower:
                err_code = "auth_error"
            elif "404" in lower or "not found" in lower:
                err_code = "model_not_found"
            elif "timeout" in lower or "deadline" in lower:
                err_code = "timeout"
            return VisionPrediction(
                status="error",
                execution_ms=elapsed_ms,
                error=safe_err,
                error_code=err_code,
                original_dimensions=dims,
                effective_dimensions=dims,
                image_transformation="none",
            )
