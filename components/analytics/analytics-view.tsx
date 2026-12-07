'use client'

import { useEffect, useState } from 'react'
import { ChartColumn, Download, Droplets, ListFilter, Braces } from 'lucide-react'
import { DemoBanner, DemoBadge, EmptyState, ErrorState, KpiCard, LoadingPanel, PageIntro } from '@/components/common/page-primitives'
import { MetricBarChart, type MetricDatum } from '@/components/analytics/metric-bar-chart'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api/client'
import { useBackendHealth, useModelProviders, useAnalyticsSummary, type DataSource } from '@/lib/api/use-backend'
import { formatInteger, formatPercent } from '@/lib/format'
import { ERROR_CATEGORY_LABELS } from '@/lib/labels'
import type { AccuracyBucket, AnalyticsFilters, AnalyticsSummary, CountBucket, DivisionComparisonReport } from '@/lib/types'

const percentValue = (formatted: number | null) => (formatted === null ? null : formatted)
const toAccuracyData = (buckets: AccuracyBucket[]): MetricDatum[] =>
  buckets.map((bucket) => ({ key: bucket.key, label: bucket.label, value: percentValue(bucket.accuracy) }))
const toCountData = (buckets: CountBucket[]): MetricDatum[] =>
  buckets.map((bucket) => ({ key: bucket.key, label: bucket.label, value: bucket.count }))

