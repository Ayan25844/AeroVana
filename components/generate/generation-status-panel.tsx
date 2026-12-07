import Link from 'next/link'
import { Check, CircleAlert, Circle, Loader2, ArrowRight, RotateCcw } from 'lucide-react'
import { DemoBadge, EmptyState, ValidationBadge } from '@/components/common/page-primitives'
import { SceneImage } from '@/components/common/scene-image'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ENVIRONMENT_LABELS, FLOOD_SEVERITY_LABELS, GENERATION_STAGE_LABELS } from '@/lib/labels'
import { GENERATION_STAGES, type VisualTask } from '@/lib/types'
import { cn } from '@/lib/utils'
import type { GenerationState } from '@/components/generate/use-task-generation'

interface GenerationStatusPanelProps {
  generation: GenerationState
  onReset: () => void
}

export function GenerationStatusPanel({ generation, onReset }: GenerationStatusPanelProps) {
  const isDemo = generation.source === 'demo'

  return (
    <Card className="border-border bg-card" aria-live="polite">
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-base">Generation progress</CardTitle>
          {isDemo && <DemoBadge />}
        </div>
        <CardDescription>
          {isDemo
            ? 'Simulated stages. The backend is unreachable, so this run does not query any model.'
            : 'Live stages reported by the AeroVana backend.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-6">
        {generation.phase === 'idle' ? (
          <EmptyState
            title="No generation running"
            description="Configure the scene and generate one visual task. Progress and the scene preview appear here."
          />
        ) : (
          <ol className="flex flex-col gap-1">
            {GENERATION_STAGES.map((stage, index) => {
              const awaitingAnnotation =
                generation.phase === 'completed' &&
                generation.task?.lifecycle_stage === 'annotation_pending'
              const done =
                generation.phase === 'completed' &&
                (!awaitingAnnotation || index <= 1)
              const active =
                (generation.phase === 'running' && index === generation.stageIndex) ||
                (awaitingAnnotation && index === 2)
              const failed = generation.phase === 'failed' && index === generation.stageIndex
              return (
                <li key={stage} className="flex items-center gap-3 rounded-md px-2 py-2">
                  <StageIcon done={done} active={active} failed={failed} />
                  <span
                    className={cn(
                      'text-sm',
                      done || active || failed ? 'text-foreground' : 'text-muted-foreground',
                      active && 'font-medium',
                    )}
                  >
                    {GENERATION_STAGE_LABELS[stage]}
                  </span>
                  <span className="sr-only">
                    {done ? 'complete' : active ? 'in progress' : failed ? 'failed' : 'pending'}
                  </span>
                </li>
              )
            })}
          </ol>
        )}

        {generation.phase === 'failed' && generation.error && (
          <div role="alert" className="flex gap-3 rounded-md border border-destructive/40 bg-destructive/10 p-4">
            <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-destructive" />
            <div className="flex flex-col gap-2">
              <p className="text-sm font-medium">Generation failed</p>
              <p className="text-sm text-muted-foreground">{generation.error}</p>
              <Button type="button" variant="outline" size="sm" className="w-fit" onClick={onReset}>
                <RotateCcw aria-hidden className="size-3.5" />
                Start over
              </Button>
            </div>
          </div>
        )}

        {generation.phase === 'completed' && generation.task && (
          <GeneratedResult task={generation.task} onReset={onReset} />
        )}
      </CardContent>
    </Card>
  )
}

function StageIcon({ done, active, failed }: { done: boolean; active: boolean; failed: boolean }) {
  if (failed) return <CircleAlert aria-hidden className="size-4 shrink-0 text-destructive" />
  if (done) return <Check aria-hidden className="size-4 shrink-0 text-success" />
  if (active) return <Loader2 aria-hidden className="size-4 shrink-0 animate-spin text-primary" />
  return <Circle aria-hidden className="size-4 shrink-0 text-muted-foreground/60" />
}

function GeneratedResult({ task, onReset }: { task: VisualTask; onReset: () => void }) {
  return (
    <div className="flex flex-col gap-4 border-t border-border pt-6 motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-2 motion-safe:duration-300">
      <SceneImage
        src={task.image?.url ?? null}
        alt={`Generated synthetic flood-rescue scene for task ${task.id}`}
        missingLabel="Preview unavailable for this task"
        className="aspect-[16/10] w-full rounded-md border border-border"
      />
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs text-muted-foreground">{task.id}</span>
          {task.validation && <ValidationBadge status={task.validation.status} />}
        </div>
        <p className="text-sm text-muted-foreground">
          {ENVIRONMENT_LABELS[task.config.environment]} · {FLOOD_SEVERITY_LABELS[task.config.flood_severity]} flood ·{' '}
          {task.lifecycle_stage === 'annotation_pending'
            ? 'Awaiting annotation review'
            : `${task.questions.length} questions`}
        </p>
        {task.lifecycle_stage === 'annotation_pending' && (
          <p className="rounded-md border border-warning/30 bg-warning/5 p-2.5 text-xs text-muted-foreground">
            Image generated. Open the task to review AI-proposed bounding boxes, approve ground truth, and generate benchmark questions.
          </p>
        )}
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button className="flex-1" render={<Link href={`/tasks/${encodeURIComponent(task.id)}`} />}>
            {task.lifecycle_stage === 'annotation_pending' ? 'Review & Annotate Task' : 'Open complete task'}
            <ArrowRight aria-hidden className="size-4" />
          </Button>
        <Button type="button" variant="outline" onClick={onReset}>
          Generate another
        </Button>
      </div>
    </div>
  )
}
