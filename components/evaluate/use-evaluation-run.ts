'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useSWRConfig } from 'swr'
import { api } from '@/lib/api/client'
import { useBackendHealth, type DataSource } from '@/lib/api/use-backend'
import { runDemoEvaluation } from '@/lib/demo'
import type { EvaluationRequest, EvaluationResult } from '@/lib/types'

export type EvaluationPhase = 'idle' | 'running' | 'completed' | 'failed'

export interface EvaluationRunState {
  phase: EvaluationPhase
  /** Model IDs requested for this run, so statuses can be shown before the backend reports them. */
  requestedModelIds: string[]
  result: EvaluationResult | null
  error: string | null
  source: DataSource | null
}

const IDLE_STATE: EvaluationRunState = {
  phase: 'idle',
  requestedModelIds: [],
  result: null,
  error: null,
  source: null,
}

const POLL_INTERVAL_MS = 2000
const DEMO_MODEL_DELAY_MS = 650

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Unexpected error while running the evaluation.'
}

/**
 * Runs one evaluation. Live requests are polled until the backend reports completion.
 * Demo runs are only used when the backend is confirmed unreachable and are labelled as such.
 */
export function useEvaluationRun() {
  const { state: backendState } = useBackendHealth()
  const { mutate } = useSWRConfig()
  const [run, setRun] = useState<EvaluationRunState>(IDLE_STATE)
  const runRef = useRef(0)

  useEffect(() => {
    return () => {
      runRef.current += 1
    }
  }, [])

  const reset = useCallback(() => {
    runRef.current += 1
    setRun(IDLE_STATE)
  }, [])

  const start = useCallback(
    async (request: EvaluationRequest) => {
      const runId = ++runRef.current
      const isCurrent = () => runId === runRef.current
      const useDemo = backendState === 'offline'

      setRun({
        phase: 'running',
        requestedModelIds: request.model_ids,
        result: null,
        error: null,
        source: useDemo ? 'demo' : 'live',
      })

      if (useDemo) {
        for (const modelId of request.model_ids) {
          await sleep(DEMO_MODEL_DELAY_MS)
          if (!isCurrent()) return
          setRun((previous) => ({ ...previous, requestedModelIds: previous.requestedModelIds.filter((id) => id !== modelId) }))
        }
        const result = runDemoEvaluation(request)
        if (!isCurrent()) return
        setRun({ phase: 'completed', requestedModelIds: [], result, error: null, source: 'demo' })
        void mutate((key) => Array.isArray(key) && (key[0] === 'live' || key[0] === 'demo'))
        return
      }

      try {
        let result = await api.runEvaluation(request)
        while (isCurrent() && result.status !== 'completed' && result.status !== 'failed') {
          setRun({ phase: 'running', requestedModelIds: request.model_ids, result, error: null, source: 'live' })
          await sleep(POLL_INTERVAL_MS)
          result = await api.getEvaluation(result.id)
        }
        if (!isCurrent()) return

        if (result.status === 'failed') {
          const modelErrors = result.models.map((model) => model.error).filter(Boolean).join('; ')
          setRun({
            phase: 'failed',
            requestedModelIds: [],
            result,
            error: modelErrors || 'The evaluation failed without details.',
            source: 'live',
          })
          return
        }

        setRun({ phase: 'completed', requestedModelIds: [], result, error: null, source: 'live' })
        void mutate((key) => Array.isArray(key) && (key[0] === 'live' || key[0] === 'demo'))
      } catch (error) {
        if (!isCurrent()) return
        setRun((previous) => ({ ...previous, phase: 'failed', error: messageOf(error), source: 'live' }))
      }
    },
    [backendState, mutate],
  )

  return { run, start, reset }
}
