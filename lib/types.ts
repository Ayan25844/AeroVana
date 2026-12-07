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
export const BENCHMARK_DIVISIONS = ['normal', 'moderate', 'difficult'] as const
export type BenchmarkDivision = (typeof BENCHMARK_DIVISIONS)[number]
export const VALIDATION_STATUSES = ['passed', 'warning', 'failed', 'pending'] as const
export const HUMAN_REVIEW_STATUSES = ['unreviewed', 'approved', 'flagged'] as const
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
export const RUN_STATUSES = ['queued', 'running', 'completed', 'partial', 'failed'] as const
export const PROVIDER_STATUSES = [
  'integration_implemented',
  'api_key_missing',
  'api_key_configured_unverified',
  'credentials_verified',
  'image_inference_verified',
  'temporarily_unavailable',
  'unsupported_image_input',
  'invalid_configuration',
  'rate_limited',
  'available',
] as const
export type ModelTier = 'frontier' | 'mid_tier' | 'lightweight'
export type FreeTierStatus =
  | 'zero_cost_model'
  | 'free_tier_account_access'
  | 'trial_credits'
  | 'paid_token_pricing'
  | 'unknown_pricing'
export const PIPELINE_STATUSES = ['operational', 'degraded', 'unavailable', 'not_configured'] as const
export const PIPELINE_COMPONENTS = [
  'database',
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
export type HumanReviewStatus = (typeof HUMAN_REVIEW_STATUSES)[number]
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

export interface NLPSceneEntity {
  instance_id: string
  entity_class: 'human' | 'animal' | 'rescue_vessel' | 'rescue_vehicle'
  subtype: string | null
  quantity: number
  situation: string
  location_in_scene: string
  visibility: 'visible' | 'partially_visible' | 'submerged' | 'uncertain'
  occlusion: 'none' | 'partial' | 'heavy' | 'uncertain'
  occluded_by: string | null
  submersion: 'none' | 'partial' | 'full' | 'uncertain'
}

export interface NLPSpatialRelationship {
  source_id: string
  relation: 'beside' | 'near' | 'behind' | 'on_top_of' | 'inside' | 'partially_hidden_by' | 'approaching' | 'moving_away_from'
  target: string
}

export interface NLPEnvironmentSpec {
  setting: 'rural' | 'urban' | 'mixed' | 'unknown'
  landscape_features: string[]
  floodwater_appearance: string
  weather: 'clear' | 'overcast' | 'heavy_rainfall' | 'fog' | 'unknown'
  vegetation_present: boolean | null
  debris_present: boolean | null
  camera_perspective: 'aerial_drone' | 'high_angle_drone' | 'oblique_aerial' | 'unknown'
}

export interface NLPSceneSpecification {
  raw_description: string
  entities: NLPSceneEntity[]
  spatial_relationships: NLPSpatialRelationship[]
  environment: NLPEnvironmentSpec
  division: BenchmarkDivision
  conflicts: string[]
  ambiguities: string[]
  parser_provider: string
  parser_model: string
}

export interface ProposedDetection {
  object_id: string
  object_class: 'human' | 'animal' | 'rescue_vessel' | 'rescue_vehicle'
  bounding_box: [number, number, number, number]
  visibility: 'full' | 'partial' | 'heavily_occluded'
  confidence: number
  notes?: string | null
}

export interface UncertainOrFlaggedDetection {
  label: string
  reason: string
  raw_entry?: Record<string, unknown> | null
}

export interface AnnotationProposalResult {
  image_path: string
  image_width: number
  image_height: number
  model_id: string
  provider: string
  ground_truth_verified: false
  proposal_status: 'unverified_ai_proposal'
  detections: ProposedDetection[]
  uncertain_detections: UncertainOrFlaggedDetection[]
  missing_detections_note?: string | null
  potential_hallucinations: string[]
  validation_warnings: string[]
  generated_at: string
}

export interface VerifiedObjectInput {
  id?: string | null
  object_class: string
  bounding_box: BoundingBox
  visibility: EntityVisibility
  occlusion: OcclusionLevel
  visibility_ratio?: number | null
  situation?: string | null
}

export interface ProposeAnnotationsRequest {
  model_id?: string | null
  context?: string | null
}

export interface SaveDraftAnnotationsRequest {
  entities: VerifiedObjectInput[]
  notes?: string | null
}

export interface VerifyTaskAnnotationsRequest {
  status: 'verified' | 'no_target_visible'
  entities: VerifiedObjectInput[]
  notes?: string | null
}

export interface SceneConfig {
  environment: Environment
  flood_severity: FloodSeverity
  weather: WeatherCondition
  camera_perspective: CameraPerspective
  capability: Capability
  difficulty: Difficulty
  additional_instructions: string | null
  seed: number | null
  use_real_background?: boolean
  background_id?: string | null
  division?: BenchmarkDivision | null
  nlp_spec?: NLPSceneSpecification | null
}

export interface HumanReviewRequest {
  status: HumanReviewStatus
  notes?: string | null
}

export interface OpenRouterKeyDiagnostic {
  status: 'api_key_missing' | 'credentials_verified' | 'auth_error' | 'temporarily_unavailable'
  http_status: number | null
  authenticated: boolean
  detail: string
  key_label?: string | null
  is_free_tier?: boolean | null
}

export interface BackgroundCatalogItem {
  background_id: string
  source_dataset: string
  original_filename: string
  width: number
  height: number
  flood_pixel_ratio: number | null
  environment_type: string
  environment_suggestion: string | null
  camera_view: string
  camera_view_suggestion: string | null
  human_review_status: string
  compositing_approved: boolean
  review_notes: string | null
}

export interface ManualEvaluationRequest {
  task_id: string
  model_id: string
  model_name: string
  provider_label?: string
  responses: Record<string, string>
}

export interface DivisionComparisonRow {
  model_id: string
  model_name: string
  normal_accuracy: number | null
  moderate_accuracy: number | null
  difficult_accuracy: number | null
  overall_accuracy: number | null
  detection_accuracy: number | null
  counting_accuracy: number | null
  localization_accuracy: number | null
  occlusion_accuracy: number | null
  performance_degradation: number | null
  sample_count: number
  rank: number | null
}

export interface DivisionComparisonReport {
  generated_at: string
  strongest_difficult_model_id: string | null
  strongest_difficult_model_name: string | null
  is_demo_data: boolean
  rows: DivisionComparisonRow[]
  error_breakdown: { category: ErrorCategory; count: number }[]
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
  normalized_bounding_box?: BoundingBox
  center?: { x: number; y: number }
  visibility: EntityVisibility
  occlusion: OcclusionLevel
  visibility_ratio?: number | null
  ground_truth_verified?: boolean
  relationships: EntityRelationship[]
  attributes?: Record<string, unknown>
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
  human_review_status?: HumanReviewStatus
  human_review_notes?: string | null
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
  division?: BenchmarkDivision | null
  source_background_id?: string | null
  source_background_metadata?: Record<string, unknown> | null
  image_generation_provider?: string | null
  image_generation_status?: string | null
  annotation_verification_status?: 'pending_verification' | 'draft' | 'verified' | 'no_target_visible'
  lifecycle_stage?: string | null
  nlp_spec?: NLPSceneSpecification | null
  ground_truth_verified?: boolean
  ai_proposals?: AnnotationProposalResult | null
  draft_annotations?: SceneEntity[]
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
  reference_answer?: string | null
  normalized_response?: string | null
  conversion_metadata?: Record<string, unknown> | null
  actual_model_id?: string | null
  finish_reason?: string | null
  reasoning_config?: Record<string, unknown> | null
  token_usage?: Record<string, number> | null
  score?: number | null
  is_correct: boolean | null
  scoring_method: ScoringMethod
  evaluation_status?: 'scored' | 'manual_review' | 'provider_unavailable' | 'error'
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
  provider?: string | null
  actual_model_id?: string | null
  is_mock?: boolean
  is_exploratory_router?: boolean
  rate_limited?: boolean
  reasoning_config?: Record<string, unknown> | null
  total_tokens?: number | null
  total_questions?: number
  scored_questions?: number
  correct_count?: number
  incorrect_count?: number
  format_error_count?: number
  provider_error_count?: number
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
  model_family?: string
  model_size?: string | null
  tier?: ModelTier
  supports_image_input?: boolean
  free_tier_status?: FreeTierStatus
  pricing_summary?: string | null
  rate_limit_summary?: string | null
  data_use_disclosure?: string | null
  required_env_var?: string | null
  docs_url?: string | null
  is_mock?: boolean
  is_exploratory_router?: boolean
  is_restricted_legacy?: boolean
  underlying_model?: string | null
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
