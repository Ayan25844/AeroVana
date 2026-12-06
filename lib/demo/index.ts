import { ApiError } from '@/lib/api/client'
import type { Resource } from '@/lib/api/resource'
import { CAPABILITY_ERROR_CATEGORY } from '@/lib/labels'
import { computeAnalytics } from '@/lib/analytics'
import {
  buildDemoTask,
  SCENE_FIXTURES,
  SEED_BLUEPRINTS,
  type TaskBlueprint,
  type ValidationProfile,
} from '@/lib/demo/fixtures'
import type {
  EvaluationRequest,
  EvaluationResult,
  ModelAnswer,
  ModelProvider,
  ModelRunResult,
  SceneConfig,
  TaskSummary,
  VisualQuestion,
  VisualTask,
} from '@/lib/types'

/*
 * DEMO DATA ONLY. Used when the AeroVana backend is unreachable.
 * Every surface that renders these values is labelled DEMO by its page.
 * Nothing here is a benchmark result.
 */

export const DEMO_CACHE_PREFIX = 'demo'

interface DemoModel extends ModelProvider {
  /** Internal simulation parameter. Never shown in the UI. */
  simulatedAccuracy: number
}

export const DEMO_MODELS: DemoModel[] = [
  {
    model_id: 'google/gemini-2.5-pro',
    name: 'Gemini 2.5 Pro',
    provider: 'Google',
    status: 'available',
    status_message: 'Demo catalogue entry. Not confirmed by the backend.',
    simulatedAccuracy: 0.82,
  },
  {
    model_id: 'openai/gpt-4.1',
    name: 'GPT-4.1',
    provider: 'OpenAI',
    status: 'available',
    status_message: 'Demo catalogue entry. Not confirmed by the backend.',
    simulatedAccuracy: 0.76,
  },
  {
    model_id: 'anthropic/claude-sonnet-4',
    name: 'Claude Sonnet 4',
    provider: 'Anthropic',
    status: 'available',
    status_message: 'Demo catalogue entry. Not confirmed by the backend.',
    simulatedAccuracy: 0.71,
  },
  {
    model_id: 'qwen/qwen2.5-vl-72b-instruct',
    name: 'Qwen2.5-VL 72B',
    provider: 'Alibaba',
    status: 'api_key_missing',
    status_message: 'Demo catalogue entry. Provider credentials are not confirmed.',
    simulatedAccuracy: 0.63,
  },
]

export function getDemoModelProviders(): ModelProvider[] {
  return DEMO_MODELS.map(({ simulatedAccuracy: _ignored, ...provider }) => provider)
}

/** Deterministic pseudo-random value in [0, 1) so demo results are stable across reloads. */
function unitHash(input: string): number {
  let hash = 2166136261
  for (let index = 0; index < input.length; index += 1) {
    hash ^= input.charCodeAt(index)
    hash = Math.imul(hash, 16777619)
  }
  return (hash >>> 0) / 4294967296
}

function wrongAnswer(reference: string, seed: number): string {
  if (/^\d+$/.test(reference)) {
    const value = Number(reference)
    return String(seed > 0.5 ? value + 2 : Math.max(0, value - 1))
  }
  if (reference.startsWith('Yes')) return 'No'
  if (reference.startsWith('No')) return 'Yes'
  return 'Unable to determine the answer from the visible evidence.'
}

