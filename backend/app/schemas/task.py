from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.nlp_scene import NLPSceneSpecification
from app.services.agnes_annotation_proposer import AnnotationProposalResult
from app.schemas.scene import (
    BenchmarkDivision,
    Capability,
    Difficulty,
    DifficultyTransformConfig,
    Environment,
    FloodSeverity,
    SceneConfig,
)


ValidationStatus = Literal["passed", "warning", "failed", "pending"]
HumanReviewStatus = Literal["unreviewed", "approved", "flagged"]
TaskStatus = Literal["queued", "generating", "completed", "failed"]
TaskLifecycleStage = Literal[
    "scene_specification_pending",
    "scene_specification_ready",
    "image_generation_in_progress",
    "image_generation_failed",
    "image_generated",
    "annotation_pending",
    "annotation_verified",
    "questions_generated",
    "benchmark_ready",
]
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
    visibility_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    original_mask_path: Optional[str] = None
    visible_mask_path: Optional[str] = None
    ground_truth_verified: bool = False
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
    is_scorable: bool = True
    uncertainty_note: Optional[str] = None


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
    division: Optional[BenchmarkDivision] = None
    source_background_id: Optional[str] = None
    source_background_metadata: Optional[dict[str, object]] = None
    image_generation_provider: Optional[str] = None
    image_generation_status: Optional[str] = None
    annotation_verification_status: Literal[
        "pending_verification", "draft", "verified", "no_target_visible"
    ] = "pending_verification"
    lifecycle_stage: Optional[TaskLifecycleStage] = None
    nlp_spec: Optional[NLPSceneSpecification] = None
    transform_config: Optional[DifficultyTransformConfig] = None
    ground_truth_verified: bool = False
    ai_proposals: Optional[AnnotationProposalResult] = None
    draft_annotations: list[SceneEntity] = Field(default_factory=list)


class VerifiedObjectInput(BaseModel):
    """Independent human/verifier annotation for a visible object in a generated image."""

    id: Optional[str] = None
    object_class: str = "rescue_boat"
    bounding_box: BoundingBox
    visibility: EntityVisibility = "visible"
    occlusion: OcclusionLevel = "none"
    visibility_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    situation: Optional[str] = None
    relationships: list[EntityRelationship] = Field(default_factory=list)


class ProposeAnnotationsRequest(BaseModel):
    """Optional overrides when requesting AI bounding-box proposals for a task image."""

    model_id: Optional[str] = None
    context: Optional[str] = None


class SaveDraftAnnotationsRequest(BaseModel):
    """Persist human-edited draft annotations without verifying or generating questions."""

    entities: list[VerifiedObjectInput] = Field(default_factory=list)
    notes: Optional[str] = None


class VerifyTaskAnnotationsRequest(BaseModel):
    """Request to record independent verified annotations on a generated image."""

    status: Literal["verified", "no_target_visible"] = "verified"
    entities: list[VerifiedObjectInput] = Field(default_factory=list)
    notes: Optional[str] = None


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
    division: Optional[BenchmarkDivision] = None
    source_background_id: Optional[str] = None
    ground_truth_verified: bool = False
    lifecycle_stage: Optional[TaskLifecycleStage] = None
