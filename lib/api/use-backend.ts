'use client'

import useSWR, { type SWRConfiguration } from 'swr'
import { api, ApiError } from '@/lib/api/client'
import type { Resource } from '@/lib/api/resource'
import { demoFetch, getDemoModelProviders } from '@/lib/demo'
import type {
  AnalyticsFilters,
  AnalyticsSummary,
  EvaluationResult,
  HealthResponse,
  ModelProvider,
  TaskSummary,
  VisualTask,
} from '@/lib/types'

/**
 * Where the data on screen comes from.
 * - live: the AeroVana backend answered its health check, every request goes to the real API.
 * - demo: the backend is unreachable, so every page renders clearly labelled DEMO data.
 * A failing request against a reachable backend is never silently replaced with demo data.
 */
export type DataSource = 'live' | 'demo'

export type BackendState = 'checking' | 'online' | 'offline'

export interface BackendHealth {
  state: BackendState
  source: DataSource
  health: HealthResponse | null
  error: ApiError | null
  refresh: () => void
}

const HEALTH_RESOURCE: Resource = { kind: 'health' }

function fetchLive(resource: Resource): Promise<unknown> {
  switch (resource.kind) {
    case 'health':
      return api.health()
    case 'tasks':
      return api.listTasks()
    case 'task':
      return api.getTask(resource.id)
    case 'task_evaluations':
      return api.listTaskEvaluations(resource.id)
    case 'evaluation':
      return api.getEvaluation(resource.id)
    case 'analytics':
      return api.analyticsSummary(resource.filters)
  }
}

export function useBackendHealth(): BackendHealth {
  const { data, error, mutate } = useSWR<HealthResponse, ApiError>(
    ['backend', HEALTH_RESOURCE],
    () => fetchLive(HEALTH_RESOURCE) as Promise<HealthResponse>,
    {
      refreshInterval: 15_000,
      shouldRetryOnError: false,
      revalidateOnFocus: false,
    },
  )

  const state: BackendState = error ? 'offline' : data ? 'online' : 'checking'

  return {
    state,
    source: state === 'offline' ? 'demo' : 'live',
    health: data ?? null,
    error: error ?? null,
    refresh: () => {
      void mutate()
    },
  }
}

export interface ResourceOptions<T> extends SWRConfiguration<T, ApiError> {
  /** Polling interval in milliseconds; return 0 to stop polling. */
  pollInterval?: (data: T | undefined) => number
}

export interface BackendResult<T> {
  data: T | undefined
  error: ApiError | undefined
  isLoading: boolean
  source: DataSource
  mutate: () => Promise<unknown>
}

function useResource<T>(resource: Resource | null, options: ResourceOptions<T> = {}): BackendResult<T> {
  const { state, source } = useBackendHealth()
  const { pollInterval, ...swrOptions } = options

  const ready = state !== 'checking' && resource !== null
  const key = ready ? [source, resource] : null

  const swr = useSWR<T, ApiError>(
    key,
    ([currentSource, currentResource]: [DataSource, Resource]) =>
      (currentSource === 'demo'
        ? demoFetch(currentResource)
        : fetchLive(currentResource)) as Promise<T>,
    {
      revalidateOnFocus: false,
      shouldRetryOnError: false,
      ...swrOptions,
      refreshInterval: pollInterval ? (latest) => pollInterval(latest as T | undefined) : swrOptions.refreshInterval,
    },
  )

  return {
    data: swr.data,
    error: swr.error,
    isLoading: state === 'checking' || (ready && swr.isLoading),
    source,
    mutate: () => swr.mutate(),
  }
}

export function useTaskSummaries(): BackendResult<TaskSummary[]> {
  return useResource<TaskSummary[]>({ kind: 'tasks' })
}

export function useVisualTask(
  id: string | null,
  options?: ResourceOptions<VisualTask>,
): BackendResult<VisualTask> {
  return useResource<VisualTask>(id ? { kind: 'task', id } : null, options)
}

export function useTaskEvaluations(
  taskId: string | null,
  options?: ResourceOptions<EvaluationResult[]>,
): BackendResult<EvaluationResult[]> {
  return useResource<EvaluationResult[]>(
    taskId ? { kind: 'task_evaluations', id: taskId } : null,
    options,
  )
}

export interface ModelProvidersResult {
  models: ModelProvider[]
  source: DataSource
  isLoading: boolean
}

/**
 * Models the backend has confirmed. In demo mode the catalogue is returned
 * with its own "not confirmed" status so the UI never implies availability.
 */
export function useModelProviders(): ModelProvidersResult {
  const { state, source, health } = useBackendHealth()
  if (state === 'checking') return { models: [], source, isLoading: true }
  if (source === 'demo') return { models: getDemoModelProviders(), source, isLoading: false }
  return { models: health?.vision_models ?? [], source, isLoading: false }
}

export function useEvaluationResult(
  id: string | null,
  options?: ResourceOptions<EvaluationResult>,
): BackendResult<EvaluationResult> {
  return useResource<EvaluationResult>(id ? { kind: 'evaluation', id } : null, options)
}

export function useAnalyticsSummary(filters: AnalyticsFilters): BackendResult<AnalyticsSummary> {
  return useResource<AnalyticsSummary>({ kind: 'analytics', filters })
}
