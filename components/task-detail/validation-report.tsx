'use client'

import { useState } from 'react'
import { CircleAlert, CircleCheck, CircleDashed, CircleX, Loader2, RefreshCw } from 'lucide-react'
import { DemoBadge, EmptyState, ValidationBadge } from '@/components/common/page-primitives'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api } from '@/lib/api/client'
import { useBackendHealth } from '@/lib/api/use-backend'
import { revalidateDemoTask } from '@/lib/demo'
import { formatDateTime } from '@/lib/format'
import { VALIDATION_LABELS } from '@/lib/labels'
import type { ValidationStatus, VisualTask } from '@/lib/types'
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
      </CardContent>
    </Card>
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
