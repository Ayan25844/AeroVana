/*
 * Wire-format types for the AeroVana backend (snake_case, matching the Python API).
 * Every field here is part of the frontend/backend contract.
 */

export const ENVIRONMENTS = [
  'rural_village',
  'urban_settlement',
  'flooded_highway',
  'agricultural_region',
] as const
export const FLOOD_SEVERITIES = ['low', 'moderate', 'severe', 'extreme'] as const
export const WEATHER_CONDITIONS = ['clear', 'overcast', 'heavy_rainfall', 'fog'] as const
export const CAMERA_PERSPECTIVES = ['aerial_drone', 'high_angle_drone', 'oblique_aerial'] as const
export const CAPABILITIES = [
  'object_counting',
  'spatial_reasoning',
  'occlusion_visibility',
  'obstacle_identification',
  'cross_object_reasoning',
  'mixed',
] as const
export const DIFFICULTIES = ['easy', 'medium', 'hard', 'expert'] as const
export const VALIDATION_STATUSES = ['passed', 'warning', 'failed', 'pending'] as const
export const TASK_STATUSES = ['queued', 'generating', 'completed', 'failed'] as const
export const GENERATION_STAGES = [
  'configuring_scene',
  'generating_image',
  'creating_ground_truth',
  'generating_questions',
  'establishing_reference_answers',
  'validating_evidence',
] as const
export const ENTITY_VISIBILITY = ['visible', 'partially_visible', 'submerged'] as const
export const OCCLUSION_LEVELS = ['none', 'partial', 'heavy'] as const
export const ANSWER_TYPES = ['count', 'boolean', 'categorical', 'spatial_relation'] as const
export const SCORING_METHODS = ['exact_match', 'numeric_tolerance', 'set_match', 'normalized_text'] as const
export const ERROR_CATEGORIES = [
  'counting_error',
  'spatial_misjudgment',
  'occlusion_missed',
  'hallucinated_object',
  'obstacle_misidentified',
  'format_error',
  'no_answer',
  'provider_error',
] as const
export const RUN_STATUSES = ['queued', 'running', 'completed', 'failed'] as const
export const PROVIDER_STATUSES = ['available', 'unconfigured', 'unavailable'] as const
export const PIPELINE_STATUSES = ['operational', 'degraded', 'unavailable', 'not_configured'] as const
export const PIPELINE_COMPONENTS = [
  'scene_generation',
  'ground_truth_generation',
  'question_generation',
  'reference_answer_validation',
  'model_evaluation',
] as const

export type Environment = (typeof ENVIRONMENTS)[number]
export type FloodSeverity = (typeof FLOOD_SEVERITIES)[number]
export type WeatherCondition = (typeof WEATHER_CONDITIONS)[number]
export type CameraPerspective = (typeof CAMERA_PERSPECTIVES)[number]
export type Capability = (typeof CAPABILITIES)[number]
export type Difficulty = (typeof DIFFICULTIES)[number]
export type ValidationStatus = (typeof VALIDATION_STATUSES)[number]
export type TaskStatus = (typeof TASK_STATUSES)[number]
export type GenerationStage = (typeof GENERATION_STAGES)[number]
export type EntityVisibility = (typeof ENTITY_VISIBILITY)[number]
export type OcclusionLevel = (typeof OCCLUSION_LEVELS)[number]
export type AnswerType = (typeof ANSWER_TYPES)[number]
export type ScoringMethod = (typeof SCORING_METHODS)[number]
export type ErrorCategory = (typeof ERROR_CATEGORIES)[number]
export type RunStatus = (typeof RUN_STATUSES)[number]
export type ProviderStatus = (typeof PROVIDER_STATUSES)[number]
export type PipelineStatus = (typeof PIPELINE_STATUSES)[number]
export type PipelineComponent = (typeof PIPELINE_COMPONENTS)[number]

export interface SceneConfig {
  environment: Environment
  flood_severity: FloodSeverity
  weather: WeatherCondition
  camera_perspective: CameraPerspective
  capability: Capability
  difficulty: Difficulty
  additional_instructions: string | null
  seed: number | null
}

