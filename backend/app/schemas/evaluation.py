from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.scene import Capability
from app.schemas.task import ScoringMethod, TaskSummary, VisualQuestion


RunStatus = Literal["queued", "running", "completed", "partial", "failed"]
ProviderStatus = Literal[
    "integration_implemented",
    "api_key_missing",
    "api_key_configured_unverified",
    "credentials_verified",
    "image_inference_verified",
    "temporarily_unavailable",
    "unsupported_image_input",
    "invalid_configuration",
    "rate_limited",
    "available",
]
ModelTier = Literal["frontier", "mid_tier", "lightweight"]
FreeTierStatus = Literal[
    "zero_cost_model",
    "free_tier_account_access",
    "trial_credits",
    "paid_token_pricing",
    "unknown_pricing",
]
PipelineStatus = Literal["operational", "degraded", "unavailable", "not_configured"]
PipelineComponent = Literal[
    "database",
    "scene_generation",
    "ground_truth_generation",
    "question_generation",
    "reference_answer_validation",
    "model_evaluation",
]
ErrorCategory = Literal[
    "counting_error",
    "spatial_misjudgment",
    "occlusion_missed",
    "hallucinated_object",
    "obstacle_misidentified",
    "format_error",
    "no_answer",
    "provider_error",
]


class EvaluationRequest(BaseModel):
    task_id: str
    model_ids: list[str] = Field(min_length=1)
    question_ids: Optional[list[str]] = None


class ManualEvaluationRequest(BaseModel):
    task_id: str
    model_id: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    provider_label: str = "manual_external"
    responses: dict[str, str] = Field(min_length=1)


class ModelAnswer(BaseModel):
    question_id: str
    model_id: str
    response: Optional[str] = None
    reference_answer: Optional[str] = None
    score: Optional[float] = None
    is_correct: Optional[bool] = None
    scoring_method: ScoringMethod
    evaluation_status: Literal["scored", "manual_review", "provider_unavailable", "error"] = "scored"
    execution_ms: Optional[int] = None
    error: Optional[str] = None
    error_category: Optional[ErrorCategory] = None
    actual_model_id: Optional[str] = None
    normalized_response: Optional[str] = None
    conversion_metadata: Optional[dict[str, Any]] = None
    finish_reason: Optional[str] = None
    reasoning_config: Optional[dict[str, Any]] = None
    token_usage: Optional[dict[str, int]] = None
    original_dimensions: Optional[list[int]] = None
    effective_dimensions: Optional[list[int]] = None
    image_transformation: Optional[str] = None


class ModelRunResult(BaseModel):
    model_id: str
    model_name: str
    status: RunStatus
    accuracy: Optional[float] = None
    execution_ms: Optional[int] = None
    error: Optional[str] = None
    accuracy_by_capability: dict[str, float] = Field(default_factory=dict)
    provider: Optional[str] = None
    actual_model_id: Optional[str] = None
    is_mock: bool = False
    is_exploratory_router: bool = False
    rate_limited: bool = False
    reasoning_config: Optional[dict[str, Any]] = None
    total_tokens: Optional[int] = None
    total_questions: int = 0
    scored_questions: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    format_error_count: int = 0
    provider_error_count: int = 0


class EvaluationResult(BaseModel):
    id: str
    status: RunStatus
    created_at: str
    task: TaskSummary
    questions: list[VisualQuestion]
    models: list[ModelRunResult]
    answers: list[ModelAnswer]


class EvaluationSummary(BaseModel):
    id: str
    task_id: str
    created_at: str
    status: RunStatus
    model_count: int
    accuracy: Optional[float] = None


class AccuracyBucket(BaseModel):
    key: str
    label: str
    accuracy: Optional[float] = None
    sample_size: int


class ModelAccuracy(BaseModel):
    model_id: str
    model_name: str
    accuracy: Optional[float] = None
    sample_size: int


class CountBucket(BaseModel):
    key: str
    label: str
    count: int


class ErrorCategoryCount(BaseModel):
    category: ErrorCategory
    count: int


class PerformanceBucket(BaseModel):
    range: str
    count: int


class AnalyticsTotals(BaseModel):
    tasks: int
    validated_tasks: int
    evaluation_runs: int
    overall_accuracy: Optional[float] = None


class AnalyticsSummary(BaseModel):
    generated_at: str
    totals: AnalyticsTotals
    capability_distribution: list[CountBucket]
    accuracy_by_capability: list[AccuracyBucket]
    accuracy_by_difficulty: list[AccuracyBucket]
    accuracy_by_environment: list[AccuracyBucket]
    model_comparison: list[ModelAccuracy]
    error_categories: list[ErrorCategoryCount]
    performance_distribution: list[PerformanceBucket]
    recent_tasks: list[TaskSummary]
    recent_evaluations: list[EvaluationSummary]


class ModelProviderInfo(BaseModel):
    model_id: str
    name: str
    provider: str
    status: ProviderStatus
    status_message: Optional[str] = None
    model_family: str = "unknown"
    model_size: Optional[str] = None
    tier: ModelTier = "mid_tier"
    supports_image_input: bool = True
    free_tier_status: FreeTierStatus = "unknown_pricing"
    pricing_summary: Optional[str] = None
    rate_limit_summary: Optional[str] = None
    data_use_disclosure: Optional[str] = None
    required_env_var: Optional[str] = None
    docs_url: Optional[str] = None
    is_mock: bool = False
    is_exploratory_router: bool = False
    is_restricted_legacy: bool = False
    underlying_model: Optional[str] = None


class PipelineStatusEntry(BaseModel):
    component: PipelineComponent
    status: PipelineStatus
    last_run_at: Optional[str] = None
    message: Optional[str] = None


class ImageProviderInfo(BaseModel):
    name: str
    model: Optional[str] = None
    status: ProviderStatus
    status_message: Optional[str] = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    environment: str
    image_provider: ImageProviderInfo
    vision_models: list[ModelProviderInfo]
    pipeline: list[PipelineStatusEntry]


class DivisionComparisonRow(BaseModel):
    model_id: str
    model_name: str
    normal_accuracy: Optional[float] = None
    moderate_accuracy: Optional[float] = None
    difficult_accuracy: Optional[float] = None
    overall_accuracy: Optional[float] = None
    detection_accuracy: Optional[float] = None
    counting_accuracy: Optional[float] = None
    localization_accuracy: Optional[float] = None
    occlusion_accuracy: Optional[float] = None
    performance_degradation: Optional[float] = None
    sample_count: int = 0
    rank: Optional[int] = None


class DivisionComparisonReport(BaseModel):
    generated_at: str
    strongest_difficult_model_id: Optional[str] = None
    strongest_difficult_model_name: Optional[str] = None
    is_demo_data: bool = False
    rows: list[DivisionComparisonRow] = Field(default_factory=list)
    error_breakdown: list[ErrorCategoryCount] = Field(default_factory=list)
