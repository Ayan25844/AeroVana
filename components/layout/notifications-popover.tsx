'use client'

import { Bell, CircleAlert, CircleCheck, Clock, WifiOff } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { useBackendHealth } from '@/lib/api/use-backend'
import { PIPELINE_COMPONENT_LABELS, PIPELINE_STATUS_LABELS } from '@/lib/labels'
import { cn } from '@/lib/utils'
import type { PipelineStatus } from '@/lib/types'

interface NotificationItem {
  id: string
  tone: 'ok' | 'pending' | 'error'
  title: string
  detail: string
}

const TONE_ICON = {
  ok: { Icon: CircleCheck, className: 'text-success' },
  pending: { Icon: Clock, className: 'text-warning' },
  error: { Icon: CircleAlert, className: 'text-destructive' },
} as const

function pipelineTone(status: PipelineStatus): NotificationItem['tone'] {
  if (status === 'operational') return 'ok'
  if (status === 'not_configured' || status === 'degraded') return 'pending'
  return 'error'
}

export function NotificationsPopover() {
  const { state, health } = useBackendHealth()

  const items: NotificationItem[] = []
  if (state === 'offline') {
    items.push({
      id: 'offline',
      tone: 'error',
      title: 'Backend unreachable',
      detail: 'Pages show clearly labelled DEMO data until the API responds.',
    })
  }
  for (const entry of health?.pipeline ?? []) {
    if (entry.status === 'operational') continue
    items.push({
      id: entry.component,
      tone: pipelineTone(entry.status),
      title: `${PIPELINE_COMPONENT_LABELS[entry.component]}: ${PIPELINE_STATUS_LABELS[entry.status]}`,
      detail: entry.message ?? 'No additional details reported by the backend.',
    })
  }
  if (state === 'online' && items.length === 0) {
    items.push({
      id: 'all-clear',
      tone: 'ok',
      title: 'All pipeline components operational',
      detail: 'No action needed.',
    })
  }

  const count = items.filter((item) => item.tone !== 'ok').length

  return (
    <Popover>
      <PopoverTrigger
        type="button"
        aria-label={`Notifications${count ? `, ${count} need attention` : ''}`}
        className={cn(buttonVariants({ variant: 'ghost', size: 'icon' }), 'relative')}
      >
        <Bell aria-hidden className="size-4" />
        {count > 0 && (
          <span aria-hidden className="absolute top-1.5 right-1.5 size-2 rounded-full bg-warning ring-2 ring-background" />
        )}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 border-border bg-popover p-0">
        <div className="border-b border-border px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <p className="text-xs text-muted-foreground">System and pipeline status</p>
        </div>
        <ul className="max-h-80 divide-y divide-border overflow-y-auto">
          {items.map((item) => {
            const { Icon, className } = TONE_ICON[item.tone]
            return (
              <li key={item.id} className="flex gap-3 px-4 py-3">
                <Icon aria-hidden className={cn('mt-0.5 size-4 shrink-0', className)} />
                <div className="min-w-0">
                  <p className="text-sm font-medium">{item.title}</p>
                  <p className="text-xs text-muted-foreground">{item.detail}</p>
                </div>
              </li>
            )
          })}
          {state === 'checking' && (
            <li className="flex items-center gap-3 px-4 py-3 text-xs text-muted-foreground">
              <WifiOff aria-hidden className="size-4" />
              Checking backend status…
            </li>
          )}
        </ul>
      </PopoverContent>
    </Popover>
  )
}
