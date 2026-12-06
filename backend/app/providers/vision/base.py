from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any, Literal, Optional, Protocol

from PIL import Image, UnidentifiedImageError

if TYPE_CHECKING:
    from app.schemas.evaluation import ProviderStatus


BENCHMARK_SYSTEM_INSTRUCTION = (
    "You are inspecting an aerial flood-rescue image for a visual reasoning benchmark. "
    "Answer based strictly on what is visible in the image. "
    "Respond concisely using only the requested value or JSON format "
    "(e.g., an integer, 'true'/'false', 'left'/'right', or normalized bounding box JSON)."
)


def build_benchmark_question_prompt(question: str, answer_type: Optional[str] = None) -> str:
    """Build the identical, ground-truth-free prompt sent to every evaluated VLM."""
    q_lower = question.lower()
    if answer_type == "count":
        format_rule = "Output requirement: respond with a single integer only (e.g., 2)."
    elif answer_type == "boolean":
        format_rule = "Output requirement: respond with only 'true' or 'false'."
    elif answer_type == "spatial_relation" and "bounding box" in q_lower:
        format_rule = (
            'Output requirement: respond with ONLY a JSON object containing x, y, width, and height '
            'normalized from 0.0 to 1.0: {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0}.'
        )
    elif answer_type == "spatial_relation":
        format_rule = "Output requirement: respond with only the directional relation (e.g., 'left' or 'right')."
    elif answer_type == "categorical":
        format_rule = (
            "Output requirement: respond with only the exact category label requested in the question "
            "(e.g., 'visible', 'partially_visible', or 'submerged')."
        )
    else:
        format_rule = ""

    rule_block = f"\n{format_rule}" if format_rule else ""
    return f"{BENCHMARK_SYSTEM_INSTRUCTION}{rule_block}\n\nQuestion: {question.strip()}"


def strip_code_fences(text: str) -> str:
    """Strip optional markdown ```json ... ``` fences from model output."""
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else stripped


def redact_secret(text: str, secret: Optional[str]) -> str:
    """Ensure API keys are never exposed in logs, predictions, or HTTP errors."""
    if not secret or not secret.strip():
        return text
    return text.replace(secret.strip(), "[REDACTED]")


def inspect_image_for_vlm(image_path: Path) -> tuple[bytes, str, str, int, int]:
    """Validate an image on disk without cropping/resizing and return bytes, mime, data URI, width, height."""
    if not image_path.is_file():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    raw_bytes = image_path.read_bytes()
    try:
        with Image.open(image_path) as img:
            img.verify()
        with Image.open(image_path) as img:
            img.load()
            width, height = img.size
            fmt = (img.format or "PNG").upper()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"Invalid image format for '{image_path.name}': {exc}") from exc

    mime = "image/png" if fmt == "PNG" else ("image/webp" if fmt == "WEBP" else "image/jpeg")
    data_uri = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
    return raw_bytes, mime, data_uri, width, height


@dataclass
class VisionPrediction:
    status: Literal["ok", "provider_unavailable", "error"]
    response: Optional[str] = None
    execution_ms: int = 0
    error: Optional[str] = None
    actual_model_id: Optional[str] = None
    token_usage: Optional[dict[str, int]] = None
    original_dimensions: Optional[list[int]] = None
    effective_dimensions: Optional[list[int]] = None
    image_transformation: Optional[str] = None
    error_code: Optional[str] = None
    finish_reason: Optional[str] = None
    reasoning_config: Optional[dict[str, Any]] = None


class VisionProvider(Protocol):
    """Pluggable interface for multimodal vision models under evaluation."""

    model_id: str
    name: str
    provider: str

    def status(self) -> tuple[ProviderStatus, Optional[str]]:
        """Return current availability status and optional message."""
        ...

    def answer_question(
        self, image_path: Path, question: str, answer_type: Optional[str] = None
    ) -> VisionPrediction:
        """Inspect ONLY the image and question to produce an answer."""
        ...
