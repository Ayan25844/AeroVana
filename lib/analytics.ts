import { CAPABILITY_LABELS, DIFFICULTY_LABELS, ENVIRONMENT_LABELS } from '@/lib/labels'
import {
  CAPABILITIES,
  DIFFICULTIES,
  ENVIRONMENTS,
  type AccuracyBucket,
  type AnalyticsFilters,
  type AnalyticsSummary,
  type Capability,
  type CountBucket,
  type Difficulty,
  type Environment,
  type EvaluationResult,
  type EvaluationSummary,
  type ModelAccuracy,
  type TaskSummary,
  type ErrorCategoryCount,
  ERROR_CATEGORIES,
} from '@/lib/types'

interface Tally {
  correct: number
  total: number
}

const PERFORMANCE_RANGES = ['0–20%', '20–40%', '40–60%', '60–80%', '80–100%'] as const

function tally(map: Map<string, Tally>, key: string, isCorrect: boolean) {
  const current = map.get(key) ?? { correct: 0, total: 0 }
  map.set(key, { correct: current.correct + (isCorrect ? 1 : 0), total: current.total + 1 })
}

function toAccuracy(value: Tally | undefined): number | null {
  if (!value || value.total === 0) return null
  return value.correct / value.total
}

function bucketsFor<K extends string>(
  keys: readonly K[],
  labels: Record<K, string>,
  tallies: Map<string, Tally>,
): AccuracyBucket[] {
  return keys.map((key) => {
    const value = tallies.get(key)
    return { key, label: labels[key], accuracy: toAccuracy(value), sample_size: value?.total ?? 0 }
  })
}

function inDateRange(isoDate: string, filters: AnalyticsFilters): boolean {
  const day = isoDate.slice(0, 10)
  if (filters.from && day < filters.from) return false
  if (filters.to && day > filters.to) return false
  return true
}

/**
 * Computes the analytics summary from evaluation records. Used by the demo data
 * layer so demo analytics respond to the same date and model filters as the API.
 */
export function computeAnalytics(
  tasks: TaskSummary[],
  evaluations: EvaluationResult[],
  filters: AnalyticsFilters,
  generatedAt: string,
): AnalyticsSummary {
  const filteredTasks = tasks.filter((task) => inDateRange(task.created_at, filters))
  const filteredEvaluations = evaluations.filter((evaluation) => inDateRange(evaluation.created_at, filters))

  const byCapability = new Map<string, Tally>()
  const byDifficulty = new Map<string, Tally>()
  const byEnvironment = new Map<string, Tally>()
  const byModel = new Map<string, Tally>()
  const modelNames = new Map<string, string>()
  const runTallies = new Map<string, Tally>()
  const errorCounts = new Map<string, number>()
  let overall: Tally = { correct: 0, total: 0 }
  const evaluationSummaries: EvaluationSummary[] = []

  for (const evaluation of filteredEvaluations) {
    const questionCapability = new Map(evaluation.questions.map((item) => [item.id, item.capability]))
    for (const model of evaluation.models) modelNames.set(model.model_id, model.model_name)

    let evaluationCorrect = 0
    let evaluationTotal = 0

    for (const answer of evaluation.answers) {
      if (filters.model_id && answer.model_id !== filters.model_id) continue

      if (answer.error_category) {
        errorCounts.set(answer.error_category, (errorCounts.get(answer.error_category) ?? 0) + 1)
      }
      if (answer.is_correct === null) continue

      const capability = questionCapability.get(answer.question_id)
      if (capability) tally(byCapability, capability, answer.is_correct)
      tally(byDifficulty, evaluation.task.difficulty, answer.is_correct)
      tally(byEnvironment, evaluation.task.environment, answer.is_correct)
      tally(byModel, answer.model_id, answer.is_correct)
      tally(runTallies, `${evaluation.id}|${answer.model_id}`, answer.is_correct)

      overall = { correct: overall.correct + (answer.is_correct ? 1 : 0), total: overall.total + 1 }
      evaluationCorrect += answer.is_correct ? 1 : 0
      evaluationTotal += 1
    }

    evaluationSummaries.push({
      id: evaluation.id,
      task_id: evaluation.task.id,
      created_at: evaluation.created_at,
      status: evaluation.status,
      model_count: evaluation.models.length,
      accuracy: evaluationTotal === 0 ? null : evaluationCorrect / evaluationTotal,
    })
  }

  const modelComparison: ModelAccuracy[] = [...byModel.entries()]
    .map(([modelId, value]) => ({
      model_id: modelId,
      model_name: modelNames.get(modelId) ?? modelId,
      accuracy: toAccuracy(value),
      sample_size: value.total,
    }))
    .sort((a, b) => (b.accuracy ?? -1) - (a.accuracy ?? -1))

  const performanceBuckets = PERFORMANCE_RANGES.map((range) => ({ range, count: 0 }))
  for (const value of runTallies.values()) {
    const accuracy = toAccuracy(value)
    if (accuracy === null) continue
    const index = Math.min(Math.floor(accuracy * 5), 4)
    performanceBuckets[index].count += 1
  }

  const capabilityCounts = new Map<string, number>()
  for (const task of filteredTasks) {
    capabilityCounts.set(task.capability, (capabilityCounts.get(task.capability) ?? 0) + 1)
  }
  const capabilityDistribution: CountBucket[] = CAPABILITIES.map((capability: Capability) => ({
    key: capability,
    label: CAPABILITY_LABELS[capability],
    count: capabilityCounts.get(capability) ?? 0,
  }))

  const errorCategories: ErrorCategoryCount[] = ERROR_CATEGORIES.map((category) => ({
    category,
    count: errorCounts.get(category) ?? 0,
  }))
    .filter((item) => item.count > 0)
    .sort((a, b) => b.count - a.count)

  return {
    generated_at: generatedAt,
    totals: {
      tasks: filteredTasks.length,
      validated_tasks: filteredTasks.filter((task) => task.validation_status === 'passed').length,
      evaluation_runs: filteredEvaluations.length,
      overall_accuracy: toAccuracy(overall),
    },
    capability_distribution: capabilityDistribution,
    accuracy_by_capability: bucketsFor(CAPABILITIES, CAPABILITY_LABELS, byCapability),
    accuracy_by_difficulty: bucketsFor<Difficulty>(DIFFICULTIES, DIFFICULTY_LABELS, byDifficulty),
    accuracy_by_environment: bucketsFor<Environment>(ENVIRONMENTS, ENVIRONMENT_LABELS, byEnvironment),
    model_comparison: modelComparison,
    error_categories: errorCategories,
    performance_distribution: performanceBuckets,
    recent_tasks: [...filteredTasks]
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .slice(0, 6),
    recent_evaluations: evaluationSummaries
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .slice(0, 8),
  }
}
