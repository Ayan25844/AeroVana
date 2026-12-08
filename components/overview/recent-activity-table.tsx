import Link from 'next/link'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { ValidationBadge } from '@/components/common/page-primitives'
import { CAPABILITY_LABELS, ENVIRONMENT_LABELS } from '@/lib/labels'
import { formatDate } from '@/lib/format'
import type { TaskSummary } from '@/lib/types'

export function RecentActivityTable({ tasks }: { tasks: TaskSummary[] }) {
  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow className="border-border hover:bg-transparent">
            <TableHead>Task ID</TableHead>
            <TableHead>Scene type</TableHead>
            <TableHead className="hidden md:table-cell">Capability tested</TableHead>
            <TableHead>Validation</TableHead>
            <TableHead className="text-right">Created</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tasks.map((task) => (
            <TableRow key={task.id} className="border-border">
              <TableCell className="font-mono text-xs">
                <Link
                  href={`/tasks/${encodeURIComponent(task.id)}`}
                  className="rounded-sm text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {task.id}
                </Link>
              </TableCell>
              <TableCell className="text-sm">{ENVIRONMENT_LABELS[task.environment]}</TableCell>
              <TableCell className="hidden text-sm text-muted-foreground md:table-cell">
                {CAPABILITY_LABELS[task.capability]}
              </TableCell>
              <TableCell>
                <ValidationBadge status={task.validation_status} />
              </TableCell>
              <TableCell className="text-right text-xs whitespace-nowrap text-muted-foreground">
                {formatDate(task.created_at)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
