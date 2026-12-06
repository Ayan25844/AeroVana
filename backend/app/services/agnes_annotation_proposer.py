from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Literal, Optional

import httpx
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.providers.vision.base import (
    inspect_image_for_vlm,
    redact_secret,
    strip_code_fences,
)


AGNES_CHAT_ENDPOINT = "https://apihub.agnes-ai.com/v1/chat/completions"
DEFAULT_AGNES_VISION_MODEL = "agnes-3.0-flash"

ALLOWED_OBJECT_CLASSES = ("human", "animal", "rescue_vessel", "rescue_vehicle")
ALLOWED_VISIBILITIES = ("full", "partial", "heavily_occluded")

ProposedObjectClass = Literal["human", "animal", "rescue_vessel", "rescue_vehicle"]
ProposedVisibility = Literal["full", "partial", "heavily_occluded"]


class AgnesProposalError(RuntimeError):
    """Base error for Agnes automated annotation proposal failures."""


class AgnesProposalConfigError(AgnesProposalError):
    """Raised when AGNES_API_KEY is missing."""


class AgnesProposalResponseError(AgnesProposalError):
    """Raised when the Agnes vision endpoint returns an unusable response."""


class ProposedDetection(BaseModel):
    """Single normalized bounding-box proposal from Agnes vision."""

    object_id: str = Field(min_length=1)
    object_class: ProposedObjectClass
    bounding_box: list[float] = Field(min_length=4, max_length=4)
    visibility: ProposedVisibility
    confidence: float = Field(ge=0.0, le=1.0)
    notes: Optional[str] = None


class UncertainOrFlaggedDetection(BaseModel):
    """Detection that is uncertain, potentially hallucinated, or failed validation."""

    label: str
    reason: str
    raw_entry: Optional[dict[str, Any]] = None


class AnnotationProposalResult(BaseModel):
    """Complete unverified AI annotation proposal bundle for one image."""

    image_path: str
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    model_id: str
    provider: str = "agnes_ai"
    ground_truth_verified: Literal[False] = False
    proposal_status: Literal["unverified_ai_proposal"] = "unverified_ai_proposal"
    detections: list[ProposedDetection] = Field(default_factory=list)
    uncertain_detections: list[UncertainOrFlaggedDetection] = Field(default_factory=list)
    missing_detections_note: Optional[str] = None
    potential_hallucinations: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    generated_at: str


CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "human": (239, 68, 68),          # red
    "animal": (245, 158, 11),        # amber
    "rescue_vessel": (16, 185, 129), # emerald
    "rescue_vehicle": (59, 130, 246),# blue
}


def _validate_bbox(raw_bbox: Any) -> tuple[bool, list[float], str]:
    if not isinstance(raw_bbox, list) or len(raw_bbox) != 4:
        return False, [], "bounding_box must be a 4-element list [x_min, y_min, x_max, y_max]"
    try:
        coords = [float(v) for v in raw_bbox]
    except (TypeError, ValueError):
        return False, [], "bounding_box values must be numeric"
    if any(math.isnan(v) or math.isinf(v) for v in coords):
        return False, [], "bounding_box contains non-finite values"
    x_min, y_min, x_max, y_max = coords
    if not (0.0 <= x_min <= 1.0 and 0.0 <= y_min <= 1.0 and 0.0 <= x_max <= 1.0 and 0.0 <= y_max <= 1.0):
        return False, [], f"coordinates {coords} are outside normalized [0, 1] range"
    if x_min >= x_max or y_min >= y_max:
        return False, [], f"invalid coordinate ordering in {coords} (expected x_min < x_max and y_min < y_max)"
    return True, [round(v, 4) for v in coords], ""


