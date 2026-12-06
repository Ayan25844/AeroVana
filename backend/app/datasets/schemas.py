from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.task import HumanReviewStatus


DatasetSourceName = Literal["aifloodsense", "floodnet"]

RejectionReason = Literal[
    "unsupported_format",
    "corrupt_image",
    "below_min_resolution",
    "exact_duplicate",
]

SuitabilityStatus = Literal[
    "annotation_backed_review_required",
    "unverified_manual_review_required",
]


class FilterConfig(BaseModel):
    """Configurable filtering and curation settings for downloaded datasets."""

    min_width: int = Field(default=640, ge=1)
    min_height: int = Field(default=480, ge=1)
    limit: int = Field(default=100, ge=1)
    supported_extensions: tuple[str, ...] = (
        ".jpg",
        ".jpeg",
        ".png",
        ".tif",
        ".tiff",
        ".webp",
    )
    perceptual_hash_threshold: int = Field(default=6, ge=0, le=64)


class RejectedImageRecord(BaseModel):
    """Audit record for an image rejected during curation."""

    source_dataset: DatasetSourceName
    original_filename: str
    relative_path: str
    reason: RejectionReason
    width: Optional[int] = None
    height: Optional[int] = None
    sha256: Optional[str] = None
    detail: Optional[str] = None


class ObjectCheckRecord(BaseModel):
    """Tracks whether existing foreground objects were checked before compositing."""

    status: Literal["pending", "checked"] = "pending"
    required_classes: list[str] = Field(
        default_factory=lambda: ["person", "vehicle", "boat", "debris", "building"]
    )
    notes: Optional[str] = None


class DatasetManifestEntry(BaseModel):
    """Metadata record for a single curated candidate image."""

    id: str
    source_dataset: DatasetSourceName
    original_filename: str
    original_relative_path: str
    local_path: str
    width: int
    height: int
    format: str
    sha256: str
    perceptual_hash: str
    near_duplicate_of: Optional[str] = None
    near_duplicate_distance: Optional[int] = None
    suitability_status: SuitabilityStatus = "unverified_manual_review_required"
    suitability_notes: str = (
        "Manual visual review required to confirm aerial flood background suitability."
    )
    licence_name: str
    licence_url: Optional[str] = None
    annotation_paths: list[str] = Field(default_factory=list)
    original_labels: dict[str, Any] = Field(default_factory=dict)
    human_review_status: HumanReviewStatus = "unreviewed"
    compositing_approved: bool = False
    object_check: ObjectCheckRecord = Field(default_factory=ObjectCheckRecord)


class DatasetManifest(BaseModel):
    """Top-level manifest describing curated candidate images and rejections."""

    generated_at: str
    sources_requested: list[DatasetSourceName]
    limit: int
    min_width: int
    min_height: int
    total_scanned: int
    curated_count: int
    rejected_count: int
    near_duplicate_flagged_count: int
    contact_sheets: list[str] = Field(default_factory=list)
    licences: dict[str, dict[str, Any]] = Field(default_factory=dict)
    entries: list[DatasetManifestEntry] = Field(default_factory=list)
    rejected: list[RejectedImageRecord] = Field(default_factory=list)
