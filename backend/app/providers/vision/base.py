from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Protocol

from app.schemas.evaluation import ProviderStatus


@dataclass
class VisionPrediction:
    status: Literal["ok", "provider_unavailable", "error"]
    response: Optional[str] = None
    execution_ms: int = 0
    error: Optional[str] = None


class VisionProvider(Protocol):
    """Pluggable interface for multimodal vision models under evaluation."""

    model_id: str
    name: str
    provider: str

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        """Return current availability status and optional message."""
        ...

    def answer_question(self, image_path: Path, question: str) -> VisionPrediction:
        """Inspect ONLY the image and question to produce an answer."""
        ...
