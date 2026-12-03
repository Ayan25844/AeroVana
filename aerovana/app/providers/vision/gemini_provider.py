from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.providers.vision.base import VisionPrediction
from app.schemas.evaluation import ProviderStatus


class GeminiVisionProvider:
    """Optional Google Gemini vision adapter configurable via GEMINI_API_KEY."""

    provider = "google_gemini"

    def __init__(self, model_id: Optional[str] = None, api_key: Optional[str] = None):
        settings = get_settings()
        self.model_id = model_id or settings.aerovana_gemini_model
        self.name = f"Gemini Vision ({self.model_id})"
        self.api_key = api_key if api_key is not None else settings.gemini_api_key

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        if not self.api_key:
            return "unconfigured", "Set GEMINI_API_KEY to enable real Gemini multimodal evaluation."
        try:
            import google.genai  # noqa: F401
        except ImportError:
            return "unavailable", "google-genai SDK is not installed."
        return "available", f"Configured with model {self.model_id}."

    def answer_question(self, image_path: Path, question: str) -> VisionPrediction:
        current_status, msg = self.status()
        if current_status != "available":
            return VisionPrediction(
                status="provider_unavailable",
                execution_ms=0,
                error=msg or "Gemini provider is not configured.",
            )

        if not image_path.exists():
            return VisionPrediction(
                status="error",
                execution_ms=0,
                error=f"Image file not found: {image_path}",
            )

        t0 = time.perf_counter()
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.api_key)
            image_bytes = image_path.read_bytes()
            prompt = (
                "You are inspecting an aerial flood-rescue image. "
                "Answer concisely using only the requested value "
                "(e.g., an integer, 'true'/'false', or 'left'/'right').\n\n"
                f"Question: {question}"
            )
            response = client.models.generate_content(
                model=self.model_id,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                    prompt,
                ],
            )
            elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
            text = (response.text or "").strip()
            return VisionPrediction(status="ok", response=text, execution_ms=elapsed_ms)
        except Exception as exc:
            elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
            return VisionPrediction(
                status="error",
                execution_ms=elapsed_ms,
                error=str(exc),
            )