function buildAnswer(task: VisualTask, model: DemoModel, question: VisualQuestion): ModelAnswer {
  const key = `${task.id}|${model.model_id}|${question.id}`
  const correctnessRoll = unitHash(key)
  const failureRoll = unitHash(`${key}|failure`)
  const executionMs = Math.round(800 + unitHash(`${key}|time`) * 2400)

  if (failureRoll < 0.03) {
    return {
      question_id: question.id,
      model_id: model.model_id,
      response: null,
      is_correct: null,
      scoring_method: question.scoring_method,
      execution_ms: executionMs,
      error: 'Provider returned HTTP 504 after 60 seconds.',
      error_category: 'provider_error',
    }
  }

  const isCorrect = correctnessRoll < model.simulatedAccuracy
  return {
    question_id: question.id,
    model_id: model.model_id,
    response: isCorrect ? question.reference_answer : wrongAnswer(question.reference_answer, correctnessRoll),
    is_correct: isCorrect,
    scoring_method: question.scoring_method,
    execution_ms: executionMs,
    error: null,
    error_category: isCorrect ? null : CAPABILITY_ERROR_CATEGORY[question.capability],
  }
}

function summarise(task: VisualTask): TaskSummary {
  return {
    id: task.id,
    status: task.status,
    created_at: task.created_at,
    environment: task.config.environment,
    flood_severity: task.config.flood_severity,
    capability: task.config.capability,
    difficulty: task.config.difficulty,
    validation_status: task.validation?.status ?? (task.status === 'failed' ? 'failed' : 'pending'),
    question_count: task.questions.length,
    thumbnail_url: task.image?.url ?? null,
  }
}

function buildEvaluation(
  task: VisualTask,
  modelIds: string[],
  questionIds: string[] | null,
  id: string,
  createdAt: string,
): EvaluationResult {
  const questions = questionIds
    ? task.questions.filter((item) => questionIds.includes(item.id))
    : task.questions
  const models = DEMO_MODELS.filter((model) => modelIds.includes(model.model_id))

  const answers = models.flatMap((model) => questions.map((question) => buildAnswer(task, model, question)))

  const modelResults: ModelRunResult[] = models.map((model) => {
    const modelAnswers = answers.filter((answer) => answer.model_id === model.model_id)
    const scored = modelAnswers.filter((answer) => answer.is_correct !== null)
    const accuracyByCapability: ModelRunResult['accuracy_by_capability'] = {}
    for (const capability of new Set(questions.map((item) => item.capability))) {
      const capabilityQuestionIds = questions.filter((item) => item.capability === capability).map((item) => item.id)
      const capabilityScored = scored.filter((answer) => capabilityQuestionIds.includes(answer.question_id))
      if (capabilityScored.length === 0) continue
      accuracyByCapability[capability] =
        capabilityScored.filter((answer) => answer.is_correct).length / capabilityScored.length
    }
    return {
      model_id: model.model_id,
      model_name: model.name,
      status: 'completed',
      accuracy: scored.length === 0 ? null : scored.filter((answer) => answer.is_correct).length / scored.length,
      execution_ms: modelAnswers.reduce((total, answer) => total + (answer.execution_ms ?? 0), 0),
      error: null,
      accuracy_by_capability: accuracyByCapability,
    }
  })

  return {
    id,
    status: 'completed',
    created_at: createdAt,
    task: summarise(task),
    questions,
    models: modelResults,
    answers,
  }
}

function pad(value: number): string {
  return String(value).padStart(4, '0')
}

function addMinutes(iso: string, minutes: number): string {
  return new Date(new Date(iso).getTime() + minutes * 60_000).toISOString()
}

interface DemoStore {
  tasks: Map<string, VisualTask>
  evaluations: Map<string, EvaluationResult>
  nextTaskNumber: number
  nextEvaluationNumber: number
}

function seedStore(): DemoStore {
  const tasks = new Map<string, VisualTask>()
  const evaluations = new Map<string, EvaluationResult>()

  SEED_BLUEPRINTS.forEach((blueprint, index) => {
    const task = buildDemoTask(blueprint)
    tasks.set(task.id, task)
    const evaluable = task.status === 'completed' && blueprint.profile !== 'pending'
    if (evaluable && index < 9) {
      const evaluationId = `EV-2026-${pad(100 + index)}`
      evaluations.set(
        evaluationId,
        buildEvaluation(
          task,
          DEMO_MODELS.map((model) => model.model_id),
          null,
          evaluationId,
          addMinutes(task.created_at, 180),
        ),
      )
    }
  })

  return { tasks, evaluations, nextTaskNumber: 143, nextEvaluationNumber: 201 }
}

