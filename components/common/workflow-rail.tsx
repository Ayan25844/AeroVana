import { WORKFLOW_STEPS } from '@/lib/config'
import { cn } from '@/lib/utils'

interface WorkflowRailProps {
  /** Zero-based index of the step the current page operates on. */
  activeIndex?: number
}

export function WorkflowRail({ activeIndex }: WorkflowRailProps) {
  return (
    <nav aria-label="AeroVana workflow" className="mb-8">
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-7">
        {WORKFLOW_STEPS.map((step, index) => {
          const active = index === activeIndex
          return (
            <li
              key={step}
              aria-current={active ? 'step' : undefined}
              className={cn(
                'flex flex-col gap-1.5 rounded-md border px-3 py-2.5',
                active ? 'border-primary/50 bg-primary/10' : 'border-border bg-card/60',
              )}
            >
              <span className={cn('font-mono text-[11px] tracking-wider', active ? 'text-primary' : 'text-muted-foreground')}>
                {String(index + 1).padStart(2, '0')}
              </span>
              <span className={cn('text-xs leading-snug font-medium', active ? 'text-foreground' : 'text-foreground/75')}>
                {step}
              </span>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
