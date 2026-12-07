'use client'

import { useState } from 'react'
import { Check, CircleAlert, CircleCheck, CircleDashed, CircleX, Flag, Loader2, RefreshCw, RotateCcw } from 'lucide-react'
import { DemoBadge, EmptyState, ValidationBadge } from '@/components/common/page-primitives'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api/client'
import { useBackendHealth } from '@/lib/api/use-backend'
import { revalidateDemoTask } from '@/lib/demo'
import { formatDateTime } from '@/lib/format'
import { HUMAN_REVIEW_STATUS_LABELS, VALIDATION_LABELS } from '@/lib/labels'
import type { HumanReviewStatus, ValidationStatus, VisualTask } from '@/lib/types'
import { cn } from '@/lib/utils'

const CHECK_ICON: Record<ValidationStatus, { Icon: typeof CircleCheck; className: string }> = {
  passed: { Icon: CircleCheck, className: 'text-success' },
  warning: { Icon: CircleAlert, className: 'text-warning' },
  failed: { Icon: CircleX, className: 'text-destructive' },
  pending: { Icon: CircleDashed, className: 'text-muted-foreground' },
}

interface ValidationReportProps {
  task: VisualTask
  onRevalidated: () => void
}

export function ValidationReport({ task, onRevalidated }: ValidationReportProps) {
  const { source } = useBackendHealth()
  const [running, setRunning] = useState(false)
  const [runError, setRunError] = useState<string | null>(null)
  const [runMessage, setRunMessage] = useState<string | null>(null)
  const report = task.validation

  const runValidation = async () => {
    setRunning(true)
    setRunError(null)
    setRunMessage(null)
    try {
      if (source === 'demo') {
        revalidateDemoTask(task.id)
      } else {
        await api.validateTask(task.id)
      }
      onRevalidated()
      setRunMessage('Validation re-run completed.')
    } catch (error) {
      setRunError(error instanceof Error ? error.message : 'Validation could not be started.')
    } finally {
      setRunning(false)
    }
  }

  const imageOk = task.image !== null
  const questionsOk = task.questions.length > 0 && task.questions.every((q) => q.evidence_entity_ids.length > 0)

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <CardTitle className="text-base">Validation report</CardTitle>
              {source === 'demo' && <DemoBadge />}
            </div>
            <CardDescription>
              {report
                ? `Last validated ${formatDateTime(report.validated_at)}`
                : 'This task has not been validated yet.'}
            </CardDescription>
          </div>
          <Button type="button" variant="outline" onClick={() => void runValidation()} disabled={running}>
            {running ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <RefreshCw aria-hidden className="size-4" />}
            {running ? 'Validating…' : 'Run validation again'}
          </Button>
        </div>
        {runMessage && (
          <p role="status" className="text-sm text-success">
            {runMessage}
          </p>
        )}
        {runError && (
          <p role="alert" className="text-sm text-destructive">
            {runError}
          </p>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {!report ? (
          <EmptyState title="No validation report" description="Run validation to check this task's evidence." />
        ) : (
          <>
            <ul className="flex flex-col divide-y divide-border rounded-md border border-border">
              <li className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-sm">Image generated successfully</span>
                <StaticCheck ok={imageOk} />
              </li>
              <li className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-sm">Ground-truth metadata consistency</span>
                <StaticCheck ok={task.entities.length > 0} />
              </li>
              <li className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-sm">Question-to-evidence consistency</span>
                <StaticCheck ok={questionsOk} />
              </li>
              {report.checks.map((check) => {
                const { Icon, className } = CHECK_ICON[check.status]
                return (
                  <li key={check.id} className="flex items-start justify-between gap-3 px-4 py-3">
                    <div className="flex min-w-0 flex-col gap-0.5">
                      <span className="text-sm">{check.label}</span>
                      {check.detail && <span className="text-xs text-muted-foreground">{check.detail}</span>}
                    </div>
                    <span className="flex shrink-0 items-center gap-1.5 text-xs">
                      <Icon aria-hidden className={cn('size-4', className)} />
                      {VALIDATION_LABELS[check.status]}
                    </span>
                  </li>
                )
              })}
            </ul>
            <div className="flex items-center justify-between gap-3 rounded-md bg-muted/40 px-4 py-3">
              <span className="text-sm font-medium">Final validation status</span>
              <ValidationBadge status={report.status} />
            </div>
          </>
        )}
        {source === 'live' && (
          <HumanReviewPanel
            key={task.id}
            task={task}
            onUpdated={onRevalidated}
          />
        )}
      </CardContent>
    </Card>
  )
}

function HumanReviewPanel({ task, onUpdated }: { task: VisualTask; onUpdated: () => void }) {
  const [status, setStatus] = useState<HumanReviewStatus>(task.validation?.human_review_status ?? 'unreviewed')
  const [notes, setNotes] = useState(task.validation?.human_review_notes ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const submitReview = async (nextStatus: HumanReviewStatus) => {
    setSaving(true)
    setError(null)
    setMessage(null)
    try {
      const updatedTask = await api.submitHumanReview(task.id, {
        status: nextStatus,
        notes: notes.trim() || null,
      })
      setStatus(updatedTask.validation?.human_review_status ?? nextStatus)
      setNotes(updatedTask.validation?.human_review_notes ?? notes.trim())
      setMessage(`Human review ${HUMAN_REVIEW_STATUS_LABELS[nextStatus].toLowerCase()}.`)
      onUpdated()
    } catch (reviewError) {
      setError(reviewError instanceof Error ? reviewError.message : 'Human review could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section aria-labelledby="human-review-heading" className="flex flex-col gap-3 rounded-lg border border-border bg-muted/20 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 id="human-review-heading" className="text-sm font-semibold">Human visual review</h3>
          <p className="text-xs text-muted-foreground">
            Record an independent assessment. This does not change benchmark ground truth.
          </p>
        </div>
        <span className={cn(
          'rounded-full border px-2.5 py-1 text-xs font-medium transition-colors duration-200',
          status === 'approved' && 'border-success/30 bg-success/10 text-success',
          status === 'flagged' && 'border-warning/30 bg-warning/10 text-warning',
          status === 'unreviewed' && 'border-border bg-background text-muted-foreground',
        )}>
          {HUMAN_REVIEW_STATUS_LABELS[status]}
        </span>
      </div>
      <Textarea
        value={notes}
        onChange={(event) => setNotes(event.target.value)}
        disabled={saving}
        rows={2}
        maxLength={2000}
        aria-label="Human review notes"
        placeholder="Optional notes about visual quality, objects, or evidence."
      />
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" onClick={() => void submitReview('approved')} disabled={saving}>
          {saving ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <Check aria-hidden className="size-4" />}
          Approve review
        </Button>
        <Button type="button" variant="outline" size="sm" onClick={() => void submitReview('flagged')} disabled={saving}>
          <Flag aria-hidden className="size-4" />
          Flag an issue
        </Button>
        {status !== 'unreviewed' && (
          <Button type="button" variant="ghost" size="sm" onClick={() => void submitReview('unreviewed')} disabled={saving}>
            <RotateCcw aria-hidden className="size-4" />
            Clear review
          </Button>
        )}
      </div>
      {message && <p role="status" className="text-xs text-success">{message}</p>}
      {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
    </section>
  )
}

function StaticCheck({ ok }: { ok: boolean }) {
  return ok ? (
    <span className="flex items-center gap-1.5 text-xs text-success">
      <CircleCheck aria-hidden className="size-4" />
      Passed
    </span>
  ) : (
    <span className="flex items-center gap-1.5 text-xs text-destructive">
      <CircleX aria-hidden className="size-4" />
      Failed
    </span>
  )
}