/** Module-level store: demo history survives navigation within a browser session. */
const store: DemoStore = seedStore()

function sortedTasks(): VisualTask[] {
  return [...store.tasks.values()].sort((a, b) => b.created_at.localeCompare(a.created_at))
}

export function getDemoModelsForRun(): ModelProvider[] {
  return getDemoModelProviders()
}

export function createDemoTask(config: SceneConfig): VisualTask {
  const profile: ValidationProfile = config.difficulty === 'expert' ? 'warning' : 'passed'
  const blueprint: TaskBlueprint = {
    id: `AV-2026-${pad(store.nextTaskNumber)}`,
    created_at: new Date().toISOString(),
    config,
    profile,
  }
  store.nextTaskNumber += 1
  const task = buildDemoTask(blueprint)
  store.tasks.set(task.id, task)
  return task
}

export function revalidateDemoTask(taskId: string): VisualTask {
  const task = requireTask(taskId)
  if (!task.validation) {
    throw new ApiError('This task has no generated scene to validate.', 409, 'task_not_validatable')
  }
  const updated: VisualTask = {
    ...task,
    validation: { ...task.validation, validated_at: new Date().toISOString() },
  }
  store.tasks.set(taskId, updated)
  return updated
}

export function runDemoEvaluation(request: EvaluationRequest): EvaluationResult {
  const task = requireTask(request.task_id)
  if (task.status !== 'completed' || task.questions.length === 0) {
    throw new ApiError('Only completed tasks with questions can be evaluated.', 409, 'task_not_evaluable')
  }
  const knownModelIds = DEMO_MODELS.map((model) => model.model_id)
  const invalidModel = request.model_ids.find((id) => !knownModelIds.includes(id))
  if (invalidModel) {
    throw new ApiError(`Model ${invalidModel} is not configured on the backend.`, 422, 'unknown_model')
  }
  if (request.model_ids.length === 0) {
    throw new ApiError('Select at least one model.', 422, 'no_models')
  }
  if (request.question_ids && request.question_ids.length === 0) {
    throw new ApiError('Select at least one question.', 422, 'no_questions')
  }

  const id = `EV-2026-${pad(store.nextEvaluationNumber)}`
  store.nextEvaluationNumber += 1
  const evaluation = buildEvaluation(task, request.model_ids, request.question_ids, id, new Date().toISOString())
  store.evaluations.set(id, evaluation)
  return evaluation
}

function requireTask(taskId: string): VisualTask {
  const task = store.tasks.get(taskId)
  if (!task) throw new ApiError(`Task ${taskId} was not found in the demo data.`, 404, 'not_found')
  return task
}

function requireEvaluation(evaluationId: string): EvaluationResult {
  const evaluation = store.evaluations.get(evaluationId)
  if (!evaluation) throw new ApiError(`Evaluation ${evaluationId} was not found in the demo data.`, 404, 'not_found')
  return evaluation
}

/** Resolves a read against the demo store. Mirrors the live API shapes exactly. */
export async function demoFetch(resource: Resource): Promise<unknown> {
  switch (resource.kind) {
    case 'health':
      throw new ApiError('Health is never served from demo data.', 0, 'demo_unsupported')
    case 'tasks':
      return sortedTasks().map(summarise)
    case 'task':
      return requireTask(resource.id)
    case 'task_evaluations':
      return [...store.evaluations.values()].filter((ev) => ev.task.id === resource.id)
    case 'evaluation':
      return requireEvaluation(resource.id)
    case 'analytics':
      return computeAnalytics(
        sortedTasks().map(summarise),
        [...store.evaluations.values()],
        resource.filters,
        new Date().toISOString(),
      )
  }
}

export { SCENE_FIXTURES }
