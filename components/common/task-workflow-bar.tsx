'use client'

import Link from 'next/link'
import { BarChart3, CheckCircle2, ClipboardCheck, Play, Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'

export type ConnectedWorkflowStep = 'generate' | 'annotate' | 'evaluate' | 'analytics'

interface TaskWorkflowBarProps {
  taskId: string
  activeStep: ConnectedWorkflowStep
  isBenchmarkReady?: boolean
  hasEvaluations?: boolean
}

export function TaskWorkflowBar({
  taskId,
  activeStep,
  isBenchmarkReady = false,
  hasEvaluations = false,
}: TaskWorkflowBarProps) {
  const encodedId = encodeURIComponent(taskId)
  const steps: {
    key: ConnectedWorkflowStep
    label: string
    href: string
    Icon: typeof Sparkles
    enabled: boolean
    done: boolean
  }[] = [
    {
      key: 'generate',
      label: '1. Generate Scene',
      href: '/generate',
      Icon: Sparkles,
      enabled: true,
      done: activeStep !== 'generate',
    },
    {
      key: 'annotate',
      label: '2. Annotate & Verify',
      href: `/tasks/${encodedId}`,
      Icon: ClipboardCheck,
      enabled: true,
      done: isBenchmarkReady || activeStep === 'evaluate' || activeStep === 'analytics',
    },
    {
      key: 'evaluate',
      label: '3. Evaluate Models',
      href: `/evaluate?taskId=${encodedId}`,
      Icon: Play,
      enabled: isBenchmarkReady || activeStep === 'evaluate' || activeStep === 'analytics',
      done: hasEvaluations || activeStep === 'analytics',
    },
    {
      key: 'analytics',
      label: '4. Task Analytics',
      href: `/tasks/${encodedId}/analytics`,
      Icon: BarChart3,
      enabled: isBenchmarkReady || hasEvaluations || activeStep === 'analytics',
      done: false,
    },
  ]

  return (
    <nav
      aria-label="Connected task workflow"
      className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-1 font-mono text-xs text-muted-foreground">
          Task <span className="text-foreground">{taskId}</span>
        </span>
        {steps.map(({ key, label, href, Icon, enabled, done }) => {
          const isActive = key === activeStep
          const content = (
            <span
              className={cn(
                'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors',
                isActive
                  ? 'border-primary bg-primary/10 text-primary'
                  : done
                    ? 'border-success/30 bg-success/5 text-success hover:bg-success/10'
                    : enabled
                      ? 'border-border text-foreground hover:bg-muted'
                      : 'cursor-not-allowed border-border/60 text-muted-foreground/60',
              )}
            >
              {done && !isActive ? (
                <CheckCircle2 aria-hidden className="size-3.5" />
              ) : (
                <Icon aria-hidden className="size-3.5" />
              )}
              {label}
            </span>
          )
          if (!enabled || isActive) {
            return <span key={key}>{content}</span>
          }
          return (
            <Link key={key} href={href}>
              {content}
            </Link>
          )
        })}
      </div>
    </nav>
  )
}