def _build_vision_prompt(context: Optional[str] = None) -> str:
    context_line = f"\nOptional scene context: {context.strip()}\n" if context and context.strip() else ""
    return (
        "Inspect this aerial flood-rescue image and propose bounding boxes ONLY for actually visible target objects.\n"
        "Allowed object_class values: human, animal, rescue_vessel, rescue_vehicle.\n"
        "Allowed visibility values: full, partial, heavily_occluded.\n"
        "All bounding_box coordinates must be normalized in [0.0, 1.0] as [x_min, y_min, x_max, y_max] "
        "where (0,0) is top-left and (1,1) is bottom-right, with x_min < x_max and y_min < y_max.\n"
        f"{context_line}"
        "Return ONLY valid JSON with this exact schema:\n"
        "{\n"
        '  "detections": [\n'
        "    {\n"
        '      "object_id": "human_1",\n'
        '      "object_class": "human",\n'
        '      "bounding_box": [0.10, 0.20, 0.15, 0.28],\n'
        '      "visibility": "full",\n'
        '      "confidence": 0.92,\n'
        '      "notes": "optional short visual note"\n'
        "    }\n"
        "  ],\n"
        '  "uncertain_detections": [\n'
        '    {"label": "possible person near roof edge", "reason": "low contrast / small size"}\n'
        "  ],\n"
        '  "missing_detections_note": "note any expected or hard-to-see targets that may be missed, or null",\n'
        '  "potential_hallucinations": ["list any ambiguous blobs that could be false positives"]\n'
        "}\n"
        "Do not invent objects that are not visible. If unsure, put them in uncertain_detections."
    )


