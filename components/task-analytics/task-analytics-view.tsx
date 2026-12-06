'use client'

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Play } from 'lucide-react'
import { MetricBarChart } from '@/components/analytics/metric-bar-chart'
import {
  DemoBanner,
  EmptyState,
  ErrorState,
  LoadingPanel,
  PageIntro,
  RunStatusBadge,
  ValidationBadge,
} from '@/components/common/page-primitives'
import { SceneImage } from '@/components/common/scene-image'
import { TaskWorkflowBar } from '@/components/common/task-workflow-bar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useBackendHealth, useTaskEvaluations, useVisualTask } from '@/lib/api/use-backend'
import { formatDateTime, formatMilliseconds, formatPercent } from '@/lib/format'
import { CAPABILITY_LABELS } from '@/lib/labels'
import {
  buildDeterministicExplanation,
  classifyAnswerOutcome,
  computeCategoryBreakdown,
  computeIoU,
  computeModelStats,
  parseBBoxCoords,
} from '@/lib/task-analytics'
import type { EvaluationResult, VisualTask } from '@/lib/types'
import { cn } from '@/lib/utils'

interface TaskAnalyticsViewProps {
  taskId: string
  initialEvaluationId?: string
}

export function TaskAnalyticsView({ taskId, initialEvaluationId }: TaskAnalyticsViewProps) {
  const { source } = useBackendHealth()
  const { data: task, error: taskError, isLoading: taskLoading, mutate: mutateTask } = useVisualTask(taskId)
  const {
    data: evaluations,
    error: evalsError,
    isLoading: evalsLoading,
    mutate: mutateEvals,
  } = useTaskEvaluations(taskId)

  const [selectedEvalId, setSelectedEvalId] = useState<string>(initialEvaluationId ?? '')

  useEffect(() => {
    if (!evaluations || evaluations.length === 0) return
    if (selectedEvalId && evaluations.some((e) => e.id === selectedEvalId)) return
    if (initialEvaluationId && evaluations.some((e) => e.id === initialEvaluationId)) {
      setSelectedEvalId(initialEvaluationId)
      return
    }
    setSelectedEvalId(evaluations[0].id)
  }, [evaluations, initialEvaluationId, selectedEvalId])

  if (taskLoading || evalsLoading) {
    return (
      <>
        <PageIntro source={source} description="Loading task-specific analytics…" />
        <LoadingPanel rows={8} />
      </>
    )
  }

  if (taskError || evalsError) {
    return (
      <ErrorState
        title="Task analytics could not be loaded"
        message={(taskError ?? evalsError)?.message ?? 'Unknown error'}
        onRetry={() => {
          void mutateTask()
          void mutateEvals()
        }}
      />
    )
  }

  if (!task) {
    return <EmptyState title="Task not found" description={`No task ${taskId} exists.`} />
  }

  const runs = evaluations ?? []
  const activeRun = runs.find((r) => r.id === selectedEvalId) ?? runs[0] ?? null

  return (
    <TaskAnalyticsContent
      task={task}
      runs={runs}
      activeRun={activeRun}
      onSelectRun={setSelectedEvalId}
      source={source}
    />
  )
}

