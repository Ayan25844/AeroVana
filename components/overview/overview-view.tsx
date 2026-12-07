'use client'

import Link from 'next/link'
import { CircleCheck, Crosshair, Gauge, Sparkles } from 'lucide-react'
import { RecentActivityTable } from '@/components/overview/recent-activity-table'
import { PipelineStatusPanel } from '@/components/overview/pipeline-status-panel'
import { FeatureDashboard } from '@/components/overview/feature-dashboard'
import { MetricBarChart } from '@/components/analytics/metric-bar-chart'
import { DemoBanner, EmptyState, ErrorState, KpiCard, LoadingPanel } from '@/components/common/page-primitives'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { useAnalyticsSummary, useBackendHealth } from '@/lib/api/use-backend'
import { CAPABILITY_LABELS, DIFFICULTY_LABELS } from '@/lib/labels'
import { formatInteger, formatPercent } from '@/lib/format'
import type { AnalyticsFilters } from '@/lib/types'

const UNFILTERED: AnalyticsFilters = { from: null, to: null, model_id: null }

export function OverviewView() {
  const { health } = useBackendHealth()
  const analytics = useAnalyticsSummary(UNFILTERED)
  const { data, error, isLoading, source, mutate } = analytics

  const capabilityData = data?.capability_distribution.map((item) => ({
    key: item.key,
    label: item.label,
    value: item.count,
  })) ?? []

  const modelData = data?.model_comparison.map((item) => ({
    key: item.model_id,
    label: item.model_name,
    value: item.accuracy,
  })) ?? []

  const hasTasks = (data?.totals.tasks ?? 0) > 0
  const hasEvaluations = (data?.totals.evaluation_runs ?? 0) > 0

  return (
    <>
      <section
        aria-labelledby="overview-hero-title"
        className="relative isolate mb-6 overflow-hidden rounded-[2rem] border border-amber-200/80 bg-gradient-to-br from-white/95 via-amber-50/90 to-orange-50/75 p-6 shadow-[0_24px_70px_-48px_rgba(132,91,21,0.32)] backdrop-blur-2xl sm:p-8 lg:p-10"
      >
        <div aria-hidden className="pointer-events-none absolute -top-24 -right-16 -z-10 size-72 rounded-full bg-amber-300/30 blur-3xl" />
        <div aria-hidden className="pointer-events-none absolute -right-12 -bottom-36 -z-10 size-80 rounded-full bg-rose-300/20 blur-3xl" />
        <div className="flex flex-col gap-7 md:flex-row md:items-end md:justify-between">
          <div className="max-w-3xl">
            <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-amber-200 bg-white/75 px-3 py-1.5 text-xs font-semibold tracking-[0.14em] text-amber-800 uppercase shadow-sm backdrop-blur-xl">
              <Sparkles aria-hidden className="size-3.5" />
              Aerial intelligence · Visual benchmarking
            </p>
            <h2 id="overview-hero-title" className="text-3xl leading-tight font-semibold tracking-[-0.04em] text-slate-950 sm:text-4xl lg:text-5xl">
              Make every aerial scene
              <span className="text-amber-700"> measurable.</span>
            </h2>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
              Generate flood-rescue scenes, verify ground truth, and see how vision models perform—all in one clear workflow.
            </p>
          </div>
          <Button
            render={<Link href="/generate" />}
            className="group h-10 shrink-0 rounded-xl bg-violet-700/90 px-5 font-semibold text-white shadow-lg shadow-violet-700/20 ring-1 ring-white/35 backdrop-blur-xl transition duration-200 hover:-translate-y-0.5 hover:bg-violet-800 hover:shadow-xl focus-visible:ring-violet-600 motion-reduce:transform-none"
          >
            <Sparkles aria-hidden className="size-4 transition-transform group-hover:rotate-12 group-hover:scale-110 motion-reduce:transition-none" />
            Generate visual task
          </Button>
        </div>
      </section>
      <DemoBanner source={source} />

      <FeatureDashboard />

      {error && (
        <ErrorState
          className="mb-6"
          title="Overview data could not be loaded"
          message={error.message}
          onRetry={() => void mutate()}
        />
      )}

      <section aria-labelledby="kpi-heading" className="mb-8">
        <h2 id="kpi-heading" className="sr-only">
          Key metrics
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            label="Visual tasks generated"
            value={formatInteger(data?.totals.tasks ?? 0)}
            hint="Single-scene tasks in the library"
            icon={<Sparkles aria-hidden className="size-4" />}
            loading={isLoading}
            tone="violet"
          />
          <KpiCard
            label="Validated tasks"
            value={formatInteger(data?.totals.validated_tasks ?? 0)}
            hint="Passed every validation check"
            icon={<CircleCheck aria-hidden className="size-4" />}
            loading={isLoading}
            tone="mint"
          />
          <KpiCard
            label="Evaluation runs"
            value={formatInteger(data?.totals.evaluation_runs ?? 0)}
            hint="Completed model evaluations"
            icon={<Crosshair aria-hidden className="size-4" />}
            loading={isLoading}
            tone="cyan"
          />
          <KpiCard
            label="Model accuracy"
            value={formatPercent(data?.totals.overall_accuracy ?? null)}
            hint={hasEvaluations ? 'Share of scored answers that match reference' : 'No scored evaluations yet'}
            icon={<Gauge aria-hidden className="size-4" />}
            loading={isLoading}
            tone="amber"
          />
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="border-border bg-card xl:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">Recent activity</CardTitle>
            <CardDescription>Latest generated tasks and their validation status</CardDescription>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <LoadingPanel rows={5} />
            ) : hasTasks ? (
              <RecentActivityTable tasks={data?.recent_tasks ?? []} />
            ) : (
              <EmptyState
                title="No visual tasks yet"
                description="Generate a single synthetic scene to start building the task library."
                action={
                  <Button variant="outline" size="sm" render={<Link href="/generate" />}>Generate visual task</Button>
                }
              />
            )}
          </CardContent>
        </Card>

        <PipelineStatusPanel entries={health?.pipeline ?? null} source={source} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="border-border bg-card">
          <CardHeader>
            <CardTitle className="text-base">Visual capabilities</CardTitle>
            <CardDescription>Distribution of generated tasks across tested capabilities</CardDescription>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <LoadingPanel rows={5} />
            ) : hasTasks ? (
              <MetricBarChart
                data={capabilityData}
                formatValue={(value) => `${Math.round(value)} tasks`}
                ariaLabel="Task count by visual capability"
              />
            ) : (
              <EmptyState title="No capability data" description="Capability distribution appears once tasks exist." />
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader>
            <CardTitle className="text-base">Model performance</CardTitle>
            <CardDescription>
              Accuracy against reference answers for each configured multimodal model
            </CardDescription>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <LoadingPanel rows={4} />
            ) : hasEvaluations ? (
              <MetricBarChart
                data={modelData}
                formatValue={(value) => formatPercent(value, 0)}
                domain={[0, 1]}
                ariaLabel="Accuracy by model against reference answers"
              />
            ) : (
              <EmptyState
                title="No evaluation results yet"
                description="Run a model evaluation on a validated task to see comparative accuracy here."
                action={
                  <Button variant="outline" size="sm" render={<Link href="/evaluate" />}>Evaluate models</Button>
                }
              />
            )}
          </CardContent>
        </Card>
      </div>

      <p className="mt-6 text-xs text-muted-foreground">
        Difficulty levels tracked: {Object.values(DIFFICULTY_LABELS).join(', ')}. Capabilities tracked:{' '}
        {Object.values(CAPABILITY_LABELS).join(', ')}.
      </p>
    </>
  )
}
