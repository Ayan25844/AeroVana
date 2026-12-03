'use client'

import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from 'recharts'
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from '@/components/ui/chart'

export interface MetricDatum {
  key: string
  label: string
  value: number | null
}

const CHART_CONFIG = {
  value: { label: 'Value', color: 'var(--primary)' },
} satisfies ChartConfig

interface MetricBarChartProps {
  data: MetricDatum[]
  formatValue: (value: number) => string
  ariaLabel: string
  domain?: [number, number]
}

/** Horizontal bar chart shared by overview, analytics and model comparison views. */
export function MetricBarChart({ data, formatValue, ariaLabel, domain }: MetricBarChartProps) {
  const plotted = data.map((datum) => ({ ...datum, plotted: datum.value ?? 0 }))
  const height = Math.max(200, data.length * 42 + 32)

  return (
    <div role="img" aria-label={ariaLabel} className="w-full">
      <ChartContainer config={CHART_CONFIG} className="w-full" style={{ height }}>
        <BarChart data={plotted} layout="vertical" margin={{ top: 4, right: 32, bottom: 4, left: 4 }}>
          <CartesianGrid horizontal={false} />
          <XAxis
            type="number"
            domain={domain}
            tickFormatter={(value: number) => formatValue(value)}
            tickLine={false}
            axisLine={false}
            fontSize={11}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={150}
            tickLine={false}
            axisLine={false}
            fontSize={11}
          />
          <ChartTooltip
            cursor={{ fill: 'var(--muted)', opacity: 0.4 }}
            content={
              <ChartTooltipContent
                hideLabel
                formatter={(_value, _name, item) => {
                  const datum = item.payload as MetricDatum
                  return datum.value === null ? 'No data' : formatValue(datum.value)
                }}
              />
            }
          />
          <Bar dataKey="plotted" fill="var(--primary)" radius={[0, 4, 4, 0]} />
        </BarChart>
      </ChartContainer>
    </div>
  )
}
