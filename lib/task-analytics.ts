import type {
  Capability,
  EvaluationResult,
  ModelAnswer,
  ModelRunResult,
  VisualQuestion,
} from '@/lib/types'

export interface BBoxCoords {
  x: number
  y: number
  width: number
  height: number
}

export type AnswerOutcomeKind =
  | 'correct'
  | 'incorrect'
  | 'format_error'
  | 'provider_error'
  | 'skipped'
  | 'manual_review'

export interface ComputedModelStats {
  model: ModelRunResult
  total: number
  scored: number
  correct: number
  incorrect: number
  formatErrors: number
  providerErrors: number
  skipped: number
  coveragePct: number
  accuracyPct: number | null
}

export function parseBBoxCoords(raw: string | null | undefined): BBoxCoords | null {
  if (!raw) return null
  const stripped = raw.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/i, '').trim()
  try {
    const obj = JSON.parse(stripped) as Record<string, unknown>
    if (
      obj &&
      typeof obj === 'object' &&
      typeof obj.x === 'number' &&
      typeof obj.y === 'number' &&
      typeof obj.width === 'number' &&
      typeof obj.height === 'number'
    ) {
      return { x: obj.x, y: obj.y, width: obj.width, height: obj.height }
    }
    if (obj && Array.isArray(obj.box_2d) && obj.box_2d.length === 4) {
      const [ymin, xmin, ymax, xmax] = obj.box_2d.map(Number)
      if ([ymin, xmin, ymax, xmax].every((n) => Number.isFinite(n))) {
        return {
          x: Number((xmin / 1000).toFixed(4)),
          y: Number((ymin / 1000).toFixed(4)),
          width: Number(((xmax - xmin) / 1000).toFixed(4)),
          height: Number(((ymax - ymin) / 1000).toFixed(4)),
        }
      }
    }
  } catch {
    return null
  }
  return null
}

export function computeIoU(a: BBoxCoords, b: BBoxCoords): number {
  if (a.width <= 0 || a.height <= 0 || b.width <= 0 || b.height <= 0) return 0
  const ix0 = Math.max(a.x, b.x)
  const iy0 = Math.max(a.y, b.y)
  const ix1 = Math.min(a.x + a.width, b.x + b.width)
  const iy1 = Math.min(a.y + a.height, b.y + b.height)
  const inter = Math.max(0, ix1 - ix0) * Math.max(0, iy1 - iy0)
  const union = a.width * a.height + b.width * b.height - inter
  return union > 0 ? Number((inter / union).toFixed(4)) : 0
}

export function classifyAnswerOutcome(answer: ModelAnswer | undefined): {
  kind: AnswerOutcomeKind
  label: string
  explanation: string
} {
  if (!answer) {
    return { kind: 'skipped', label: 'No record', explanation: 'No answer record stored for this question.' }
  }
  if (answer.evaluation_status === 'provider_unavailable' && answer.error?.toLowerCase().includes('skipped')) {
    return {
      kind: 'skipped',
      label: 'Skipped',
      explanation: answer.error,
    }
  }
  if (
    answer.evaluation_status === 'error' ||
    answer.evaluation_status === 'provider_unavailable' ||
    answer.error_category === 'provider_error'
  ) {
    return {
      kind: 'provider_error',
      label: 'Provider Error',
      explanation: answer.error ?? 'Upstream API or provider error prevented a response.',
    }
  }
  if (answer.error_category === 'format_error') {
    return {
      kind: 'format_error',
      label: 'Format Error',
      explanation: 'Model output could not be parsed into the expected answer type.',
    }
  }
  if (answer.evaluation_status === 'manual_review') {
    return {
      kind: 'manual_review',
      label: 'Unscored',
      explanation: 'Answer marked for manual review and excluded from automated accuracy.',
    }
  }
  if (answer.is_correct === true) {
    return {
      kind: 'correct',
      label: 'Correct',
      explanation: 'Prediction matched the verified reference answer.',
    }
  }
  return {
    kind: 'incorrect',
    label: 'Incorrect',
    explanation: 'Prediction did not match the verified reference answer.',
  }
}