function TaskAnalyticsContent({
  task,
  runs,
  activeRun,
  onSelectRun,
  source,
}: {
  task: VisualTask
  runs: EvaluationResult[]
  activeRun: EvaluationResult | null
  onSelectRun: (id: string) => void
  source: 'live' | 'demo'
}) {
  const [drilldownModelId, setDrilldownModelId] = useState<string>('')
  const encodedId = encodeURIComponent(task.id)

  useEffect(() => {
    if (!activeRun || activeRun.models.length === 0) return
    if (drilldownModelId && activeRun.models.some((m) => m.model_id === drilldownModelId)) return
    setDrilldownModelId(activeRun.models[0].model_id)
  }, [activeRun, drilldownModelId])

  const statsList = useMemo(() => {
    if (!activeRun) return []
    return activeRun.models.map((m) => computeModelStats(m, activeRun.questions, activeRun.answers))
  }, [activeRun])

  const fixedStats = statsList.filter(
    (s) => !s.model.is_exploratory_router && s.model.model_id !== 'openrouter/free',
  )
  const routerStats = statsList.filter(
    (s) => s.model.is_exploratory_router || s.model.model_id === 'openrouter/free',
  )

  const chartData = fixedStats.map((s) => ({
    key: s.model.model_id,
    label: s.model.model_name,
    value: s.model.accuracy ?? (s.scored > 0 ? s.correct / s.scored : null),
  }))

  const categoryRows = useMemo(
    () => (activeRun ? computeCategoryBreakdown(activeRun) : []),
    [activeRun],
  )

  const activeDrilldown =
    statsList.find((s) => s.model.model_id === drilldownModelId) ?? statsList[0] ?? null

  return (
    <>
      <PageIntro
        source={source}
        description={`Task-scoped performance and answer-level analysis for ${task.id}.`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" render={<Link href={`/tasks/${encodedId}`} />}>
              <ArrowLeft aria-hidden className="size-4" />
              Back to task
            </Button>
            <Button size="sm" render={<Link href={`/evaluate?taskId=${encodedId}`} />}>
              <Play aria-hidden className="size-4" />
              Run new evaluation
            </Button>
          </div>
        }
      />
      <DemoBanner source={source} />
      <TaskWorkflowBar
        taskId={task.id}
        activeStep="analytics"
        isBenchmarkReady={Boolean(task.ground_truth_verified && task.questions.length > 0)}
        hasEvaluations={runs.length > 0}
      />

      {/* 1. Task overview & run selector */}
      <Card className="mb-6 border-border bg-card">
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <CardTitle className="text-base">1. Task &amp; evaluation run overview</CardTitle>
              <CardDescription>
                Scoped strictly to task <span className="font-mono text-foreground">{task.id}</span>
                {activeRun ? (
                  <>
                    {' '}
                    · Evaluation <span className="font-mono text-foreground">{activeRun.id}</span>
                  </>
                ) : null}
              </CardDescription>
            </div>
            {runs.length > 0 && activeRun && (
              <div className="flex items-center gap-2">
                <Select value={activeRun.id} onValueChange={(v) => v && onSelectRun(v)}>
                  <SelectTrigger className="w-72">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent alignItemWithTrigger={false}>
                    {runs.map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {r.id} · {formatDateTime(r.created_at)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <RunStatusBadge status={activeRun.status} />
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <SceneImage
            src={task.image?.url ?? null}
            alt={`Task ${task.id}`}
            className="aspect-[4/3] w-full rounded-md border border-border"
          />
          <div className="flex flex-col justify-between gap-2 text-sm md:col-span-3">
            <p className="text-muted-foreground">{task.description}</p>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="outline">
                {task.ground_truth_verified ? 'Ground truth verified' : 'Unverified'}
              </Badge>
              {task.validation && <ValidationBadge status={task.validation.status} />}
              <Badge variant="outline">{task.entities.length} verified entities</Badge>
              <Badge variant="outline">{task.questions.length} questions</Badge>
              <Badge variant="outline">{runs.length} evaluation run(s)</Badge>
            </div>
          </div>
        </CardContent>
      </Card>

      {!activeRun ? (
        <EmptyState
          title="No evaluation runs for this task yet"
          description="Run at least one model evaluation on this task to inspect charts and answer-level analysis."
          action={
            <Button size="sm" render={<Link href={`/evaluate?taskId=${encodedId}`} />}>
              <Play aria-hidden className="size-4" />
              Evaluate models for this task
            </Button>
          }
        />
      ) : (
        <div className="flex flex-col gap-6">
          {/* 2. Model Comparison Graph */}
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">2. Model comparison graph (fixed models)</CardTitle>
              <CardDescription>
                Accuracy is computed over scored answers only; response coverage is reported separately below.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="lg:col-span-2">
                {chartData.length === 0 ? (
                  <EmptyState
                    title="No fixed-model scores"
                    description="No fixed benchmark models produced scored answers in this run."
                  />
                ) : (
                  <MetricBarChart
                    data={chartData}
                    formatValue={(v) => `${Math.round(v * 100)}%`}
                    ariaLabel="Model accuracy comparison"
                    domain={[0, 1]}
                  />
                )}
              </div>
              <div className="flex flex-col gap-2">
                <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                  Response coverage (scored / total)
                </p>
                {fixedStats.map((s) => (
                  <div
                    key={s.model.model_id}
                    className="flex items-center justify-between rounded border border-border px-3 py-2 text-xs"
                  >
                    <span className="truncate font-medium">{s.model.model_name}</span>
                    <span className="font-mono text-muted-foreground">
                      {s.scored}/{s.total} ({s.coveragePct}%)
                    </span>
                  </div>
                ))}
                {routerStats.length > 0 && (
                  <div className="mt-2 rounded border border-dashed border-border p-2.5 text-xs">
                    <p className="font-semibold text-foreground">Exploratory router (separate)</p>
                    {routerStats.map((s) => (
                      <p key={s.model.model_id} className="mt-1 text-muted-foreground">
                        Actual model:{' '}
                        <span className="font-mono text-foreground">
                          {s.model.actual_model_id ?? s.model.model_id}
                        </span>{' '}
                        · {s.correct}/{s.scored} scored ({s.scored}/{s.total} cov)
                      </p>
                    ))}
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* 3. Model Performance Summary */}
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">3. Model performance summary</CardTitle>
              <CardDescription>
                Distinguishes reasoning mistakes from format errors, API failures, and skipped requests.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="border-border hover:bg-transparent">
                    <TableHead>Model</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Accuracy</TableHead>
                    <TableHead className="text-right">Coverage</TableHead>
                    <TableHead className="text-right">Correct</TableHead>
                    <TableHead className="text-right">Incorrect</TableHead>
                    <TableHead className="text-right">Format err</TableHead>
                    <TableHead className="text-right">API / Skip</TableHead>
                    <TableHead className="text-right">Time</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {statsList.map((s) => (
                    <TableRow key={s.model.model_id} className="border-border">
                      <TableCell>
                        <div className="flex flex-col">
                          <span className="font-medium">{s.model.model_name}</span>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {s.model.actual_model_id ?? s.model.model_id}
                            {s.model.is_exploratory_router ? ' · exploratory' : ''}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <RunStatusBadge status={s.model.status} />
                      </TableCell>
                      <TableCell className="text-right font-mono text-sm">
                        {formatPercent(s.model.accuracy)}{' '}
                        <span className="text-xs text-muted-foreground">
                          ({s.correct}/{s.scored})
                        </span>
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs">
                        {s.scored}/{s.total} ({s.coveragePct}%)
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs text-success">
                        {s.correct}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs text-destructive">
                        {s.incorrect}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs text-warning">
                        {s.formatErrors}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs text-muted-foreground">
                        {s.providerErrors}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs">
                        {formatMilliseconds(s.model.execution_ms)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          {/* 4. Question-by-Question Response Comparison */}
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">4. Question-by-question response comparison</CardTitle>
              <CardDescription>
                Raw model responses are preserved alongside normalized answers and deterministic scoring explanations.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="border-border hover:bg-transparent">
                    <TableHead className="min-w-56">Question &amp; Reference</TableHead>
                    {activeRun.models.map((m) => (
                      <TableHead key={m.model_id} className="min-w-48">
                        {m.model_name}
                      </TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {activeRun.questions.map((q, idx) => (
                    <TableRow key={q.id} className="border-border align-top">
                      <TableCell className="space-y-1.5">
                        <div className="flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                          <span>Q{String(idx + 1).padStart(2, '0')}</span>
                          <span>·</span>
                          <span>{CAPABILITY_LABELS[q.capability]}</span>
                        </div>
                        <p className="text-xs font-medium text-foreground">{q.question}</p>
                        <p className="rounded bg-success/10 px-2 py-1 font-mono text-[11px] text-success">
                          Ref: {q.reference_answer}
                        </p>
                      </TableCell>
                      {activeRun.models.map((m) => {
                        const ans = activeRun.answers.find(
                          (a) => a.question_id === q.id && a.model_id === m.model_id,
                        )
                        const outcome = classifyAnswerOutcome(ans)
                        const explanation = buildDeterministicExplanation(q, ans)
                        return (
                          <TableCell key={m.model_id} className="space-y-1.5 text-xs">
                            <Badge
                              variant="outline"
                              className={cn(
                                'text-[10px]',
                                outcome.kind === 'correct' && 'border-success/40 bg-success/10 text-success',
                                outcome.kind === 'incorrect' &&
                                  'border-destructive/40 bg-destructive/10 text-destructive',
                                (outcome.kind === 'format_error' || outcome.kind === 'manual_review') &&
                                  'border-warning/40 bg-warning/10 text-warning',
                                (outcome.kind === 'provider_error' || outcome.kind === 'skipped') &&
                                  'border-border text-muted-foreground',
                              )}
                            >
                              {outcome.label}
                            </Badge>
                            {ans?.response && (
                              <p className="font-mono text-[11px] break-all text-foreground">
                                Raw: {ans.response}
                              </p>
                            )}
                            {ans?.normalized_response && ans.normalized_response !== ans.response && (
                              <p className="font-mono text-[11px] break-all text-primary">
                                Norm: {ans.normalized_response}
                              </p>
                            )}
                            <p className="text-[11px] text-muted-foreground">{explanation}</p>
                          </TableCell>
                        )
                      })}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>

          {/* 5. Model-Specific Error Analysis & Drill-Down */}
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">5. Model-specific error analysis &amp; drill-down</CardTitle>
              <CardDescription>
                Select any model to inspect its individual answers, bounding-box IoU comparisons, and API failures.
              </CardDescription>
              <div className="flex flex-wrap gap-2 pt-2">
                {statsList.map((s) => (
                  <Button
                    key={s.model.model_id}
                    type="button"
                    size="sm"
                    variant={s.model.model_id === activeDrilldown?.model.model_id ? 'default' : 'outline'}
                    onClick={() => setDrilldownModelId(s.model.model_id)}
                  >
                    {s.model.model_name}
                  </Button>
                ))}
              </div>
            </CardHeader>
            {activeDrilldown && (
              <CardContent className="flex flex-col gap-4">
                <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                  <span>
                    Actual model:{' '}
                    <span className="font-mono text-foreground">
                      {activeDrilldown.model.actual_model_id ?? activeDrilldown.model.model_id}
                    </span>
                  </span>
                  <span>·</span>
                  <span>Time: {formatMilliseconds(activeDrilldown.model.execution_ms)}</span>
                  {activeDrilldown.model.total_tokens ? (
                    <>
                      <span>·</span>
                      <span>Tokens: {activeDrilldown.model.total_tokens}</span>
                    </>
                  ) : null}
                </div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {activeRun.questions.map((q, idx) => {
                    const ans = activeRun.answers.find(
                      (a) =>
                        a.question_id === q.id && a.model_id === activeDrilldown.model.model_id,
                    )
                    const outcome = classifyAnswerOutcome(ans)
                    const explanation = buildDeterministicExplanation(q, ans)
                    const refBox =
                      q.answer_type === 'spatial_relation' ? parseBBoxCoords(q.reference_answer) : null
                    const predBox =
                      q.answer_type === 'spatial_relation'
                        ? parseBBoxCoords(ans?.normalized_response ?? ans?.response)
                        : null
                    const iou = refBox && predBox ? computeIoU(refBox, predBox) : null

                    return (
                      <div key={q.id} className="rounded-md border border-border p-3 text-xs space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-muted-foreground">
                            Q{String(idx + 1).padStart(2, '0')} · {CAPABILITY_LABELS[q.capability]}
                          </span>
                          <Badge variant="outline" className="text-[10px]">
                            {outcome.label}
                          </Badge>
                        </div>
                        <p className="font-medium text-foreground">{q.question}</p>
                        <p className="font-mono text-[11px] text-success">Ref: {q.reference_answer}</p>
                        <p className="font-mono text-[11px] text-foreground">
                          Raw: {ans?.response ?? '—'}
                        </p>
                        {iou !== null && (
                          <p className="font-mono text-[11px] text-primary">
                            IoU: {iou.toFixed(4)} (threshold 0.50)
                          </p>
                        )}
                        <p className="text-muted-foreground">{explanation}</p>
                      </div>
                    )
                  })}
                </div>
              </CardContent>
            )}
          </Card>

          {/* 6. Performance by Question Category */}
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">6. Performance by question category</CardTitle>
              <CardDescription>
                Accuracy and scored coverage per visual reasoning capability for this run.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="border-border hover:bg-transparent">
                    <TableHead>Category</TableHead>
                    <TableHead className="text-right">Questions</TableHead>
                    {activeRun.models.map((m) => (
                      <TableHead key={m.model_id} className="text-right">
                        {m.model_name}
                      </TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {categoryRows.map((row) => (
                    <TableRow key={row.capability} className="border-border">
                      <TableCell className="font-medium">
                        {CAPABILITY_LABELS[row.capability]}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs">{row.total}</TableCell>
                      {activeRun.models.map((m) => {
                        const cell = row.byModel[m.model_id]
                        return (
                          <TableCell key={m.model_id} className="text-right font-mono text-xs">
                            {cell && cell.accuracyPct !== null
                              ? `${cell.accuracyPct}% (${cell.correct}/${cell.scored})`
                              : `— (0/${row.total})`}
                          </TableCell>
                        )
                      })}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </div>
      )}
    </>
  )
}
