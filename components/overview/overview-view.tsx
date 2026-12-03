'use client'

import Link from 'next/link'
import { CircleCheck, Crosshair, Gauge, Sparkles } from 'lucide-react'
import { RecentActivityTable } from '@/components/overview/recent-activity-table'
import { PipelineStatusPanel } from '@/components/overview/pipeline-status-panel'
import { MetricBarChart } from '@/components/analytics/metric-bar-chart'
import { DemoBanner, EmptyState, ErrorState, KpiCard, LoadingPanel, PageIntro } from '@/components/common/page-primitives'
import { WorkflowRail } from '@/components/common/workflow-rail'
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
      <PageIntro
        source={source}
        description="Executive view of generated synthetic flood-rescue tasks, their validation outcomes and benchmark results for the configured vision models."
        actions={
          <Button render={<Link href="/generate" />}>
              <Sparkles aria-hidden className="size-4" />
              Generate visual task
            </Button>
        }
      />
      <DemoBanner source={source} />

      <WorkflowRail />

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
          />
          <KpiCard
            label="Validated tasks"
            value={formatInteger(data?.totals.validated_tasks ?? 0)}
            hint="Passed every validation check"
            icon={<CircleCheck aria-hidden className="size-4" />}
            loading={isLoading}
          />
          <KpiCard
            label="Evaluation runs"
            value={formatInteger(data?.totals.evaluation_runs ?? 0)}
            hint="Completed model evaluations"
            icon={<Crosshair aria-hidden className="size-4" />}
            loading={isLoading}
          />
          <KpiCard
            label="Model accuracy"
            value={formatPercent(data?.totals.overall_accuracy ?? null)}
            hint={hasEvaluations ? 'Share of scored answers that match reference' : 'No scored evaluations yet'}
            icon={<Gauge aria-hidden className="size-4" />}
            loading={isLoading}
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
