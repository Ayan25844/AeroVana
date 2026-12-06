from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Optional

from PIL import Image

from app.providers.vision.base import VisionPrediction
from app.schemas.evaluation import ProviderStatus


class MockVisionProvider:
    """Deterministic mock vision adapter for repeatable testing without external APIs."""

    provider = "mock"

    def __init__(self, model_id: str = "mock-vision-v1", name: str = "Mock Vision v1 (Deterministic)", noisy: bool = False):
        self.model_id = model_id
        self.name = name
        self.noisy = noisy

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        return "available", "Deterministic local mock adapter ready (for testing only; not a real VLM)."

    def answer_question(
        self, image_path: Path, question: str, answer_type: Optional[str] = None
    ) -> VisionPrediction:
        t0 = time.perf_counter()
        if not image_path.exists():
            return VisionPrediction(
                status="error",
                execution_ms=0,
                error=f"Image file not found: {image_path}",
            )

        # Verify image can be opened and hash its pixels (never reads hidden ground truth)
        with Image.open(image_path) as img:
            digest = hashlib.sha256(img.tobytes()[:4096]).digest()

        q_lower = question.lower()
        selector = digest[0]

        if "how many people" in q_lower:
            resp = str((selector % 3) + (2 if self.noisy else 1))
        elif "how many rescue boats" in q_lower:
            resp = str((selector % 2) + (2 if self.noisy else 1))
        elif "left or right" in q_lower:
            if self.noisy:
                resp = "right" if (selector % 2 == 0) else "left"
            else:
                resp = "left" if (selector % 2 == 0) else "right"
        elif "partially obscured" in q_lower:
            resp = "false" if self.noisy else "true"
        elif "blocked by debris" in q_lower:
            resp = "false" if self.noisy else "true"
        else:
            resp = "unknown"

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return VisionPrediction(
            status="ok",
            response=resp,
            execution_ms=elapsed_ms,
        )
