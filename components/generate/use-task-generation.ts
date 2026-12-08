'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useSWRConfig } from 'swr'
import { api } from '@/lib/api/client'
import { useBackendHealth, type DataSource } from '@/lib/api/use-backend'
import { createDemoTask } from '@/lib/demo'
import { GENERATION_STAGES, type SceneConfig, type VisualTask } from '@/lib/types'

export type GenerationPhase = 'idle' | 'running' | 'completed' | 'failed'

export interface GenerationState {
  phase: GenerationPhase
  stageIndex: number
  task: VisualTask | null
  error: string | null
  source: DataSource | null
}

const IDLE_STATE: GenerationState = { phase: 'idle', stageIndex: 0, task: null, error: null, source: null }
const POLL_INTERVAL_MS = 2000
const DEMO_STAGE_INTERVAL_MS = 1100

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

function stageIndexOf(task: VisualTask): number {
  const index = task.generation_stage ? GENERATION_STAGES.indexOf(task.generation_stage) : 0
  return Math.max(index, 0)
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Unexpected error while generating the task.'
}

/**
 * Drives one generation request. Live mode polls the backend for real stage
 * progress; demo mode is used only when the backend is confirmed unreachable
 * and is labelled as simulated. A failed live request never falls back to demo data.
 */
export function useTaskGeneration() {
  const { state: backendState } = useBackendHealth()
  const { mutate } = useSWRConfig()
  const [generation, setGeneration] = useState<GenerationState>(IDLE_STATE)
  const runRef = useRef(0)

  useEffect(() => {
    return () => {
      runRef.current += 1
    }
  }, [])

  const refreshLibrary = useCallback(
    () =>
      mutate((key) => {
        if (!Array.isArray(key) || (key[0] !== 'live' && key[0] !== 'demo')) return false
        const resource = key[1]
        return (
          typeof resource === 'object' &&
          resource !== null &&
          'kind' in resource &&
          (resource.kind === 'tasks' || resource.kind === 'analytics')
        )
      }),
    [mutate],
  )

  const reset = useCallback(() => {
    runRef.current += 1
    setGeneration(IDLE_STATE)
  }, [])

  const submit = useCallback(
    async (config: SceneConfig) => {
      const runId = ++runRef.current
      const isCurrent = () => runId === runRef.current
      const useDemo = backendState === 'offline'

      setGeneration({ phase: 'running', stageIndex: 0, task: null, error: null, source: useDemo ? 'demo' : 'live' })

      if (useDemo) {
        for (let index = 1; index < GENERATION_STAGES.length; index++) {
          await sleep(DEMO_STAGE_INTERVAL_MS)
          if (!isCurrent()) return
          setGeneration((previous) => ({ ...previous, stageIndex: index }))
        }
        const task = createDemoTask(config)
        if (!isCurrent()) return
        setGeneration({
          phase: 'completed',
          stageIndex: GENERATION_STAGES.length - 1,
          task,
          error: null,
          source: 'demo',
        })
        void refreshLibrary()
        return
      }

      try {
        let task = await api.generateTask(config)
        while (isCurrent() && task.status !== 'completed' && task.status !== 'failed') {
          const stageIndex = stageIndexOf(task)
          setGeneration({ phase: 'running', stageIndex, task, error: null, source: 'live' })
          await sleep(POLL_INTERVAL_MS)
          task = await api.getTask(task.id)
        }
        if (!isCurrent()) return

        if (task.status === 'failed') {
          setGeneration({
            phase: 'failed',
            stageIndex: stageIndexOf(task),
            task,
            error: task.error ?? 'The backend reported a failed generation without details.',
            source: 'live',
          })
          return
        }

        setGeneration({
          phase: 'completed',
          stageIndex: GENERATION_STAGES.length - 1,
          task,
          error: null,
          source: 'live',
        })
        void refreshLibrary()
      } catch (error) {
        if (!isCurrent()) return
        setGeneration((previous) => ({
          ...previous,
          phase: 'failed',
          error: messageOf(error),
          source: 'live',
        }))
      }
    },
    [backendState, refreshLibrary],
  )

  return { generation, submit, reset }
}
