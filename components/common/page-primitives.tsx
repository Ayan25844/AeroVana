import { AlertTriangle, CircleAlert, Inbox } from 'lucide-react'
import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import type { DataSource } from '@/lib/api/use-backend'
import {
  PROVIDER_STATUS_LABELS,
  RUN_STATUS_LABELS,
  TASK_STATUS_LABELS,
  VALIDATION_LABELS,
} from '@/lib/labels'
import type { ProviderStatus, RunStatus, TaskStatus, ValidationStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

interface PageIntroProps {
  description: string
  actions?: ReactNode
  source?: DataSource
}

/** Page-level description, actions and data-source marker. The page title lives in the app header. */
export function PageIntro({ description, actions, source }: PageIntroProps) {
  return (
    <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div className="flex max-w-2xl flex-col gap-2">
        <div className="flex items-center gap-2">
          {source === 'demo' && <DemoBadge />}
        </div>
        <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">{description}</p>
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function DemoBadge() {
  return (
    <Badge
      variant="outline"
      className="border-warning/50 bg-warning/10 font-mono text-[11px] tracking-wider text-warning"
    >
      DEMO DATA
    </Badge>
  )
}

export function DemoBanner({ source }: { source: DataSource }) {
  if (source !== 'demo') return null
  return (
    <div
      role="status"
      className="mb-6 flex items-start gap-3 rounded-lg border border-warning/40 bg-warning/10 px-4 py-3 text-sm"
    >
      <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
      <p className="text-foreground/90">
        <span className="font-semibold text-warning">Demo data.</span> The AeroVana backend is unreachable, so this view
        shows clearly labelled sample content. Demo values are not benchmark results.
      </p>
    </div>
  )
}

const VALIDATION_CLASS: Record<ValidationStatus, string> = {
  passed: 'border-success/40 bg-success/10 text-success',
  warning: 'border-warning/40 bg-warning/10 text-warning',
  pending: 'border-warning/30 bg-transparent text-warning',
  failed: 'border-destructive/40 bg-destructive/10 text-destructive',
}

export function ValidationBadge({ status }: { status: ValidationStatus }) {
  return (
    <Badge variant="outline" className={cn('font-medium', VALIDATION_CLASS[status])}>
      {VALIDATION_LABELS[status]}
    </Badge>
  )
}

const TASK_STATUS_CLASS: Record<TaskStatus, string> = {
  queued: 'border-border text-muted-foreground',
  generating: 'border-primary/40 bg-primary/10 text-primary',
  completed: 'border-border text-foreground/80',
  failed: 'border-destructive/40 bg-destructive/10 text-destructive',
}

export function TaskStatusBadge({ status }: { status: TaskStatus }) {
  return (
    <Badge variant="outline" className={cn('font-medium', TASK_STATUS_CLASS[status])}>
      {TASK_STATUS_LABELS[status]}
    </Badge>
  )
}

const RUN_STATUS_CLASS: Record<RunStatus, string> = {
  queued: 'border-border text-muted-foreground',
  running: 'border-primary/40 bg-primary/10 text-primary',
  completed: 'border-success/40 bg-success/10 text-success',
  partial: 'border-warning/40 bg-warning/10 text-warning',
  failed: 'border-destructive/40 bg-destructive/10 text-destructive',
}

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return (
    <Badge variant="outline" className={cn('font-medium', RUN_STATUS_CLASS[status])}>
      {RUN_STATUS_LABELS[status]}
    </Badge>
  )
}

const PROVIDER_CLASS: Record<ProviderStatus, string> = {
  integration_implemented: 'border-border text-muted-foreground',
  api_key_missing: 'border-warning/40 bg-warning/10 text-warning',
  api_key_configured_unverified: 'border-primary/40 bg-primary/10 text-primary',
  credentials_verified: 'border-primary/50 bg-primary/15 text-primary',
  image_inference_verified: 'border-success/40 bg-success/10 text-success',
  temporarily_unavailable: 'border-destructive/40 bg-destructive/10 text-destructive',
  unsupported_image_input: 'border-destructive/40 bg-destructive/10 text-destructive',
  invalid_configuration: 'border-destructive/40 bg-destructive/10 text-destructive',
  rate_limited: 'border-warning/40 bg-warning/10 text-warning',
  available: 'border-success/40 bg-success/10 text-success',
}

export function ProviderBadge({ status }: { status: ProviderStatus }) {
  return (
    <Badge variant="outline" className={cn('font-medium', PROVIDER_CLASS[status])}>
      {PROVIDER_STATUS_LABELS[status]}
    </Badge>
  )
}

interface EmptyStateProps {
  title: string
  description: string
  icon?: ReactNode
  action?: ReactNode
  className?: string
}

export function EmptyState({ title, description, icon, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-border px-6 py-12 text-center',
        className,
      )}
    >
      <div className="flex size-11 items-center justify-center rounded-full bg-muted text-muted-foreground">
        {icon ?? <Inbox aria-hidden className="size-5" />}
      </div>
      <div className="flex max-w-md flex-col gap-1">
        <p className="text-sm font-semibold text-foreground">{title}</p>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      {action}
    </div>
  )
}

interface ErrorStateProps {
  title?: string
  message: string
  onRetry?: () => void
  className?: string
}

export function ErrorState({ title = 'Something went wrong', message, onRetry, className }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-5 sm:flex-row sm:items-center sm:justify-between',
        className,
      )}
    >
      <div className="flex gap-3">
        <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-destructive" />
        <div className="flex flex-col gap-1">
          <p className="text-sm font-semibold text-foreground">{title}</p>
          <p className="text-sm text-muted-foreground">{message}</p>
        </div>
      </div>
      {onRetry && (
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function LoadingPanel({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <Card className={cn('border-border bg-card', className)} aria-busy="true" aria-label="Loading">
      <CardContent className="flex flex-col gap-3 p-5">
        {Array.from({ length: rows }).map((_, index) => (
          <Skeleton key={index} className="h-5 w-full bg-muted" />
        ))}
      </CardContent>
    </Card>
  )
}

interface KpiCardProps {
  label: string
  value: string
  hint?: string
  icon: ReactNode
  loading?: boolean
  tone?: 'violet' | 'cyan' | 'mint' | 'amber'
}

const KPI_TONE_CLASS: Record<NonNullable<KpiCardProps['tone']>, string> = {
  violet: 'bg-primary/10 text-primary ring-primary/15',
  cyan: 'bg-sky-500/10 text-sky-700 ring-sky-500/15',
  mint: 'bg-emerald-500/10 text-emerald-700 ring-emerald-500/15',
  amber: 'bg-amber-500/10 text-amber-800 ring-amber-500/15',
}

export function KpiCard({ label, value, hint, icon, loading, tone = 'violet' }: KpiCardProps) {
  return (
    <Card className="border-border bg-card shadow-sm shadow-black/20">
      <CardContent className="flex flex-col gap-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{label}</p>
          <div className={cn('flex size-9 items-center justify-center rounded-xl ring-1', KPI_TONE_CLASS[tone])}>{icon}</div>
        </div>
        {loading ? (
          <Skeleton className="h-9 w-24 bg-muted" />
        ) : (
          <p className="font-mono text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
        )}
        <p className="text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  )
}
