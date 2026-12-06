import Link from 'next/link'
import { BarChart3, CircleAlert, CircleCheck, Circle, Loader2 } from 'lucide-react'
import { DemoBadge, EmptyState, RunStatusBadge } from '@/components/common/page-primitives'
import type { EvaluationRunState } from '@/components/evaluate/use-evaluation-run'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatMilliseconds, formatPercent } from '@/lib/format'
import { ERROR_CATEGORY_LABELS } from '@/lib/labels'
import type { ModelProvider, ModelRunResult } from '@/lib/types'

interface EvaluationRunPanelProps {
  run: EvaluationRunState
  onReset: () => void
  modelNames: ModelProvider[]
}

export function EvaluationRunPanel({ run, onReset, modelNames }: EvaluationRunPanelProps) {
  const nameOf = (modelId: string) => modelNames.find((model) => model.model_id === modelId)?.name ?? modelId

  return (
    <Card className="border-border bg-card" aria-live="polite">
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-base">Execution</CardTitle>
          {run.source === 'demo' && <DemoBadge />}
        </div>
        <CardDescription>
          {run.source === 'demo'
            ? 'Simulated run on demo data. No model was called.'
            : 'Live model execution reported by the backend.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {run.phase === 'idle' && (
          <EmptyState title="No evaluation yet" description="Select a task, models and questions, then run the evaluation." />
        )}

        {run.phase === 'running' && run.source && (
          <ul className="flex flex-col gap-1.5">
            {run.requestedModelIds.map((modelId) => (
              <li key={modelId} className="flex items-center gap-2.5 text-sm">
                <Loader2 aria-hidden className="size-4 animate-spin text-primary" />
                <span>{nameOf(modelId)}</span>
                <span className="ml-auto text-xs text-muted-foreground">Running</span>
              </li>
            ))}
            {run.result?.models.map((model) => (
              <li key={model.model_id} className="flex items-center gap-2.5 text-sm">
                <StatusIcon status={model} />
                <span>{model.model_name}</span>
                <span className="ml-auto text-xs text-muted-foreground">{model.status}</span>
              </li>
            ))}
          </ul>
        )}

        {run.phase === 'failed' && run.error && (
          <div role="alert" className="flex gap-3 rounded-md border border-destructive/40 bg-destructive/10 p-4">
            <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-destructive" />
            <div className="flex flex-col gap-2">
              <p className="text-sm font-medium">Evaluation failed</p>
              <p className="text-sm text-muted-foreground">{run.error}</p>
              <Button type="button" variant="outline" size="sm" className="w-fit" onClick={onReset}>
                Dismiss
              </Button>
            </div>
          </div>
        )}

        {run.phase === 'completed' && run.result && (
          <>
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm text-muted-foreground">Run status</span>
              <RunStatusBadge status={run.result.status} />
            </div>
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="border-border hover:bg-transparent">
                    <TableHead>Model</TableHead>
                    <TableHead className="text-right">Accuracy</TableHead>
                    <TableHead className="text-right">Time</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {run.result.models.map((model) => (
                    <TableRow key={model.model_id} className="border-border">
                      <TableCell className="text-sm">
                        <div className="flex flex-col">
                          <span>
                            {model.model_name}
                            {model.is_mock && (
                              <span className="ml-1.5 font-mono text-[10px] text-warning">(Simulated)</span>
                            )}
                            {model.is_exploratory_router && (
                              <span className="ml-1.5 font-mono text-[10px] text-primary">(Exploratory router)</span>
                            )}
                            {model.rate_limited && (
                              <span className="ml-1.5 font-mono text-[10px] text-warning">(Rate limited)</span>
                            )}
                          </span>
                          {(model.actual_model_id || model.total_tokens) && (
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {model.actual_model_id ?? model.model_id}
                              {model.total_tokens ? ` · ${model.total_tokens} tokens` : ''}
                            </span>
                          )}
                          {model.error && (
                            <span className="text-xs text-destructive">{model.error}</span>
                          )}
                        </div>
                      </TableCell>
                      <TableCell className="text-right font-mono text-sm tabular-nums">
                        <div className="flex flex-col items-end">
                          <span>{formatPercent(model.accuracy)}</span>
                          {(model.total_questions ?? 0) > 0 && (
                            <span className="text-[11px] text-muted-foreground">
                              {model.correct_count ?? 0}/{model.scored_questions ?? 0} scored · {model.scored_questions ?? 0}/{model.total_questions} cov
                              {(model.format_error_count ?? 0) > 0 ? ` · ${model.format_error_count} fmt err` : ''}
                              {(model.provider_error_count ?? 0) > 0 ? ` · ${model.provider_error_count} api err` : ''}
                            </span>
                          )}
                        </div>
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs tabular-nums">
                        {formatMilliseconds(model.execution_ms)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <ErrorSummary result={run.result} />
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                render={
                  <Link
                    href={`/tasks/${encodeURIComponent(run.result.task.id)}/analytics?evaluationId=${encodeURIComponent(run.result.id)}`}
                  />
                }
              >
                <BarChart3 aria-hidden className="size-4" />
                Open task analytics
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                render={<Link href={`/evaluations/${encodeURIComponent(run.result.id)}`} />}
              >
                Full comparison
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={onReset}>
                New evaluation
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}

function StatusIcon({ status }: { status: ModelRunResult }) {
  if (status.status === 'completed') return <CircleCheck aria-hidden className="size-4 text-success" />
  if (status.status === 'failed') return <CircleAlert aria-hidden className="size-4 text-destructive" />
  if (status.status === 'running') return <Loader2 aria-hidden className="size-4 animate-spin text-primary" />
  return <Circle aria-hidden className="size-4 text-muted-foreground" />
}

function ErrorSummary({ result }: { result: { answers: { error: string | null; error_category: keyof typeof ERROR_CATEGORY_LABELS | null }[] } }) {
  const errors = result.answers.filter((answer) => answer.error)
  if (errors.length === 0) return null
  return (
    <div className="rounded-md border border-warning/40 bg-warning/10 p-3 text-xs">
      <p className="font-medium text-foreground">
        {errors.length} answer{errors.length === 1 ? '' : 's'} returned errors
      </p>
      <ul className="mt-1 list-inside list-disc text-muted-foreground">
        {errors.slice(0, 5).map((answer, index) => (
          <li key={index}>
            {answer.error_category ? ERROR_CATEGORY_LABELS[answer.error_category] : 'Error'}: {answer.error}
          </li>
        ))}
      </ul>
    </div>
  )
}
