from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.scene import (
    Capability,
    Difficulty,
    Environment,
    FloodSeverity,
    SceneConfig,
)


ValidationStatus = Literal["passed", "warning", "failed", "pending"]
HumanReviewStatus = Literal["unreviewed", "approved", "flagged"]
TaskStatus = Literal["queued", "generating", "completed", "failed"]
GenerationStage = Literal[
    "configuring_scene",
    "generating_image",
    "creating_ground_truth",
    "generating_questions",
    "establishing_reference_answers",
    "validating_evidence",
]
EntityVisibility = Literal["visible", "partially_visible", "submerged"]
OcclusionLevel = Literal["none", "partial", "heavy"]
AnswerType = Literal["count", "boolean", "categorical", "spatial_relation"]
ScoringMethod = Literal[
    "exact_match",
    "numeric_tolerance",
    "set_match",
    "normalized_text",
]


class BoundingBox(BaseModel):
    """Axis-aligned bounding box in pixel coordinates (top-left origin)."""

    x: float
    y: float
    width: float
    height: float


class NormalizedBoundingBox(BaseModel):
    """Axis-aligned bounding box normalized to [0.0, 1.0] relative to image size."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(ge=0.0, le=1.0)
    height: float = Field(ge=0.0, le=1.0)


class NormalizedPoint(BaseModel):
    """Normalized 2D point in [0.0, 1.0] relative to image width/height."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class SceneImage(BaseModel):
    url: str
    width: int
    height: int


class EntityRelationship(BaseModel):
    type: str
    target_id: str


class SceneEntity(BaseModel):
    id: str
    object_class: str
    bounding_box: BoundingBox
    normalized_bounding_box: NormalizedBoundingBox
    center: NormalizedPoint
    visibility: EntityVisibility
    occlusion: OcclusionLevel
    relationships: list[EntityRelationship] = Field(default_factory=list)
    attributes: dict[str, object] = Field(default_factory=dict)


class VisualQuestion(BaseModel):
    id: str
    question: str
    capability: Capability
    reference_answer: str
    human_readable_answer: str = ""
    evidence_entity_ids: list[str]
    answer_type: AnswerType
    scoring_method: ScoringMethod
    validation_status: ValidationStatus = "pending"


class ValidationCheck(BaseModel):
    id: str
    label: str
    status: ValidationStatus
    detail: Optional[str] = None


class ValidationReport(BaseModel):
    status: ValidationStatus
    human_review_status: HumanReviewStatus = "unreviewed"
    human_review_notes: Optional[str] = None
    checks: list[ValidationCheck] = Field(default_factory=list)
    validated_at: str


class HumanReviewRequest(BaseModel):
    status: HumanReviewStatus
    notes: Optional[str] = None


class VisualTask(BaseModel):
    id: str
    status: TaskStatus
    generation_stage: Optional[GenerationStage] = None
    error: Optional[str] = None
    created_at: str
    description: str
    config: SceneConfig
    image: Optional[SceneImage] = None
    entities: list[SceneEntity] = Field(default_factory=list)
    questions: list[VisualQuestion] = Field(default_factory=list)
    validation: Optional[ValidationReport] = None


class TaskSummary(BaseModel):
    id: str
    status: TaskStatus
    created_at: str
    environment: Environment
    flood_severity: FloodSeverity
    capability: Capability
    difficulty: Difficulty
    validation_status: ValidationStatus
    question_count: int
    thumbnail_url: Optional[str] = None