export function AnalyticsView() {
  const { source } = useBackendHealth()
  const { models } = useModelProviders()
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [modelId, setModelId] = useState('all')

  const filters: AnalyticsFilters = {
    from: from || null,
    to: to || null,
    model_id: modelId === 'all' ? null : modelId,
  }
  const { data, error, isLoading, mutate } = useAnalyticsSummary(filters)
  const [divisionReport, setDivisionReport] = useState<DivisionComparisonReport | null>(null)
  const [divisionReportError, setDivisionReportError] = useState<string | null>(null)
  const [divisionReportLoading, setDivisionReportLoading] = useState(false)
  const [divisionReportRetry, setDivisionReportRetry] = useState(0)

  useEffect(() => {
    let active = true
    if (source !== 'live') {
      setDivisionReport(null)
      setDivisionReportError(null)
      setDivisionReportLoading(false)
      return () => {
        active = false
      }
    }

    setDivisionReportLoading(true)
    setDivisionReportError(null)
    void api
      .divisionComparison()
      .then((report) => {
        if (active) setDivisionReport(report)
      })
      .catch((requestError: unknown) => {
        if (!active) return
        setDivisionReport(null)
        setDivisionReportError(
          requestError instanceof Error ? requestError.message : 'Could not load the division comparison report.',
        )
      })
      .finally(() => {
        if (active) setDivisionReportLoading(false)
      })

    return () => {
      active = false
    }
  }, [source, divisionReportRetry])

  return (
    <>
      <PageIntro
        source={source}
        description="Accuracy and error patterns across every stored evaluation. Filter by date range or model."
      />
      <DemoBanner source={source} />

      <section aria-label="Analytics filters" className="mb-6 grid grid-cols-1 gap-4 rounded-lg border border-border bg-card p-4 md:grid-cols-4">
        <div className="flex flex-col gap-2">
          <Label htmlFor="analytics-from" className="text-xs text-muted-foreground">
            From
          </Label>
          <Input id="analytics-from" type="date" value={from} max={to || undefined} onChange={(event) => setFrom(event.target.value)} />
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="analytics-to" className="text-xs text-muted-foreground">
            To
          </Label>
          <Input id="analytics-to" type="date" value={to} min={from || undefined} onChange={(event) => setTo(event.target.value)} />
        </div>
        <div className="flex flex-col gap-2 md:col-span-2">
          <Label htmlFor="analytics-model" className="text-xs text-muted-foreground">
            Model
          </Label>
          <Select value={modelId} onValueChange={(next) => setModelId(next ?? 'all')}>
            <SelectTrigger id="analytics-model" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All models</SelectItem>
              {models.map((model) => (
                <SelectItem key={model.model_id} value={model.model_id}>
                  {model.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground md:col-span-4">
          <ListFilter aria-hidden className="size-3.5" />
          {from || to || modelId !== 'all' ? 'Filters applied to every chart below.' : 'No filters applied.'}
          {source === 'demo' && <DemoBadge />}
        </div>
      </section>

      {error && <ErrorState title="Analytics could not be loaded" message={error.message} onRetry={() => void mutate()} />}

      {!error && isLoading && <LoadingPanel rows={10} />}

      {!error && !isLoading && data && data.totals.evaluation_runs === 0 && (
        <EmptyState
          title="No evaluation results yet"
          description="Run an evaluation to populate accuracy, capability and error analytics."
        />
      )}

      {!error && !isLoading && data && data.totals.evaluation_runs > 0 && (
        <AnalyticsContent
          summary={data}
          divisionReport={divisionReport}
          divisionReportError={divisionReportError}
          divisionReportLoading={divisionReportLoading}
          onRetryDivisionReport={() => setDivisionReportRetry((count) => count + 1)}
          source={source}
        />
      )}
    </>
  )
}

function AnalyticsContent({
  summary,
  divisionReport,
  divisionReportError,
  divisionReportLoading,
  onRetryDivisionReport,
  source,
}: {
  summary: AnalyticsSummary
  divisionReport: DivisionComparisonReport | null
  divisionReportError: string | null
  divisionReportLoading: boolean
  onRetryDivisionReport: () => void
  source: DataSource
}) {
  const { totals } = summary

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <KpiCard label="Overall accuracy" value={formatPercent(totals.overall_accuracy)} icon={<ChartColumn className="size-4" />} />
        <KpiCard label="Evaluation runs" value={formatInteger(totals.evaluation_runs)} icon={<Braces className="size-4" />} />
        <KpiCard label="Tasks" value={formatInteger(totals.tasks)} icon={<Droplets className="size-4" />} />
        <KpiCard label="Validated tasks" value={formatInteger(totals.validated_tasks)} icon={<ChartColumn className="size-4" />} />
      </div>

      <Card className="border-border bg-card">
        <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="text-base">Three-division benchmark comparison</CardTitle>
            <CardDescription>
              {source === 'demo'
                ? 'Demo mode active — connect the live backend to compare stored Normal, Moderate, and Difficult evaluations.'
                : divisionReport?.strongest_difficult_model_name
                  ? `Strongest in Difficult division: ${divisionReport.strongest_difficult_model_name}`
                  : 'Comparison across Normal, Moderate, and Difficult divisions.'}
            </CardDescription>
          </div>
          {source === 'live' && (
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" render={<a href={api.divisionReportCsvUrl()} download />}>
                <Download aria-hidden className="size-3.5" />
                CSV
              </Button>
              <Button variant="outline" size="sm" render={<a href={api.divisionReportPdfUrl()} download />}>
                <Download aria-hidden className="size-3.5" />
                PDF
              </Button>
            </div>
          )}
        </CardHeader>
        <CardContent>
          {divisionReportError ? (
            <ErrorState
              title="Division comparison could not be loaded"
              message={divisionReportError}
              onRetry={onRetryDivisionReport}
            />
          ) : divisionReportLoading ? (
            <LoadingPanel rows={3} />
          ) : divisionReport && divisionReport.rows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-muted-foreground">
                    <th className="py-2 pr-3 font-medium">Rank</th>
                    <th className="py-2 pr-3 font-medium">Model</th>
                    <th className="py-2 pr-3 font-medium">Normal</th>
                    <th className="py-2 pr-3 font-medium">Moderate</th>
                    <th className="py-2 pr-3 font-medium">Difficult</th>
                    <th className="py-2 pr-3 font-medium">Overall</th>
                    <th className="py-2 pr-3 font-medium">Detection</th>
                    <th className="py-2 pr-3 font-medium">Counting</th>
                    <th className="py-2 pr-3 font-medium">Localization</th>
                    <th className="py-2 pr-3 font-medium">Occlusion</th>
                    <th className="py-2 pr-3 font-medium">Degradation</th>
                    <th className="py-2 font-medium">Samples</th>
                  </tr>
                </thead>
                <tbody>
                  {divisionReport.rows.map((row) => (
                    <tr key={row.model_id} className="border-b border-border/60 last:border-0">
                      <td className="py-2 pr-3 font-mono">#{row.rank ?? '—'}</td>
                      <td className="py-2 pr-3 font-medium">{row.model_name}</td>
                      <td className="py-2 pr-3">{formatPercent(row.normal_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.moderate_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.difficult_accuracy)}</td>
                      <td className="py-2 pr-3 font-semibold">{formatPercent(row.overall_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.detection_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.counting_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.localization_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.occlusion_accuracy)}</td>
                      <td className="py-2 pr-3">{formatPercent(row.performance_degradation)}</td>
                      <td className="py-2 font-mono">{row.sample_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              {source === 'demo'
                ? 'Live three-division table is only populated from real backend evaluations.'
                : 'No scored evaluations found yet. Run an evaluation or submit manual responses to populate the three-division table.'}
            </p>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartCard title="Accuracy by visual capability">
          <MetricBarChart data={toAccuracyData(summary.accuracy_by_capability)} formatValue={(v) => formatPercent(v, 0)} domain={[0, 1]} ariaLabel="Accuracy by visual capability" />
        </ChartCard>
        <ChartCard title="Accuracy by difficulty">
          <MetricBarChart data={toAccuracyData(summary.accuracy_by_difficulty)} formatValue={(v) => formatPercent(v, 0)} domain={[0, 1]} ariaLabel="Accuracy by difficulty" />
        </ChartCard>
        <ChartCard title="Accuracy by scene environment">
          <MetricBarChart data={toAccuracyData(summary.accuracy_by_environment)} formatValue={(v) => formatPercent(v, 0)} domain={[0, 1]} ariaLabel="Accuracy by scene environment" />
        </ChartCard>
        <ChartCard title="Model-to-model comparison">
          <MetricBarChart
            data={summary.model_comparison.map((model) => ({ key: model.model_id, label: model.model_name, value: model.accuracy }))}
            formatValue={(v) => formatPercent(v, 0)}
            domain={[0, 1]}
            ariaLabel="Model-to-model accuracy comparison"
          />
        </ChartCard>
        <ChartCard title="Common error categories">
          <MetricBarChart
            data={summary.error_categories.map((item) => ({ key: item.category, label: ERROR_CATEGORY_LABELS[item.category], value: item.count }))}
            formatValue={(v) => formatInteger(v)}
            ariaLabel="Common error categories"
          />
        </ChartCard>
        <ChartCard title="Performance distribution">
          <MetricBarChart
            data={summary.performance_distribution.map((bucket) => ({ key: bucket.range, label: bucket.range, value: bucket.count }))}
            formatValue={(v) => formatInteger(v)}
            ariaLabel="Performance distribution of execution times"
          />
        </ChartCard>
        <ChartCard title="Tasks by visual capability" className="xl:col-span-2">
          <MetricBarChart data={toCountData(summary.capability_distribution)} formatValue={(v) => formatInteger(v)} ariaLabel="Task distribution by visual capability" />
        </ChartCard>
      </div>
    </div>
  )
}

function ChartCard({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <Card className={`border-border bg-card ${className ?? ''}`}>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription className="sr-only">{title} chart</CardDescription>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}
