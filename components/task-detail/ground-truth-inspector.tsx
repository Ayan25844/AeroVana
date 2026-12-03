import { EmptyState } from '@/components/common/page-primitives'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { OCCLUSION_LABELS, VISIBILITY_LABELS } from '@/lib/labels'
import { formatBoundingBox } from '@/lib/format'
import type { SceneEntity } from '@/lib/types'
import { cn } from '@/lib/utils'

interface GroundTruthInspectorProps {
  entities: SceneEntity[]
  selectedEntityId: string | null
  onSelectEntity: (id: string | null) => void
}

export function GroundTruthInspector({ entities, selectedEntityId, onSelectEntity }: GroundTruthInspectorProps) {
  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <CardTitle className="text-base">Ground truth inspector</CardTitle>
        <CardDescription>
          Scene entities annotated during ground-truth generation. Select an ID to highlight its box on the image.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {entities.length === 0 ? (
          <EmptyState title="No entities" description="No ground-truth entities were recorded for this scene." />
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead>Entity ID</TableHead>
                  <TableHead>Object class</TableHead>
                  <TableHead>Bounding box (px)</TableHead>
                  <TableHead>Visibility</TableHead>
                  <TableHead>Occlusion</TableHead>
                  <TableHead>Relationships</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {entities.map((entity) => {
                  const selected = entity.id === selectedEntityId
                  return (
                    <TableRow
                      key={entity.id}
                      data-state={selected ? 'selected' : undefined}
                      className={cn('border-border', selected && 'bg-warning/10')}
                    >
                      <TableCell>
                        <button
                          type="button"
                          aria-pressed={selected}
                          onClick={() => onSelectEntity(selected ? null : entity.id)}
                          className="rounded-sm font-mono text-xs text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {entity.id}
                        </button>
                      </TableCell>
                      <TableCell className="text-sm capitalize">{entity.object_class.replace(/_/g, ' ')}</TableCell>
                      <TableCell className="font-mono text-xs whitespace-nowrap">
                        {formatBoundingBox(entity.bounding_box)}
                      </TableCell>
                      <TableCell className="text-sm">{VISIBILITY_LABELS[entity.visibility]}</TableCell>
                      <TableCell className="text-sm">{OCCLUSION_LABELS[entity.occlusion]}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {entity.relationships.length === 0
                          ? 'None'
                          : entity.relationships
                              .map((relationship) => `${relationship.type.replace(/_/g, ' ')} ${relationship.target_id}`)
                              .join('; ')}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
