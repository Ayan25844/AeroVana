'use client'

import Link from 'next/link'
import { ArrowLeft, Download } from 'lucide-react'
import { DemoBanner, EmptyState, ErrorState, LoadingPanel, PageIntro, RunStatusBadge, ValidationBadge } from '@/components/common/page-primitives'
import { SceneImage } from '@/components/common/scene-image'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { ApiError } from '@/lib/api/client'
import { useBackendHealth, useEvaluationResult } from '@/lib/api/use-backend'
import { formatDateTime, formatMilliseconds, formatPercent } from '@/lib/format'
import { CAPABILITY_LABELS, ERROR_CATEGORY_LABELS, SCORING_LABELS } from '@/lib/labels'
import type { Capability, EvaluationResult, ModelAnswer } from '@/lib/types'

/** Capability rows shown in the comparison table; "Accuracy" is the overall score. */
const COMPARISON_ROWS: { label: string; capability: Capability | null }[] = [
  { label: 'Accuracy', capability: null },
  { label: 'Counting', capability: 'object_counting' },
  { label: 'Spatial reasoning', capability: 'spatial_reasoning' },
  { label: 'Occlusion', capability: 'occlusion_visibility' },
  { label: 'Scene understanding', capability: 'obstacle_identification' },
]

interface EvaluationComparisonViewProps {
  evaluationId: string
}

export function EvaluationComparisonView({ evaluationId }: EvaluationComparisonViewProps) {
  const { source } = useBackendHealth()
  const { data, error, isLoading, mutate } = useEvaluationResult(evaluationId)

  if (isLoading) {
    return (
      <>
        <PageIntro source={source} description="Loading evaluation…" />
        <LoadingPanel rows={8} />
      </>
    )
  }

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        title="Evaluation not found"
        description={`No evaluation with ID ${evaluationId} exists.`}
        action={
          <Button variant="outline" size="sm" render={<Link href="/evaluate" />}>Back to evaluations</Button>
        }
      />
    )
  }

  if (error) {
    return <ErrorState title="Evaluation could not be loaded" message={error.message} onRetry={() => void mutate()} />
  }

  if (!data) {
    return <EmptyState title="Evaluation unavailable" description="The evaluation returned no data." />
  }

  return <ComparisonContent result={data} source={source} />
}

