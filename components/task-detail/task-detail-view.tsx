'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'
import { DemoBanner, EmptyState, ErrorState, LoadingPanel, PageIntro } from '@/components/common/page-primitives'
import { GroundTruthInspector } from '@/components/task-detail/ground-truth-inspector'
import { SceneInfoPanel } from '@/components/task-detail/scene-info-panel'
import { SceneViewer } from '@/components/task-detail/scene-viewer'
import { QuestionCard } from '@/components/task-detail/question-card'
import { ValidationReport } from '@/components/task-detail/validation-report'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ApiError } from '@/lib/api/client'
import { useBackendHealth, useVisualTask } from '@/lib/api/use-backend'
import type { VisualTask } from '@/lib/types'

interface TaskDetailViewProps {
  taskId: string
}

export function TaskDetailView({ taskId }: TaskDetailViewProps) {
  const { source } = useBackendHealth()
  const { data: task, error, isLoading, mutate } = useVisualTask(taskId)
  const [selectedEntityId, setSelectedEntityId] = useState<string | null>(null)

  if (isLoading) {
    return (
      <>
        <PageIntro source={source} description="Loading task…" />
        <LoadingPanel rows={8} />
      </>
    )
  }

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        title="Task not found"
        description={`No visual task with ID ${taskId} exists in the library.`}
        action={
          <Button variant="outline" size="sm" render={<Link href="/tasks" />}>Back to task library</Button>
        }
      />
    )
  }

  if (error) {
    return <ErrorState title="Task could not be loaded" message={error.message} onRetry={() => void mutate()} />
  }

  if (!task) {
    return <EmptyState title="Task unavailable" description="The task returned no data." />
  }

  return (
    <TaskDetailContent
      task={task}
      source={source}
      selectedEntityId={selectedEntityId}
      onSelectEntity={setSelectedEntityId}
      onRevalidated={() => void mutate()}
    />
  )
}

interface TaskDetailContentProps {
  task: VisualTask
  source: 'live' | 'demo'
  selectedEntityId: string | null
  onSelectEntity: (id: string | null) => void
  onRevalidated: () => void
}

function TaskDetailContent({ task, source, selectedEntityId, onSelectEntity, onRevalidated }: TaskDetailContentProps) {
  return (
    <>
      <PageIntro
        source={source}
        description={task.description}
        actions={
          <Button variant="outline" size="sm" render={<Link href="/tasks" />}>
              <ArrowLeft aria-hidden className="size-4" />
              All tasks
            </Button>
        }
      />
      <DemoBanner source={source} />

      <p className="mb-6 font-mono text-sm text-primary">{task.id}</p>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <div className="xl:col-span-3">
          <SceneViewer
            task={task}
            selectedEntityId={selectedEntityId}
            onSelectEntity={onSelectEntity}
          />
        </div>
        <div className="xl:col-span-2">
          <SceneInfoPanel config={task.config} description={task.description} createdAt={task.created_at} />
        </div>
      </div>

      <div className="mt-6 flex flex-col gap-6">
        <GroundTruthInspector
          entities={task.entities}
          selectedEntityId={selectedEntityId}
          onSelectEntity={onSelectEntity}
        />

        <section aria-labelledby="qa-heading" className="flex flex-col gap-4">
          <div>
            <h2 id="qa-heading" className="text-base font-semibold">
              Visual questions and reference answers
            </h2>
            <p className="text-sm text-muted-foreground">
              Reference answers are ground truth established by AeroVana. AI model responses are not shown here; they
              appear only in evaluation results.
            </p>
          </div>
          {task.questions.length === 0 ? (
            <EmptyState title="No questions" description="This task has no generated questions." />
          ) : (
            <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {task.questions.map((question, index) => (
                <li key={question.id}>
                  <QuestionCard question={question} index={index} onSelectEntity={onSelectEntity} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <ValidationReport task={task} onRevalidated={onRevalidated} />
      </div>

      {task.status === 'failed' && (
        <Card className="mt-6 border-destructive/40 bg-destructive/5">
          <CardHeader>
            <CardTitle className="text-base">Generation failed</CardTitle>
            <CardDescription>{task.error ?? 'No error detail was returned.'}</CardDescription>
          </CardHeader>
          <CardContent />
        </Card>
      )}
    </>
  )
}
