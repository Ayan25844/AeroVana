from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.task import HumanReviewStatus, NormalizedBoundingBox


EnvironmentType = Literal[
    "residential",
    "urban",
    "agricultural",
    "open_area",
    "industrial",
    "mixed",
    "unknown",
]

EnvironmentSuggestion = Literal[
    "residential",
    "urban",
    "agricultural_candidate",
    "agricultural",
    "open_area",
    "industrial",
    "mixed",
    "unknown",
]

CameraView = Literal["top_down", "oblique", "front_oblique", "unknown"]

FloodSeverity = Literal["low", "medium", "high", "uncertain"]

MaskValidationStatus = Literal["valid", "missing", "invalid"]

ClassificationSource = Literal["auto_suggested", "human_confirmed"]


class VisualCharacteristics(BaseModel):
    """Availability of key visual elements in a background image."""

    water_available: Optional[bool] = None
    buildings_available: Optional[bool] = None
    roads_available: Optional[bool] = None
    vegetation_available: Optional[bool] = None
    rooftops_available: Optional[bool] = None
    open_water_available: Optional[bool] = None


class ObjectCountEstimate(BaseModel):
    """Count of an existing visible object class, with explicit unknown support."""

    count: Optional[int] = Field(default=None, ge=0)
    status: Literal["unknown", "annotation_derived", "human_confirmed"] = "unknown"
    source_question: Optional[str] = None
    raw_answer: Optional[str] = None


class ExistingObjectsSummary(BaseModel):
    """Visible foreground objects present in the background before compositing."""

    people: ObjectCountEstimate = Field(default_factory=ObjectCountEstimate)
    boats: ObjectCountEstimate = Field(default_factory=ObjectCountEstimate)
    vehicles: ObjectCountEstimate = Field(default_factory=ObjectCountEstimate)
    buildings: ObjectCountEstimate = Field(default_factory=ObjectCountEstimate)
    other_objects: list[str] = Field(default_factory=list)


class PlacementZone(BaseModel):
    """Normalized [0, 1] bounding region for candidate or confirmed placement."""

    region: NormalizedBoundingBox
    review_status: HumanReviewStatus = "unreviewed"
    source: ClassificationSource = "auto_suggested"
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_region_bounds(self) -> "PlacementZone":
        if self.region.x + self.region.width > 1.0 + 1e-6:
            raise ValueError(
                f"PlacementZone x + width ({self.region.x + self.region.width}) exceeds 1.0."
            )
        if self.region.y + self.region.height > 1.0 + 1e-6:
            raise ValueError(
                f"PlacementZone y + height ({self.region.y + self.region.height}) exceeds 1.0."
            )
        return self


class MaskMetrics(BaseModel):
    """Validation status and pixel ratios computed from a verified segmentation mask."""

    validation_status: MaskValidationStatus = "missing"
    validation_error: Optional[str] = None
    mask_path: Optional[str] = None
    flood_pixel_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    building_pixel_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    sky_pixel_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    background_pixel_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class BackgroundMetadata(BaseModel):
    """Pydantic-validated background classification and compositing-readiness metadata."""

    background_id: str
    source_dataset: str
    original_filename: str
    local_path: str
    image_exists: bool = True
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    sha256: str
    licence_name: str
    licence_url: Optional[str] = None

    # Original dataset annotations preserved separately from derived classifications
    annotation_paths: list[str] = Field(default_factory=list)
    original_annotations: dict[str, Any] = Field(default_factory=dict)

    # Mask validation & pixel ratios
    mask_metrics: MaskMetrics = Field(default_factory=MaskMetrics)

    # Derived / human-confirmed classifications
    environment_type: EnvironmentType = "unknown"
    environment_suggestion: Optional[EnvironmentSuggestion] = None
    camera_view: CameraView = "unknown"
    camera_view_suggestion: Optional[CameraView] = None
    flood_severity: FloodSeverity = "uncertain"

    visual_characteristics: VisualCharacteristics = Field(
        default_factory=VisualCharacteristics
    )
    existing_objects: ExistingObjectsSummary = Field(
        default_factory=ExistingObjectsSummary
    )

    # Automatically suggested water regions kept strictly separate from boat_placement_zones
    candidate_water_regions: list[PlacementZone] = Field(default_factory=list)
    person_placement_zones: list[PlacementZone] = Field(default_factory=list)
    boat_placement_zones: list[PlacementZone] = Field(default_factory=list)
    vehicle_placement_zones: list[PlacementZone] = Field(default_factory=list)

    # Review & provenance fields
    human_review_status: HumanReviewStatus = "unreviewed"
    compositing_approved: bool = False
    classification_source: ClassificationSource = "auto_suggested"
    human_confirmed_fields: list[str] = Field(default_factory=list)
    classification_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    review_notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_compositing_approval(self) -> "BackgroundMetadata":
        if self.compositing_approved and self.human_review_status != "approved":
            raise ValueError(
                "compositing_approved cannot be True unless human_review_status is 'approved'."
            )
        return self


