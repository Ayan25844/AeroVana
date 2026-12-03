import { CircleAlert, CircleCheck, CircleDashed, CircleMinus } from 'lucide-react'
import { DemoBadge } from '@/components/common/page-primitives'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import type { DataSource } from '@/lib/api/use-backend'
import { PIPELINE_COMPONENT_LABELS, PIPELINE_STATUS_LABELS } from '@/lib/labels'
import { PIPELINE_COMPONENTS, type PipelineComponent, type PipelineStatus, type PipelineStatusEntry } from '@/lib/types'
import { cn } from '@/lib/utils'

const DEMO_PIPELINE: PipelineStatusEntry[] = PIPELINE_COMPONENTS.map((component) => ({
  component,
  status: 'operational',
  last_run_at: null,
  message: null,
}))

const STATUS_ICON: Record<PipelineStatus, { Icon: typeof CircleCheck; className: string }> = {
  operational: { Icon: CircleCheck, className: 'text-success' },
  degraded: { Icon: CircleAlert, className: 'text-warning' },
  not_configured: { Icon: CircleMinus, className: 'text-warning' },
  unavailable: { Icon: CircleAlert, className: 'text-destructive' },
}

interface PipelineStatusPanelProps {
  entries: PipelineStatusEntry[] | null
  source: DataSource
}

export function PipelineStatusPanel({ entries, source }: PipelineStatusPanelProps) {
  const isDemo = source === 'demo' || entries === null
  const rows = isDemo ? DEMO_PIPELINE : entries

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-base">Pipeline status</CardTitle>
          {isDemo && <DemoBadge />}
        </div>
        <CardDescription>
          {isDemo
            ? 'Backend unreachable. Component states shown are demo placeholders.'
            : 'Live status reported by the AeroVana backend'}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-1">
          {(rows as PipelineStatusEntry[]).map((entry, index) => {
            const { Icon, className } = STATUS_ICON[entry.status] ?? {
              Icon: CircleDashed,
              className: 'text-muted-foreground',
            }
            return (
              <li key={entry.component} className="flex items-start gap-3 rounded-md px-2 py-2.5">
                <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <Icon aria-hidden className={cn('mt-0.5 size-4 shrink-0', className)} />
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-medium">{PIPELINE_COMPONENT_LABELS[entry.component as PipelineComponent]}</p>
                    <span className="text-xs whitespace-nowrap text-muted-foreground">
                      {PIPELINE_STATUS_LABELS[entry.status]}
                    </span>
                  </div>
                  {entry.message && <p className="text-xs text-muted-foreground">{entry.message}</p>}
                </div>
              </li>
            )
          })}
        </ol>
      </CardContent>
    </Card>
  )
}
