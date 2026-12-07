import Link from 'next/link'
import { ArrowUpRight, ChartNoAxesColumnIncreasing, LibraryBig, Sparkles, Telescope } from 'lucide-react'
import { cn } from '@/lib/utils'

const FEATURES = [
  {
    href: '/generate',
    title: 'Create a scene',
    description: 'Build a new visual task',
    icon: Sparkles,
    category: 'Scene studio',
    tone: 'from-violet-500/15 text-violet-700 ring-violet-500/20',
  },
  {
    href: '/tasks',
    title: 'Task library',
    description: 'Browse your scene collection',
    icon: LibraryBig,
    category: 'Your collection',
    tone: 'from-cyan-500/15 text-cyan-700 ring-cyan-500/20',
  },
  {
    href: '/evaluate',
    title: 'Evaluate models',
    description: 'Run a vision benchmark',
    icon: Telescope,
    category: 'Model lab',
    tone: 'from-emerald-500/15 text-emerald-700 ring-emerald-500/20',
  },
  {
    href: '/analytics',
    title: 'Explore analytics',
    description: 'Compare model performance',
    icon: ChartNoAxesColumnIncreasing,
    category: 'Insights',
    tone: 'from-amber-500/15 text-amber-800 ring-amber-500/20',
  },
] as const

export function FeatureDashboard() {
  return (
    <section aria-labelledby="feature-dashboard-heading" className="mb-8">
      <div className="mb-4 flex items-end justify-between gap-3">
        <div>
          <h2 id="feature-dashboard-heading" className="text-sm font-semibold tracking-[0.14em] text-muted-foreground uppercase">
            Explore your workspace
          </h2>
          <p className="mt-1 text-sm text-muted-foreground sm:text-base">Jump into a feature and keep your work moving.</p>
        </div>
        <span className="hidden rounded-full border border-border bg-white/70 px-3 py-1 text-xs font-medium text-muted-foreground shadow-sm sm:inline-flex">
          4 tools · one workspace
        </span>
      </div>
      <div className="-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-2">
        {FEATURES.map(({ href, title, description, icon: Icon, category, tone }) => (
          <Link
            key={href}
            href={href}
            className="group relative flex min-w-[240px] flex-1 snap-start items-center gap-3 overflow-hidden rounded-2xl border border-border bg-card/85 p-4 shadow-sm shadow-amber-950/5 backdrop-blur-lg transition duration-200 hover:-translate-y-1 hover:border-primary/30 hover:bg-white hover:shadow-xl hover:shadow-amber-950/10 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring motion-reduce:transform-none motion-reduce:transition-none"
          >
            <span aria-hidden className="absolute inset-x-4 top-0 h-px bg-gradient-to-r from-transparent via-primary/30 to-transparent opacity-0 transition-opacity group-hover:opacity-100" />
            <span className={cn('flex size-12 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br to-transparent ring-1 transition-transform duration-200 group-hover:scale-110', tone)}>
              <Icon aria-hidden className="size-5" />
            </span>
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="text-xs font-semibold tracking-[0.12em] text-muted-foreground uppercase">{category}</span>
              <span className="truncate text-base font-semibold text-foreground">{title}</span>
              <span className="truncate text-sm text-muted-foreground">{description}</span>
              <span className="mt-1 inline-flex items-center gap-1 text-sm font-semibold text-primary">
                Open workspace
                <ArrowUpRight aria-hidden className="size-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 motion-reduce:transition-none" />
              </span>
            </span>
          </Link>
        ))}
      </div>
    </section>
  )
}