class BackgroundMetadataCatalog(BaseModel):
    """Persistent catalog of background metadata entries."""

    generated_at: str
    manifest_path: str
    total_backgrounds: int
    missing_images_count: int = 0
    invalid_masks_count: int = 0
    approved_count: int = 0
    unreviewed_count: int = 0
    flagged_count: int = 0
    entries: list[BackgroundMetadata] = Field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "BackgroundMetadataCatalog":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, path: Path) -> None:
        self.recompute_counts()
        self.generated_at = datetime.now(timezone.utc).isoformat()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    def recompute_counts(self) -> None:
        self.total_backgrounds = len(self.entries)
        self.missing_images_count = sum(1 for e in self.entries if not e.image_exists)
        self.invalid_masks_count = sum(
            1 for e in self.entries if e.mask_metrics.validation_status != "valid"
        )
        self.approved_count = sum(
            1 for e in self.entries if e.human_review_status == "approved"
        )
        self.unreviewed_count = sum(
            1 for e in self.entries if e.human_review_status == "unreviewed"
        )
        self.flagged_count = sum(
            1 for e in self.entries if e.human_review_status == "flagged"
        )


REVIEWABLE_FIELDS = {
    "environment_type",
    "camera_view",
    "flood_severity",
    "visual_characteristics",
    "existing_objects",
    "person_placement_zones",
    "boat_placement_zones",
    "vehicle_placement_zones",
    "human_review_status",
    "compositing_approved",
    "classification_confidence",
    "review_notes",
}


def _merge_placement_zones(
    existing_zones: list[PlacementZone],
    fresh_zones: list[PlacementZone],
) -> list[PlacementZone]:
    """Preserve human-reviewed placement zones and decisions across --resume."""
    reviewed_existing = [
        z
        for z in existing_zones
        if z.review_status != "unreviewed" or z.source == "human_confirmed"
    ]
    if not reviewed_existing:
        return fresh_zones

    # Preserve reviewed zones; append any fresh zones whose region isn't already covered
    existing_regions = {z.region.model_dump_json() for z in reviewed_existing}
    merged = list(reviewed_existing)
    for fz in fresh_zones:
        if fz.region.model_dump_json() not in existing_regions:
            merged.append(fz)
    return merged


def merge_preserving_human_corrections(
    existing: BackgroundMetadata,
    fresh: BackgroundMetadata,
) -> BackgroundMetadata:
    """Merge a freshly generated suggestion into an existing entry without overwriting human edits."""
    merged_data = fresh.model_dump()
    existing_data = existing.model_dump()

    for field_name in set(existing.human_confirmed_fields) & REVIEWABLE_FIELDS:
        merged_data[field_name] = existing_data[field_name]

    # Always preserve human-reviewed placement-zone decisions and notes
    for zone_field in (
        "candidate_water_regions",
        "person_placement_zones",
        "boat_placement_zones",
        "vehicle_placement_zones",
    ):
        if zone_field not in existing.human_confirmed_fields:
            merged_zones = _merge_placement_zones(
                getattr(existing, zone_field),
                getattr(fresh, zone_field),
            )
            merged_data[zone_field] = [z.model_dump() for z in merged_zones]

    # Always preserve human review decisions, provenance, and notes
    merged_data["human_review_status"] = existing.human_review_status
    merged_data["compositing_approved"] = existing.compositing_approved
    merged_data["classification_source"] = existing.classification_source
    merged_data["human_confirmed_fields"] = list(existing.human_confirmed_fields)
    if existing.review_notes is not None:
        merged_data["review_notes"] = existing.review_notes

    return BackgroundMetadata.model_validate(merged_data)


def apply_human_review_patch(
    entry: BackgroundMetadata,
    patch: dict[str, Any],
) -> BackgroundMetadata:
    """Apply a validated human or Copilot-assisted review patch to a BackgroundMetadata entry."""
    data = entry.model_dump()
    confirmed = set(entry.human_confirmed_fields)

    for key, value in patch.items():
        if key == "background_id":
            continue
        if key not in REVIEWABLE_FIELDS:
            raise ValueError(f"Field '{key}' is not a reviewable metadata field.")
        data[key] = value
        if key not in {"human_review_status", "compositing_approved", "review_notes"}:
            confirmed.add(key)

    if confirmed:
        data["classification_source"] = "human_confirmed"
    data["human_confirmed_fields"] = sorted(confirmed)
    return BackgroundMetadata.model_validate(data)