function ComparisonContent({ result, source }: { result: EvaluationResult; source: 'live' | 'demo' }) {
  const exportJson = () => {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `${result.id}.json`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return (
    <>
      <PageIntro
        source={source}
        description={`Task ${result.task.id} · ${result.questions.length} questions · ${result.models.length} models`}
        actions={
          <>
            <Button variant="outline" size="sm" render={<Link href="/evaluate" />}>
                <ArrowLeft aria-hidden className="size-4" />
                New evaluation
              </Button>
            <Button size="sm" onClick={exportJson}>
              <Download aria-hidden className="size-4" />
              Export results JSON
            </Button>
          </>
        }
      />
      <DemoBanner source={source} />

      <div className="mb-6 flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <span className="font-mono text-foreground">{result.id}</span>
        <RunStatusBadge status={result.status} />
        <span>Run on {formatDateTime(result.created_at)}</span>
      </div>

      <Card className="mb-6 border-border bg-card">
        <CardHeader>
          <CardTitle className="text-base">Model comparison</CardTitle>
          <CardDescription>Scores are computed from stored reference answers only.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead>Metric</TableHead>
                  {result.models.map((model) => (
                    <TableHead key={model.model_id} className="text-right">
                      {model.model_name}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {COMPARISON_ROWS.map((row) => (
                  <TableRow key={row.label} className="border-border">
                    <TableCell className="font-medium">{row.label}</TableCell>
                    {result.models.map((model) => {
                      const value =
                        row.capability === null ? model.accuracy : (model.accuracy_by_capability[row.capability] ?? null)
                      return (
                        <TableCell key={model.model_id} className="text-right font-mono text-sm tabular-nums">
                          {formatPercent(value)}
                        </TableCell>
                      )
                    })}
                  </TableRow>
                ))}
                <TableRow className="border-border">
                  <TableCell className="font-medium">Scored coverage</TableCell>
                  {result.models.map((model) => {
                    const hasRecorded = (model.total_questions ?? 0) > 0
                    const modelAns = result.answers.filter((a) => a.model_id === model.model_id)
                    const total = hasRecorded ? (model.total_questions ?? 0) : result.questions.length
                    const scored = hasRecorded
                      ? (model.scored_questions ?? 0)
                      : modelAns.filter((a) => a.score !== null && a.score !== undefined).length
                    const correct = hasRecorded
                      ? (model.correct_count ?? 0)
                      : modelAns.filter((a) => a.is_correct === true).length
                    const incorrect = hasRecorded
                      ? (model.incorrect_count ?? 0)
                      : modelAns.filter((a) => a.is_correct === false && a.error_category !== 'provider_error').length
                    const fmtErr = hasRecorded
                      ? (model.format_error_count ?? 0)
                      : modelAns.filter((a) => a.error_category === 'format_error').length
                    const apiErr = hasRecorded
                      ? (model.provider_error_count ?? 0)
                      : modelAns.filter(
                          (a) => a.evaluation_status === 'error' || a.evaluation_status === 'provider_unavailable',
                        ).length
                    return (
                      <TableCell key={model.model_id} className="text-right font-mono text-xs tabular-nums">
                        {total > 0
                          ? `${scored}/${total} (${correct}✓ · ${incorrect}✗ · ${fmtErr} fmt · ${apiErr} api)`
                          : 'Coverage unavailable'}
                      </TableCell>
                    )
                  })}
                </TableRow>
                <TableRow className="border-border">
                  <TableCell className="font-medium">Execution time</TableCell>
                  {result.models.map((model) => (
                    <TableCell key={model.model_id} className="text-right font-mono text-xs tabular-nums">
                      {formatMilliseconds(model.execution_ms)}
                    </TableCell>
                  ))}
                </TableRow>
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      <section aria-labelledby="question-comparison-heading" className="flex flex-col gap-4">
        <h2 id="question-comparison-heading" className="text-base font-semibold">
          Question-level comparison
        </h2>
        {result.questions.length === 0 ? (
          <EmptyState title="No questions" description="This evaluation contains no questions." />
        ) : (
          <ul className="flex flex-col gap-4">
            {result.questions.map((question, index) => {
              const answersForQuestion = result.answers.filter((answer) => answer.question_id === question.id)
              return (
                <li key={question.id}>
                  <Card className="border-border bg-card">
                    <CardHeader className="gap-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-xs text-muted-foreground">
                          Q{String(index + 1).padStart(2, '0')} · {CAPABILITY_LABELS[question.capability]} ·{' '}
                          {SCORING_LABELS[question.scoring_method]}
                        </span>
                        <ValidationBadge status={question.validation_status} />
                      </div>
                      <CardTitle className="text-sm leading-relaxed font-medium">{question.question}</CardTitle>
                      <p className="rounded-md border border-success/30 bg-success/5 px-3 py-2 text-sm">
                        <span className="text-[11px] font-medium tracking-wide text-success uppercase">Reference answer </span>
                        {question.reference_answer}
                      </p>
                    </CardHeader>
                    <CardContent>
                      <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                        {result.models.map((model) => {
                          const answer = answersForQuestion.find((item) => item.model_id === model.model_id)
                          return (
                            <li key={model.model_id}>
                              <ModelAnswerCell modelName={model.model_name} answer={answer} />
                            </li>
                          )
                        })}
                      </ul>
                    </CardContent>
                  </Card>
                </li>
              )
            })}
          </ul>
        )}
      </section>
    </>
  )
}

function ModelAnswerCell({ modelName, answer }: { modelName: string; answer: ModelAnswer | undefined }) {
  if (!answer) {
    return (
      <div className="flex h-full flex-col gap-2 rounded-md border border-dashed border-border p-3">
        <span className="text-sm font-medium">{modelName}</span>
        <span className="text-xs text-muted-foreground">No answer recorded</span>
      </div>
    )
  }

  const correctness =
    answer.is_correct === null
      ? { label: 'Not scored', className: 'text-muted-foreground' }
      : answer.is_correct
        ? { label: 'Correct', className: 'text-success' }
        : { label: 'Incorrect', className: 'text-destructive' }

  return (
    <div className="flex h-full flex-col gap-2 rounded-md border border-border p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{modelName}</span>
        <span className={`text-xs font-medium ${correctness.className}`}>{correctness.label}</span>
      </div>
      {answer.error ? (
        <p className="text-sm text-destructive">{answer.error}</p>
      ) : (
        <p className="text-sm leading-relaxed">{answer.response ?? 'No response'}</p>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-2 text-[11px] text-muted-foreground">
        <span>{formatMilliseconds(answer.execution_ms)}</span>
        {answer.error_category && (
          <Badge variant="outline" className="text-[10px]">
            {ERROR_CATEGORY_LABELS[answer.error_category]}
          </Badge>
        )}
      </div>
    </div>
  )
}
