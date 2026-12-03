import Link from 'next/link'
import { ValidationBadge, TaskStatusBadge } from '@/components/common/page-primitives'
import { SceneImage } from '@/components/common/scene-image'
import { Card, CardContent } from '@/components/ui/card'
import { CAPABILITY_LABELS, DIFFICULTY_LABELS, ENVIRONMENT_LABELS, FLOOD_SEVERITY_LABELS } from '@/lib/labels'
import { formatDate } from '@/lib/format'
import type { TaskSummary } from '@/lib/types'

export function TaskCard({ task }: { task: TaskSummary }) {
  const href = `/tasks/${encodeURIComponent(task.id)}`

  return (
    <Card className="h-full overflow-hidden border-border bg-card transition-colors hover:border-primary/50 focus-within:border-primary/50">
      <Link
        href={href}
        aria-label={`Open task ${task.id}, ${ENVIRONMENT_LABELS[task.environment]}, ${FLOOD_SEVERITY_LABELS[task.flood_severity]} flood`}
        className="flex h-full flex-col outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <SceneImage
          src={task.thumbnail_url}
          alt=""
          missingLabel="No thumbnail"
          className="aspect-[16/10] w-full border-b border-border"
        />
        <CardContent className="flex flex-1 flex-col gap-3 p-4">
          <div className="flex items-start justify-between gap-2">
            <span className="font-mono text-sm font-medium text-primary">{task.id}</span>
            <ValidationBadge status={task.validation_status} />
          </div>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <Field label="Environment" value={ENVIRONMENT_LABELS[task.environment]} />
            <Field label="Flood severity" value={FLOOD_SEVERITY_LABELS[task.flood_severity]} />
            <Field label="Capability" value={CAPABILITY_LABELS[task.capability]} />
            <Field label="Difficulty" value={DIFFICULTY_LABELS[task.difficulty]} />
            <Field label="Questions" value={String(task.question_count)} />
            <Field label="Generated" value={formatDate(task.created_at)} />
          </dl>
          <div className="mt-auto flex items-center justify-between border-t border-border pt-3">
            <TaskStatusBadge status={task.status} />
            <span className="text-xs text-primary">View task</span>
          </div>
        </CardContent>
      </Link>
    </Card>
  )
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-[11px] tracking-wide text-muted-foreground uppercase">{label}</dt>
      <dd className="truncate text-foreground">{value}</dd>
    </div>
  )
}
