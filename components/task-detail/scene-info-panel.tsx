import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  CAMERA_LABELS,
  CAPABILITY_LABELS,
  DIFFICULTY_LABELS,
  ENVIRONMENT_LABELS,
  FLOOD_SEVERITY_LABELS,
  WEATHER_LABELS,
} from '@/lib/labels'
import { formatDateTime } from '@/lib/format'
import type { SceneConfig } from '@/lib/types'

interface SceneInfoPanelProps {
  config: SceneConfig
  description: string
  createdAt: string
}

export function SceneInfoPanel({ config, description, createdAt }: SceneInfoPanelProps) {
  const rows: { label: string; value: string }[] = [
    { label: 'Environment', value: ENVIRONMENT_LABELS[config.environment] },
    { label: 'Weather', value: WEATHER_LABELS[config.weather] },
    { label: 'Flood severity', value: FLOOD_SEVERITY_LABELS[config.flood_severity] },
    { label: 'Camera perspective', value: CAMERA_LABELS[config.camera_perspective] },
    { label: 'Capability', value: CAPABILITY_LABELS[config.capability] },
    { label: 'Difficulty', value: DIFFICULTY_LABELS[config.difficulty] },
    { label: 'Random seed', value: config.seed === null ? 'Not set' : String(config.seed) },
    { label: 'Generated', value: formatDateTime(createdAt) },
  ]

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <CardTitle className="text-base">Scene information</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <section aria-labelledby="scene-description-heading" className="flex flex-col gap-2">
          <h3 id="scene-description-heading" className="text-xs tracking-wide text-muted-foreground uppercase">
            Scene description
          </h3>
          <p className="text-sm leading-relaxed text-foreground">{description}</p>
          {config.additional_instructions && (
            <p className="rounded-md border border-border bg-muted/40 p-3 text-xs leading-relaxed text-muted-foreground">
              <span className="font-medium text-foreground">Additional instructions: </span>
              {config.additional_instructions}
            </p>
          )}
        </section>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 border-t border-border pt-5 sm:grid-cols-2 xl:grid-cols-1">
          {rows.map((row) => (
            <div key={row.label} className="flex items-baseline justify-between gap-4 border-b border-border/60 pb-2">
              <dt className="text-sm text-muted-foreground">{row.label}</dt>
              <dd className="text-right text-sm font-medium">{row.value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  )
}
