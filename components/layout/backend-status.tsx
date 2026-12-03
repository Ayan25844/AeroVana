'use client'

import { RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useBackendHealth } from '@/lib/api/use-backend'
import { API_BASE_URL } from '@/lib/config'
import { cn } from '@/lib/utils'

interface BackendStatusProps {
  variant?: 'sidebar' | 'header'
}

export function BackendStatus({ variant = 'header' }: BackendStatusProps) {
  const { state, health, refresh } = useBackendHealth()

  const presentation =
    state === 'online' && health?.status === 'degraded'
      ? { label: 'Degraded', dot: 'bg-warning', text: 'text-warning' }
      : state === 'online'
        ? { label: 'Backend connected', dot: 'bg-success', text: 'text-success' }
        : state === 'checking'
          ? { label: 'Checking backend', dot: 'bg-muted-foreground animate-pulse', text: 'text-muted-foreground' }
          : { label: 'Offline · demo data', dot: 'bg-destructive', text: 'text-destructive' }

  if (variant === 'sidebar') {
    return (
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium uppercase tracking-wider">Backend</span>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={refresh}
            aria-label="Re-check backend connection"
            title="Re-check backend connection"
            className="text-muted-foreground hover:text-foreground"
          >
            <RefreshCw aria-hidden className="size-3.5" />
          </Button>
        </div>
        <div className="flex items-center gap-2" role="status" aria-live="polite">
          <span aria-hidden className={cn('size-2 shrink-0 rounded-full', presentation.dot)} />
          <span className={cn('font-medium', presentation.text)}>{presentation.label}</span>
        </div>
        <p className="truncate font-mono text-[11px] text-muted-foreground" title={API_BASE_URL}>
          {API_BASE_URL}
        </p>
      </div>
    )
  }

  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={refresh}
      title={`${presentation.label} · ${API_BASE_URL}`}
      className="h-8 gap-2 border-border bg-card px-3 text-xs font-medium"
    >
      <span aria-hidden className={cn('size-2 rounded-full', presentation.dot)} />
      <span className={presentation.text}>{presentation.label}</span>
      <span className="sr-only">Re-check backend connection</span>
    </Button>
  )
}
