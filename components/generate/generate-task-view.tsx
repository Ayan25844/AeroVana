'use client'

import { DemoBanner, PageIntro } from '@/components/common/page-primitives'
import { WorkflowRail } from '@/components/common/workflow-rail'
import { GenerationStatusPanel } from '@/components/generate/generation-status-panel'
import { SceneConfigForm } from '@/components/generate/scene-config-form'
import { useTaskGeneration } from '@/components/generate/use-task-generation'
import { useBackendHealth } from '@/lib/api/use-backend'

export function GenerateTaskView() {
  const { source } = useBackendHealth()
  const { generation, submit, reset } = useTaskGeneration()
  const isRunning = generation.phase === 'running'

  return (
    <>
      <PageIntro
        source={source}
        description="Design one synthetic flood-rescue scene, then generate its ground truth, questions and reference answers in a single run."
      />
      <DemoBanner source={source} />
      <WorkflowRail activeIndex={0} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <SceneConfigForm disabled={isRunning} onSubmit={(config) => void submit(config)} />
        </div>
        <div className="xl:col-span-5">
          <GenerationStatusPanel generation={generation} onReset={reset} />
        </div>
      </div>
    </>
  )
}