export function buildDeterministicExplanation(
  question: VisualQuestion,
  answer: ModelAnswer | undefined,
): string {
  const base = classifyAnswerOutcome(answer)
  if (!answer || base.kind === 'provider_error' || base.kind === 'skipped' || base.kind === 'format_error') {
    return base.explanation
  }

  const ref = (answer.reference_answer ?? question.reference_answer).trim()
  const raw = (answer.response ?? '').trim()
  const effective = (answer.normalized_response ?? raw).trim()

  if (question.answer_type === 'count') {
    const refN = Number(ref)
    const predN = Number(effective.match(/-?\d+/)?.[0])
    if (Number.isFinite(refN) && Number.isFinite(predN)) {
      if (predN === refN) return `Exact count match (${predN} == ${refN}).`
      const diff = predN - refN
      return diff < 0
        ? `Model undercounted by ${Math.abs(diff)} (predicted ${predN}, reference ${refN}).`
        : `Model overcounted by ${diff} (predicted ${predN}, reference ${refN}).`
    }
  }

  if (question.answer_type === 'spatial_relation') {
    const refBox = parseBBoxCoords(ref)
    const predBox = parseBBoxCoords(effective)
    if (refBox && predBox) {
      const iou = computeIoU(refBox, predBox)
      return iou >= 0.5
        ? `Bounding box IoU ${iou.toFixed(2)} ≥ 0.50 threshold.`
        : `Bounding box IoU ${iou.toFixed(2)} < 0.50 threshold.`
    }
  }

  if (question.answer_type === 'categorical') {
    if (base.kind === 'correct') return `Category matched ('${ref}').`
    return `Selected '${effective || raw}' instead of reference category '${ref}'.`
  }

  if (question.answer_type === 'boolean') {
    if (base.kind === 'correct') return `Boolean matched ('${ref}').`
    return `Answered '${effective || raw}' instead of reference '${ref}'.`
  }

  return base.explanation
}

export function computeModelStats(
  model: ModelRunResult,
  questions: VisualQuestion[],
  answers: ModelAnswer[],
): ComputedModelStats {
  const modelAns = answers.filter((a) => a.model_id === model.model_id)
  const hasRecorded = (model.total_questions ?? 0) > 0
  const total = hasRecorded ? (model.total_questions ?? 0) : questions.length
  const scored = hasRecorded
    ? (model.scored_questions ?? 0)
    : modelAns.filter((a) => a.score !== null && a.score !== undefined).length
  const correct = hasRecorded
    ? (model.correct_count ?? 0)
    : modelAns.filter((a) => a.is_correct === true).length
  const incorrect = hasRecorded
    ? (model.incorrect_count ?? 0)
    : modelAns.filter((a) => a.is_correct === false && a.error_category !== 'provider_error').length
  const formatErrors = hasRecorded
    ? (model.format_error_count ?? 0)
    : modelAns.filter((a) => a.error_category === 'format_error').length
  const skipped = modelAns.filter(
    (a) => a.evaluation_status === 'provider_unavailable' && a.error?.toLowerCase().includes('skipped'),
  ).length
  const providerErrors = hasRecorded
    ? (model.provider_error_count ?? 0)
    : modelAns.filter((a) => a.evaluation_status === 'error' || a.evaluation_status === 'provider_unavailable').length

  const coveragePct = total > 0 ? Math.round((scored / total) * 100) : 0
  const accuracyPct =
    model.accuracy !== null && model.accuracy !== undefined
      ? Math.round(model.accuracy * 100)
      : scored > 0
        ? Math.round((correct / scored) * 100)
        : null

  return {
    model,
    total,
    scored,
    correct,
    incorrect,
    formatErrors,
    providerErrors,
    skipped,
    coveragePct,
    accuracyPct,
  }
}

export function computeCategoryBreakdown(
  result: EvaluationResult,
): { capability: Capability; total: number; byModel: Record<string, { scored: number; correct: number; accuracyPct: number | null }> }[] {
  const caps = Array.from(new Set(result.questions.map((q) => q.capability)))
  return caps.map((cap) => {
    const capQs = result.questions.filter((q) => q.capability === cap)
    const capQIds = new Set(capQs.map((q) => q.id))
    const byModel: Record<string, { scored: number; correct: number; accuracyPct: number | null }> = {}

    for (const model of result.models) {
      const ans = result.answers.filter(
        (a) => a.model_id === model.model_id && capQIds.has(a.question_id) && a.score !== null && a.score !== undefined,
      )
      const scored = ans.length
      const correct = ans.filter((a) => a.is_correct === true).length
      byModel[model.model_id] = {
        scored,
        correct,
        accuracyPct: scored > 0 ? Math.round((correct / scored) * 100) : null,
      }
    }

    return { capability: cap, total: capQs.length, byModel }
  })
}
