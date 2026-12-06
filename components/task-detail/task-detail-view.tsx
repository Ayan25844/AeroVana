'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, BarChart3, Play } from 'lucide-react'
import { DemoBanner, EmptyState, ErrorState, LoadingPanel, PageIntro } from '@/components/common/page-primitives'
import { TaskWorkflowBar } from '@/components/common/task-workflow-bar'
import { AnnotationEditor } from '@/components/task-detail/annotation-editor'
import { GroundTruthInspector } from '@/components/task-detail/ground-truth-inspector'
import { SceneInfoPanel } from '@/components/task-detail/scene-info-panel'
import { SceneViewer } from '@/components/task-detail/scene-viewer'
import { QuestionCard } from '@/components/task-detail/question-card'
import { ValidationReport } from '@/components/task-detail/validation-report'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api, ApiError } from '@/lib/api/client'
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
  const isBenchmarkReady = Boolean(task.ground_truth_verified && task.questions.length > 0)
  const encodedId = encodeURIComponent(task.id)

  return (
    <>
      <PageIntro
        source={source}
        description={task.description}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" render={<Link href="/tasks" />}>
              <ArrowLeft aria-hidden className="size-4" />
              All tasks
            </Button>
            {isBenchmarkReady && (
              <Button size="sm" render={<Link href={`/evaluate?taskId=${encodedId}`} />}>
                <Play aria-hidden className="size-4" />
                Evaluate models
              </Button>
            )}
            <Button variant="outline" size="sm" render={<Link href={`/tasks/${encodedId}/analytics`} />}>
              <BarChart3 aria-hidden className="size-4" />
              Task analytics
            </Button>
          </div>
        }
      />
      <DemoBanner source={source} />
      <TaskWorkflowBar taskId={task.id} activeStep="annotate" isBenchmarkReady={isBenchmarkReady} />

      <p className="mb-6 font-mono text-sm text-primary">{task.id}</p>

      {task.lifecycle_stage === 'annotation_pending' && !task.ground_truth_verified && (
        <div
          role="status"
          className="mb-6 rounded-lg border border-warning/40 bg-warning/10 px-4 py-3 text-sm text-foreground"
        >
          <span className="font-semibold text-warning">Awaiting annotation verification. </span>
          {task.ai_proposals && task.ai_proposals.detections.length > 0
            ? `${task.ai_proposals.detections.length} unverified AI bounding-box proposal(s) are loaded in the Annotation Review editor below. Review, edit, and approve them to generate benchmark questions.`
            : 'Use the Annotation Review editor below to generate AI bounding-box proposals or draw boxes manually, then approve ground truth to generate questions.'}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <div className="xl:col-span-3">
          <SceneViewer
            task={task}
            selectedEntityId={selectedEntityId}
            onSelectEntity={onSelectEntity}
          />
        </div>
        <div className="xl:col-span-2 flex flex-col gap-4">
          <SceneInfoPanel config={task.config} description={task.description} createdAt={task.created_at} />
          {(task.source_background_id || task.image_generation_provider) && (
            <Card className="border-border bg-card">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Generation provenance & verification</CardTitle>
                <CardDescription className="text-xs">
                  Read-only source background metadata and generated-image verification state.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 text-xs">
                {task.source_background_id && (
                  <div className="flex items-center gap-3">
                    <img
                      src={api.backgroundImageUrl(task.source_background_id)}
                      alt={`Curated source ${task.source_background_id}`}
                      className="h-16 w-24 rounded border border-border object-cover"
                    />
                    <div className="flex flex-col gap-1">
                      <span>
                        Source ID: <span className="font-mono">{task.source_background_id}</span>
                      </span>
                      <span>
                        Division: <span className="font-mono">{task.division ?? 'normal'}</span>
                      </span>
                      <span>
                        Status:{' '}
                        <span className="font-mono">
                          {task.ground_truth_verified ? 'Verified' : (task.annotation_verification_status ?? 'pending_verification')}
                        </span>
                      </span>
                    </div>
                  </div>
                )}
                {task.image_generation_provider && (
                  <p className="text-muted-foreground">
                    Provider: <span className="font-mono text-foreground">{task.image_generation_provider}</span> ({task.image_generation_status ?? 'generated'})
                  </p>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <div className="mt-6 flex flex-col gap-6">
        {source === 'live' && (
          <AnnotationEditor
            task={task}
            selectedEntityId={selectedEntityId}
            onSelectEntity={onSelectEntity}
            onVerified={onRevalidated}
          />
        )}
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