/** Pixel coordinates in the source image's own coordinate space. */
export interface BoundingBox {
  x: number
  y: number
  width: number
  height: number
}

export interface SceneImage {
  url: string
  width: number
  height: number
}

export interface EntityRelationship {
  type: string
  target_id: string
}

export interface SceneEntity {
  id: string
  object_class: string
  bounding_box: BoundingBox
  visibility: EntityVisibility
  occlusion: OcclusionLevel
  relationships: EntityRelationship[]
}

export interface VisualQuestion {
  id: string
  question: string
  capability: Capability
  reference_answer: string
  evidence_entity_ids: string[]
  answer_type: AnswerType
  scoring_method: ScoringMethod
  validation_status: ValidationStatus
}

export interface ValidationCheck {
  id: string
  label: string
  status: ValidationStatus
  detail: string | null
}

export interface ValidationReport {
  status: ValidationStatus
  checks: ValidationCheck[]
  validated_at: string
}

export interface VisualTask {
  id: string
  status: TaskStatus
  generation_stage: GenerationStage | null
  error: string | null
  created_at: string
  description: string
  config: SceneConfig
  image: SceneImage | null
  entities: SceneEntity[]
  questions: VisualQuestion[]
  validation: ValidationReport | null
}

export interface TaskSummary {
  id: string
  status: TaskStatus
  created_at: string
  environment: Environment
  flood_severity: FloodSeverity
  capability: Capability
  difficulty: Difficulty
  validation_status: ValidationStatus
  question_count: number
  thumbnail_url: string | null
}

export interface EvaluationRequest {
  task_id: string
  model_ids: string[]
  question_ids: string[] | null
}

export interface ModelAnswer {
  question_id: string
  model_id: string
  response: string | null
  is_correct: boolean | null
  scoring_method: ScoringMethod
  execution_ms: number | null
  error: string | null
  error_category: ErrorCategory | null
}

export interface ModelRunResult {
  model_id: string
  model_name: string
  status: RunStatus
  accuracy: number | null
  execution_ms: number | null
  error: string | null
  accuracy_by_capability: Partial<Record<Capability, number>>
}

export interface EvaluationResult {
  id: string
  status: RunStatus
  created_at: string
  task: TaskSummary
  questions: VisualQuestion[]
  models: ModelRunResult[]
  answers: ModelAnswer[]
}

export interface EvaluationSummary {
  id: string
  task_id: string
  created_at: string
  status: RunStatus
  model_count: number
  accuracy: number | null
}

export interface AnalyticsFilters {
  from: string | null
  to: string | null
  model_id: string | null
}

export interface AccuracyBucket {
  key: string
  label: string
  accuracy: number | null
  sample_size: number
}

export interface ModelAccuracy {
  model_id: string
  model_name: string
  accuracy: number | null
  sample_size: number
}

export interface CountBucket {
  key: string
  label: string
  count: number
}

export interface ErrorCategoryCount {
  category: ErrorCategory
  count: number
}

export interface PerformanceBucket {
  range: string
  count: number
}

export interface AnalyticsSummary {
  generated_at: string
  totals: {
    tasks: number
    validated_tasks: number
    evaluation_runs: number
    overall_accuracy: number | null
  }
  capability_distribution: CountBucket[]
  accuracy_by_capability: AccuracyBucket[]
  accuracy_by_difficulty: AccuracyBucket[]
  accuracy_by_environment: AccuracyBucket[]
  model_comparison: ModelAccuracy[]
  error_categories: ErrorCategoryCount[]
  performance_distribution: PerformanceBucket[]
  recent_tasks: TaskSummary[]
  recent_evaluations: EvaluationSummary[]
}

export interface ModelProvider {
  model_id: string
  name: string
  provider: string
  status: ProviderStatus
  status_message: string | null
}

export interface PipelineStatusEntry {
  component: PipelineComponent
  status: PipelineStatus
  last_run_at: string | null
  message: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  environment: string
  image_provider: {
    name: string
    model: string | null
    status: ProviderStatus
    status_message: string | null
  }
  vision_models: ModelProvider[]
  pipeline: PipelineStatusEntry[]
}
