import { API_BASE_URL } from '@/lib/config'
import type {
  AnalyticsFilters,
  AnalyticsSummary,
  BackgroundCatalogItem,
  DivisionComparisonReport,
  EvaluationRequest,
  EvaluationResult,
  HealthResponse,
  HumanReviewRequest,
  ManualEvaluationRequest,
  NLPSceneSpecification,
  OpenRouterKeyDiagnostic,
  ProposeAnnotationsRequest,
  SaveDraftAnnotationsRequest,
  SceneConfig,
  TaskSummary,
  VerifyTaskAnnotationsRequest,
  VisualTask,
} from '@/lib/types'

export class ApiError extends Error {
  readonly status: number
  readonly code: string | null

  constructor(message: string, status: number, code: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }

  get isNetworkError(): boolean {
    return this.status === 0
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT'
  body?: unknown
  timeoutMs?: number
}

const DEFAULT_TIMEOUT_MS = 15_000
/** Generation and evaluation submissions can take minutes to acknowledge on a loaded backend. */
const SUBMISSION_TIMEOUT_MS = 120_000

async function readErrorMessage(response: Response): Promise<{ message: string; code: string | null }> {
  try {
    const payload = (await response.json()) as { detail?: unknown; message?: unknown; code?: unknown }
    const message =
      typeof payload.message === 'string'
        ? payload.message
        : typeof payload.detail === 'string'
          ? payload.detail
          : null
    return {
      message: message ?? `The backend returned HTTP ${response.status}.`,
      code: typeof payload.code === 'string' ? payload.code : null,
    }
  } catch {
    return { message: `The backend returned HTTP ${response.status}.`, code: null }
  }
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, timeoutMs = DEFAULT_TIMEOUT_MS } = options

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    if (error instanceof Error && error.name === 'TimeoutError') {
      throw new ApiError(
        `The AeroVana backend did not respond within ${Math.ceil(timeoutMs / 1000)} seconds. Try again or check the backend status.`,
        0,
        'timeout',
      )
    }
    throw new ApiError('Could not reach the AeroVana backend. Check the API base URL in Settings.', 0, 'network')
  }

  if (!response.ok) {
    const { message, code } = await readErrorMessage(response)
    throw new ApiError(message, response.status, code)
  }

  return (await response.json()) as T
}

function withQuery(path: string, params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `${path}?${query}` : path
}

export const api = {
  health: () => request<HealthResponse>('/health', { timeoutMs: 8_000 }),

  parseNlpScene: (description: string, division?: string | null) =>
    request<NLPSceneSpecification>('/tasks/parse-nlp', {
      method: 'POST',
      body: { description, division: division ?? null },
      timeoutMs: 30_000,
    }),

  proposeTaskAnnotations: (taskId: string, body: ProposeAnnotationsRequest = {}) =>
    request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}/annotations/propose`, {
      method: 'POST',
      body,
      timeoutMs: SUBMISSION_TIMEOUT_MS,
    }),

  saveDraftAnnotations: (taskId: string, body: SaveDraftAnnotationsRequest) =>
    request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}/annotations/draft`, {
      method: 'PUT',
      body,
      timeoutMs: SUBMISSION_TIMEOUT_MS,
    }),

  verifyTaskAnnotations: (taskId: string, body: VerifyTaskAnnotationsRequest) =>
    request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}/annotations`, {
      method: 'POST',
      body,
      timeoutMs: SUBMISSION_TIMEOUT_MS,
    }),

  generateTask: (config: SceneConfig) =>
    request<VisualTask>('/tasks/generate', { method: 'POST', body: config, timeoutMs: SUBMISSION_TIMEOUT_MS }),

  listTasks: () => request<TaskSummary[]>('/tasks'),

  getTask: (taskId: string) => request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}`),

  listTaskEvaluations: (taskId: string) =>
    request<EvaluationResult[]>(`/tasks/${encodeURIComponent(taskId)}/evaluations`),

  validateTask: (taskId: string) =>
    request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}/validate`, {
      method: 'POST',
      timeoutMs: SUBMISSION_TIMEOUT_MS,
    }),

  submitHumanReview: (taskId: string, body: HumanReviewRequest) =>
    request<VisualTask>(`/tasks/${encodeURIComponent(taskId)}/human-review`, {
      method: 'POST',
      body,
    }),

  runEvaluation: (body: EvaluationRequest) =>
    request<EvaluationResult>('/evaluations/run', { method: 'POST', body, timeoutMs: SUBMISSION_TIMEOUT_MS }),

  submitManualEvaluation: (body: ManualEvaluationRequest) =>
    request<EvaluationResult>('/evaluations/manual', { method: 'POST', body, timeoutMs: SUBMISSION_TIMEOUT_MS }),

  getEvaluation: (evaluationId: string) =>
    request<EvaluationResult>(`/evaluations/${encodeURIComponent(evaluationId)}`),

  diagnoseOpenRouterKey: () =>
    request<OpenRouterKeyDiagnostic>('/evaluations/diagnostics/openrouter-key'),

  listBackgrounds: () => request<BackgroundCatalogItem[]>('/backgrounds'),

  backgroundImageUrl: (backgroundId: string) =>
    `${API_BASE_URL}/backgrounds/${encodeURIComponent(backgroundId)}/image`,

  divisionComparison: () => request<DivisionComparisonReport>('/analytics/divisions'),

  divisionReportCsvUrl: () => `${API_BASE_URL}/analytics/report.csv`,

  divisionReportPdfUrl: () => `${API_BASE_URL}/analytics/report.pdf`,

  analyticsSummary: (filters: AnalyticsFilters) =>
    request<AnalyticsSummary>(
      withQuery('/analytics/summary', {
        from: filters.from,
        to: filters.to,
        model_id: filters.model_id,
      }),
    ),
}