class AgnesAnnotationProposer:
    """Calls Agnes vision-capable chat endpoint to propose unverified bounding boxes."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_id: str = DEFAULT_AGNES_VISION_MODEL,
        endpoint_url: str = AGNES_CHAT_ENDPOINT,
        timeout_seconds: float = 60.0,
        http_client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.agnes_api_key
        self.model_id = model_id
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client

    def _resolve_api_key(self) -> str:
        key = (self._api_key or "").strip()
        if not key:
            raise AgnesProposalConfigError(
                "Missing Agnes API key. Set AGNES_API_KEY in backend/.env or environment."
            )
        return key

    def propose(self, image_path: Path, context: Optional[str] = None) -> AnnotationProposalResult:
        api_key = self._resolve_api_key()
        try:
            _, _, data_uri, width, height = inspect_image_for_vlm(image_path)
        except ValueError as exc:
            raise AgnesProposalResponseError(f"Cannot read image '{image_path}': {exc}") from exc
        if width <= 0 or height <= 0:
            raise AgnesProposalResponseError(f"Invalid image dimensions: {width}x{height}")

        payload = {
            "model": self.model_id,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _build_vision_prompt(context)},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }
            ],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        client = self._http_client or httpx.Client(timeout=self.timeout_seconds)
        should_close = self._http_client is None
        try:
            response = client.post(
                self.endpoint_url,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise AgnesProposalError(f"Agnes vision HTTP error: {type(exc).__name__}") from exc
        finally:
            if should_close:
                client.close()

        if response.status_code != 200:
            safe_body = redact_secret(response.text[:300], api_key)
            raise AgnesProposalResponseError(
                f"Agnes vision API returned HTTP {response.status_code}: {safe_body}"
            )

        try:
            body = response.json()
            raw_content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AgnesProposalResponseError(
                f"Agnes vision response missing choices[0].message.content: {exc}"
            ) from exc

        cleaned = strip_code_fences(str(raw_content))
        try:
            parsed = json.loads(cleaned)
        except ValueError as exc:
            raise AgnesProposalResponseError(
                f"Agnes vision output was not valid JSON: {exc}"
            ) from exc

        if not isinstance(parsed, dict):
            raise AgnesProposalResponseError("Agnes vision JSON root must be an object.")

        return self._validate_payload(parsed, image_path, width, height)

    def _validate_payload(
        self,
        parsed: dict[str, Any],
        image_path: Path,
        width: int,
        height: int,
    ) -> AnnotationProposalResult:
        detections: list[ProposedDetection] = []
        uncertain: list[UncertainOrFlaggedDetection] = []
        warnings: list[str] = []

        raw_detections = parsed.get("detections", [])
        if not isinstance(raw_detections, list):
            warnings.append("Field 'detections' was not a list; treated as empty.")
            raw_detections = []

        for idx, entry in enumerate(raw_detections, start=1):
            if not isinstance(entry, dict):
                warnings.append(f"Detection #{idx} is not a JSON object.")
                continue

            obj_id = str(entry.get("object_id") or f"obj_{idx}")
            obj_class = entry.get("object_class")
            if obj_class not in ALLOWED_OBJECT_CLASSES:
                msg = f"{obj_id}: unsupported object_class {obj_class!r}"
                warnings.append(msg)
                uncertain.append(
                    UncertainOrFlaggedDetection(label=obj_id, reason=msg, raw_entry=entry)
                )
                continue

            bbox_ok, norm_bbox, bbox_err = _validate_bbox(entry.get("bounding_box"))
            if not bbox_ok:
                msg = f"{obj_id}: {bbox_err}"
                warnings.append(msg)
                uncertain.append(
                    UncertainOrFlaggedDetection(label=obj_id, reason=msg, raw_entry=entry)
                )
                continue

            visibility = entry.get("visibility", "full")
            if visibility not in ALLOWED_VISIBILITIES:
                warnings.append(
                    f"{obj_id}: unrecognized visibility {visibility!r}; defaulted to 'partial'."
                )
                visibility = "partial"

            try:
                conf = float(entry.get("confidence", 0.5))
            except (TypeError, ValueError):
                conf = 0.5
                warnings.append(f"{obj_id}: non-numeric confidence; defaulted to 0.5.")
            if not (0.0 <= conf <= 1.0):
                warnings.append(f"{obj_id}: confidence {conf} clamped to [0, 1].")
                conf = max(0.0, min(1.0, conf))

            try:
                detections.append(
                    ProposedDetection(
                        object_id=obj_id,
                        object_class=obj_class,
                        bounding_box=norm_bbox,
                        visibility=visibility,
                        confidence=round(conf, 4),
                        notes=entry.get("notes"),
                    )
                )
            except ValidationError as exc:
                msg = f"{obj_id}: schema validation failed ({exc})"
                warnings.append(msg)
                uncertain.append(
                    UncertainOrFlaggedDetection(label=obj_id, reason=msg, raw_entry=entry)
                )

        raw_uncertain = parsed.get("uncertain_detections", [])
        if isinstance(raw_uncertain, list):
            for item in raw_uncertain:
                if isinstance(item, dict):
                    uncertain.append(
                        UncertainOrFlaggedDetection(
                            label=str(item.get("label") or "unnamed"),
                            reason=str(item.get("reason") or "uncertain"),
                            raw_entry=item,
                        )
                    )
                elif isinstance(item, str) and item.strip():
                    uncertain.append(
                        UncertainOrFlaggedDetection(label=item.strip(), reason="uncertain")
                    )

        raw_hallucinations = parsed.get("potential_hallucinations", [])
        potential_hallucinations = (
            [str(h) for h in raw_hallucinations if str(h).strip()]
            if isinstance(raw_hallucinations, list)
            else []
        )

        missing_note = parsed.get("missing_detections_note")
        if missing_note is not None:
            missing_note = str(missing_note).strip() or None

        return AnnotationProposalResult(
            image_path=str(image_path),
            image_width=width,
            image_height=height,
            model_id=self.model_id,
            detections=detections,
            uncertain_detections=uncertain,
            missing_detections_note=missing_note,
            potential_hallucinations=potential_hallucinations,
            validation_warnings=warnings,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )


def _rects_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return not (ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0)


def compute_non_overlapping_label_rects(
    detections: list[ProposedDetection],
    width: int,
    height: int,
    banner_height: int = 24,
) -> list[tuple[int, int, int, int]]:
    """Compute readable, non-overlapping label rectangles without altering bounding boxes."""
    placed: list[tuple[int, int, int, int]] = []
    rects: list[tuple[int, int, int, int]] = []
    label_h = 16

    for det in detections:
        x_min, y_min, x_max, y_max = det.bounding_box
        px0 = int(round(x_min * width))
        py0 = int(round(y_min * height))
        px1 = int(round(x_max * width))
        py1 = int(round(y_max * height))
        label = f"{det.object_id} | {det.object_class} | {det.visibility} ({det.confidence:.2f})"
        label_w = min(max(60, len(label) * 6 + 8), max(60, width - 4))

        candidates: list[tuple[int, int]] = [
            (px0, py0 - label_h - 2),
            (px0, py1 + 2),
            (px1 + 4, py0),
            (px0 - label_w - 4, py0),
            (px0 + 2, py0 + 2),
        ]
        # Fallback vertical/horizontal grid offsets so dense clusters never overlap
        for step in range(1, 12):
            candidates.append((px0, py0 - (label_h + 2) * (step + 1)))
            candidates.append((px0, py1 + 2 + (label_h + 2) * step))
            candidates.append((px0 + 12 * step, py1 + 2 + (label_h + 2) * step))

        chosen: tuple[int, int, int, int] | None = None
        for cx, cy in candidates:
            x0 = max(2, min(cx, max(2, width - label_w - 2)))
            y0 = max(banner_height, min(cy, max(banner_height, height - label_h - 2)))
            cand_rect = (x0, y0, x0 + label_w, y0 + label_h)
            if not any(_rects_overlap(cand_rect, prev) for prev in placed):
                chosen = cand_rect
                break

        if chosen is None:
            x0 = max(2, min(px0, max(2, width - label_w - 2)))
            y0 = max(banner_height, min(py0 - label_h - 2, max(banner_height, height - label_h - 2)))
            chosen = (x0, y0, x0 + label_w, y0 + label_h)

        placed.append(chosen)
        rects.append(chosen)

    return rects


def render_annotated_preview(
    image_path: Path,
    proposal: AnnotationProposalResult,
    output_path: Path,
) -> Path:
    """Draw proposed normalized bounding boxes and non-overlapping labels onto a copy of the image."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(image_path) as base_img:
        canvas = base_img.convert("RGB")
        draw = ImageDraw.Draw(canvas)
        w, h = canvas.size

        # Banner marking this image as an unverified AI proposal
        draw.rectangle([(0, 0), (min(w, 420), 22)], fill=(24, 24, 27))
        draw.text((8, 5), "UNVERIFIED AI PROPOSAL - NOT GROUND TRUTH", fill=(250, 204, 21))

        label_rects = compute_non_overlapping_label_rects(proposal.detections, w, h)
        for det, (lx0, ly0, lx1, ly1) in zip(proposal.detections, label_rects):
            x_min, y_min, x_max, y_max = det.bounding_box
            px0 = int(round(x_min * w))
            py0 = int(round(y_min * h))
            px1 = int(round(x_max * w))
            py1 = int(round(y_max * h))
            color = CLASS_COLORS.get(det.object_class, (255, 255, 255))

            draw.rectangle([(px0, py0), (px1, py1)], outline=color, width=3)
            label = f"{det.object_id} | {det.object_class} | {det.visibility} ({det.confidence:.2f})"
            draw.rectangle([(lx0, ly0), (lx1, ly1)], fill=color)
            draw.text((lx0 + 4, ly0 + 2), label, fill=(0, 0, 0))

        canvas.save(output_path, format="PNG")
    return output_path


