import type {
  AnswerType,
  CameraPerspective,
  Capability,
  Difficulty,
  Environment,
  EntityVisibility,
  ErrorCategory,
  FloodSeverity,
  GenerationStage,
  HumanReviewStatus,
  OcclusionLevel,
  PipelineComponent,
  PipelineStatus,
  ProviderStatus,
  RunStatus,
  ScoringMethod,
  TaskStatus,
  ValidationStatus,
  WeatherCondition,
} from '@/lib/types'
import {
  CAMERA_PERSPECTIVES,
  CAPABILITIES,
  DIFFICULTIES,
  ENVIRONMENTS,
  FLOOD_SEVERITIES,
  WEATHER_CONDITIONS,
} from '@/lib/types'

export const ENVIRONMENT_LABELS: Record<Environment, string> = {
  rural_village: 'Rural village',
  urban_settlement: 'Urban settlement',
  flooded_highway: 'Flooded highway',
  agricultural_region: 'Agricultural region',
}

export const FLOOD_SEVERITY_LABELS: Record<FloodSeverity, string> = {
  low: 'Low',
  moderate: 'Moderate',
  severe: 'Severe',
  extreme: 'Extreme',
}

export const WEATHER_LABELS: Record<WeatherCondition, string> = {
  clear: 'Clear',
  overcast: 'Overcast',
  heavy_rainfall: 'Heavy rainfall',
  fog: 'Foggy',
}

export const CAMERA_LABELS: Record<CameraPerspective, string> = {
  aerial_drone: 'Aerial drone',
  high_angle_drone: 'High-angle drone',
  oblique_aerial: 'Oblique aerial view',
}

export const CAPABILITY_LABELS: Record<Capability, string> = {
  object_counting: 'Object counting',
  spatial_reasoning: 'Spatial reasoning',
  occlusion_visibility: 'Occlusion and visibility',
  obstacle_identification: 'Obstacle identification',
  cross_object_reasoning: 'Cross-object reasoning',
  mixed: 'Mixed capabilities',
}

export const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  easy: 'Easy',
  medium: 'Medium',
  hard: 'Hard',
  expert: 'Expert',
}

export const VALIDATION_LABELS: Record<ValidationStatus, string> = {
  passed: 'Validated',
  warning: 'Needs review',
  failed: 'Failed',
  pending: 'Pending',
}

export const HUMAN_REVIEW_STATUS_LABELS: Record<HumanReviewStatus, string> = {
  unreviewed: 'Not reviewed',
  approved: 'Approved',
  flagged: 'Flagged',
}

export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
  queued: 'Queued',
  generating: 'Generating',
  completed: 'Completed',
  failed: 'Failed',
}

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  queued: 'Queued',
  running: 'Running',
  completed: 'Completed',
  partial: 'Partial',
  failed: 'Failed',
}

export const GENERATION_STAGE_LABELS: Record<GenerationStage, string> = {
  configuring_scene: 'Configuring scene',
  generating_image: 'Generating image',
  creating_ground_truth: 'Creating scene ground truth',
  generating_questions: 'Generating questions',
  establishing_reference_answers: 'Establishing reference answers',
  validating_evidence: 'Validating visual evidence',
}

export const VISIBILITY_LABELS: Record<EntityVisibility, string> = {
  visible: 'Visible',
  partially_visible: 'Partially visible',
  submerged: 'Submerged',
}

export const OCCLUSION_LABELS: Record<OcclusionLevel, string> = {
  none: 'None',
  partial: 'Partial',
  heavy: 'Heavy',
}

export const ANSWER_TYPE_LABELS: Record<AnswerType, string> = {
  count: 'Count',
  boolean: 'Yes / no',
  categorical: 'Categorical',
  spatial_relation: 'Spatial relation',
}

export const SCORING_LABELS: Record<ScoringMethod, string> = {
  exact_match: 'Exact match',
  numeric_tolerance: 'Numeric tolerance',
  set_match: 'Set match',
  normalized_text: 'Normalised text',
}

export const ERROR_CATEGORY_LABELS: Record<ErrorCategory, string> = {
  counting_error: 'Counting error',
  spatial_misjudgment: 'Spatial misjudgment',
  occlusion_missed: 'Occlusion missed',
  hallucinated_object: 'Hallucinated object',
  obstacle_misidentified: 'Obstacle misidentified',
  format_error: 'Format error',
  no_answer: 'No answer',
  provider_error: 'Provider error',
}

export const PROVIDER_STATUS_LABELS: Record<ProviderStatus, string> = {
  integration_implemented: 'Integration implemented',
  api_key_missing: 'API key missing',
  api_key_configured_unverified: 'API key configured, not verified',
  credentials_verified: 'Credentials verified',
  image_inference_verified: 'Image inference tested',
  temporarily_unavailable: 'Temporarily unavailable',
  unsupported_image_input: 'Unsupported image input',
  invalid_configuration: 'Invalid configuration',
  rate_limited: 'Rate limited',
  available: 'Available',
}

export const PIPELINE_STATUS_LABELS: Record<PipelineStatus, string> = {
  operational: 'Operational',
  degraded: 'Degraded',
  unavailable: 'Unavailable',
  not_configured: 'Not configured',
}

export const PIPELINE_COMPONENT_LABELS: Record<PipelineComponent, string> = {
  database: 'Database connectivity',
  scene_generation: 'Scene generation',
  ground_truth_generation: 'Ground-truth generation',
  question_generation: 'Question generation',
  reference_answer_validation: 'Reference-answer validation',
  model_evaluation: 'Model evaluation',
}

export interface Option<T extends string = string> {
  value: T
  label: string
}

export function toOptions<T extends string>(values: readonly T[], labels: Record<T, string>): Option<T>[] {
  return values.map((value) => ({ value, label: labels[value] }))
}

export const ENVIRONMENT_OPTIONS = toOptions(ENVIRONMENTS, ENVIRONMENT_LABELS)
export const FLOOD_SEVERITY_OPTIONS = toOptions(FLOOD_SEVERITIES, FLOOD_SEVERITY_LABELS)
export const WEATHER_OPTIONS = toOptions(WEATHER_CONDITIONS, WEATHER_LABELS)
export const CAMERA_OPTIONS = toOptions(CAMERA_PERSPECTIVES, CAMERA_LABELS)
export const CAPABILITY_OPTIONS = toOptions(CAPABILITIES, CAPABILITY_LABELS)
export const DIFFICULTY_OPTIONS = toOptions(DIFFICULTIES, DIFFICULTY_LABELS)

/** Mapping from a question's capability to the error category a wrong answer most likely reflects. */
export const CAPABILITY_ERROR_CATEGORY: Record<Capability, ErrorCategory> = {
  object_counting: 'counting_error',
  spatial_reasoning: 'spatial_misjudgment',
  occlusion_visibility: 'occlusion_missed',
  obstacle_identification: 'obstacle_misidentified',
  cross_object_reasoning: 'hallucinated_object',
  mixed: 'format_error',
}
