import { z } from 'zod'
import {
  BENCHMARK_DIVISIONS,
  CAMERA_PERSPECTIVES,
  CAPABILITIES,
  DIFFICULTIES,
  ENVIRONMENTS,
  FLOOD_SEVERITIES,
  WEATHER_CONDITIONS,
  type SceneConfig,
} from '@/lib/types'

const MAX_SEED = 2_147_483_647

export const sceneFormSchema = z.object({
  environment: z.enum(ENVIRONMENTS),
  flood_severity: z.enum(FLOOD_SEVERITIES),
  weather: z.enum(WEATHER_CONDITIONS),
  camera_perspective: z.enum(CAMERA_PERSPECTIVES),
  capability: z.enum(CAPABILITIES),
  difficulty: z.enum(DIFFICULTIES),
  division: z.enum(BENCHMARK_DIVISIONS),
  background_id: z.string(),
  additional_instructions: z
    .string()
    .trim()
    .max(500, 'Keep additional instructions under 500 characters.'),
  seed: z
    .string()
    .trim()
    .refine(
      (value) => value === '' || (/^\d+$/.test(value) && Number(value) <= MAX_SEED),
      `Seed must be a whole number from 0 to ${MAX_SEED.toLocaleString('en-GB')}.`,
    ),
})

export type SceneFormValues = z.infer<typeof sceneFormSchema>

export const SCENE_FORM_DEFAULTS: SceneFormValues = {
  environment: 'rural_village',
  flood_severity: 'severe',
  weather: 'heavy_rainfall',
  camera_perspective: 'aerial_drone',
  capability: 'object_counting',
  difficulty: 'easy',
  division: 'normal',
  background_id: 'auto',
  additional_instructions: '',
  seed: '',
}

export function toSceneConfig(values: SceneFormValues, useRealBackground = true): SceneConfig {
  const syncedDifficulty =
    values.division === 'normal'
      ? 'easy'
      : values.division === 'moderate'
        ? 'medium'
        : 'hard'
  return {
    environment: values.environment,
    flood_severity: values.flood_severity,
    weather: values.weather,
    camera_perspective: values.camera_perspective,
    capability: values.capability,
    difficulty: syncedDifficulty,
    division: values.division,
    use_real_background: useRealBackground,
    background_id: values.background_id === 'auto' ? null : values.background_id,
    additional_instructions: values.additional_instructions === '' ? null : values.additional_instructions,
    seed: values.seed === '' ? null : Number(values.seed),
  }
}

export const evaluationFormSchema = z
  .object({
    task_id: z.string().min(1, 'Choose a task to evaluate.'),
    model_ids: z.array(z.string()).min(1, 'Select at least one model.'),
    question_scope: z.enum(['all', 'selected']),
    question_ids: z.array(z.string()),
  })
  .refine((values) => values.question_scope === 'all' || values.question_ids.length > 0, {
    message: 'Select at least one question.',
    path: ['question_ids'],
  })

export type EvaluationFormValues = z.infer<typeof evaluationFormSchema>