def build_proposal_report(
    proposal: AnnotationProposalResult,
    json_path: Path,
    preview_path: Path,
) -> str:
    """Format a concise Markdown report for the automated annotation experiment."""
    lines = [
        "# Agnes Automated Annotation Proposal Report (Phase 1)",
        "",
        f"- **Image**: `{proposal.image_path}` ({proposal.image_width}x{proposal.image_height})",
        f"- **Model**: `{proposal.model_id}` via `{proposal.provider}`",
        f"- **Status**: `{proposal.proposal_status}` (`ground_truth_verified={proposal.ground_truth_verified}`)",
        f"- **Generated at**: {proposal.generated_at}",
        f"- **JSON output**: `{json_path}`",
        f"- **Preview output**: `{preview_path}`",
        "",
        f"## Proposed Detections ({len(proposal.detections)})",
        "",
    ]
    if not proposal.detections:
        lines.append("No valid target detections were proposed.")
    else:
        lines.append("| Object ID | Class | Normalized Box `[x_min, y_min, x_max, y_max]` | Visibility | Confidence |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for d in proposal.detections:
            lines.append(
                f"| `{d.object_id}` | `{d.object_class}` | `{d.bounding_box}` | `{d.visibility}` | {d.confidence:.2f} |"
            )

    lines.extend(["", "## Uncertain / Rejected Detections", ""])
    if proposal.uncertain_detections:
        for u in proposal.uncertain_detections:
            lines.append(f"- **{u.label}**: {u.reason}")
    else:
        lines.append("None reported.")

    lines.extend(["", "## Missing & Potential Hallucinations", ""])
    lines.append(f"- **Missing detections note**: {proposal.missing_detections_note or 'None reported.'}")
    if proposal.potential_hallucinations:
        for h in proposal.potential_hallucinations:
            lines.append(f"- **Potential hallucination**: {h}")
    else:
        lines.append("- **Potential hallucinations**: None reported.")

    if proposal.validation_warnings:
        lines.extend(["", "## Validation Warnings", ""])
        for w in proposal.validation_warnings:
            lines.append(f"- {w}")

    return "\n".join(lines) + "\n"
