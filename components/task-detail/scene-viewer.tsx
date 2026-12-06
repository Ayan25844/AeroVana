'use client'

import { useMemo, useState } from 'react'
import { Download, Minus, Plus, RotateCcw } from 'lucide-react'
import { EmptyState } from '@/components/common/page-primitives'
import { SceneImage } from '@/components/common/scene-image'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { formatBoundingBox } from '@/lib/format'
import { computeNonOverlappingLabelPositions } from '@/lib/label-layout'
import type { VisualTask } from '@/lib/types'
import { cn } from '@/lib/utils'

const ZOOM_STEPS = [1, 1.5, 2, 3] as const

interface SceneViewerProps {
  task: VisualTask
  selectedEntityId: string | null
  onSelectEntity: (id: string | null) => void
}

export function SceneViewer({ task, selectedEntityId, onSelectEntity }: SceneViewerProps) {
  const [zoomIndex, setZoomIndex] = useState(0)
  const [showBoxes, setShowBoxes] = useState(true)
  const [showLabels, setShowLabels] = useState(true)
  const image = task.image
  const zoom = ZOOM_STEPS[zoomIndex]
  const labelOffsets = useMemo(() => {
    if (!image) return {}
    return computeNonOverlappingLabelPositions(
      task.entities.map((entity) => ({
        id: entity.id,
        label: `${entity.id} · ${entity.object_class.replace(/_/g, ' ')}`,
        bounding_box: entity.bounding_box,
      })),
      image.width,
      image.height,
      { charWidth: 6.5, minWidth: 80, heightRatio: 0.026 },
    )
  }, [image, task.entities])

  return (
    <Card className="border-border bg-card">
      <CardHeader className="gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <CardTitle className="text-base">Generated scene</CardTitle>
            <CardDescription>
              {image ? `${image.width} × ${image.height} px` : 'Image not available for this task'}
            </CardDescription>
          </div>
          {image && (
            <Button variant="outline" size="sm" render={<a href={image.url} download={`${task.id}.png`} />}>
                <Download aria-hidden className="size-4" />
                Download image
              </Button>
          )}
        </div>

        {image && (
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-3">
            <div className="flex items-center gap-2" role="group" aria-label="Zoom">
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Zoom out"
                disabled={zoomIndex === 0}
                onClick={() => setZoomIndex((index) => Math.max(0, index - 1))}
              >
                <Minus aria-hidden className="size-4" />
              </Button>
              <span className="w-12 text-center font-mono text-xs tabular-nums" aria-live="polite">
                {Math.round(zoom * 100)}%
              </span>
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Zoom in"
                disabled={zoomIndex === ZOOM_STEPS.length - 1}
                onClick={() => setZoomIndex((index) => Math.min(ZOOM_STEPS.length - 1, index + 1))}
              >
                <Plus aria-hidden className="size-4" />
              </Button>
              <Button variant="ghost" size="sm" disabled={zoomIndex === 0} onClick={() => setZoomIndex(0)}>
                <RotateCcw aria-hidden className="size-3.5" />
                Reset
              </Button>
            </div>
            <div className="flex flex-wrap items-center gap-5">
              <div className="flex items-center gap-2">
                <Switch id="toggle-boxes" checked={showBoxes} onCheckedChange={setShowBoxes} />
                <Label htmlFor="toggle-boxes" className="text-sm">
                  Ground-truth boxes
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <Switch
                  id="toggle-labels"
                  checked={showLabels}
                  onCheckedChange={setShowLabels}
                  disabled={!showBoxes}
                />
                <Label htmlFor="toggle-labels" className="text-sm">
                  Object labels
                </Label>
              </div>
            </div>
          </div>
        )}
      </CardHeader>

      <CardContent>
        {!image ? (
          <EmptyState title="No scene image" description="Re-run generation to produce an image for this task." />
        ) : (
          <div className="max-h-[70vh] overflow-auto rounded-md border border-border bg-muted/30">
            <div className="transition-[width] duration-200" style={{ width: `${zoom * 100}%` }}>
              <div className="relative w-full" style={{ aspectRatio: `${image.width} / ${image.height}` }}>
                <SceneImage
                  src={image.url}
                  alt={`Synthetic flood-rescue scene for task ${task.id}`}
                  missingLabel="Image failed to load"
                  className="h-full w-full"
                  imageClassName="object-fill"
                >
                  {showBoxes &&
                    task.entities.map((entity) => {
                      const box = entity.bounding_box
                      const selected = entity.id === selectedEntityId
                      const labelPos = labelOffsets[entity.id]
                      return (
                        <div key={entity.id}>
                          <button
                            type="button"
                            onClick={() => onSelectEntity(selected ? null : entity.id)}
                            aria-label={`${entity.id} ${entity.object_class}`}
                            aria-pressed={selected}
                            className={cn(
                              'absolute border outline-none focus-visible:ring-2 focus-visible:ring-ring',
                              selected ? 'z-20 border-2 border-warning bg-warning/15' : 'z-10 border-primary/80 bg-primary/5 hover:bg-primary/15',
                            )}
                            style={{
                              left: `${(box.x / image.width) * 100}%`,
                              top: `${(box.y / image.height) * 100}%`,
                              width: `${(box.width / image.width) * 100}%`,
                              height: `${(box.height / image.height) * 100}%`,
                            }}
                            title={formatBoundingBox(box)}
                          />
                          {showLabels && labelPos && (
                            <button
                              type="button"
                              onClick={() => onSelectEntity(selected ? null : entity.id)}
                              style={{
                                left: `${labelPos.leftPct}%`,
                                top: `${labelPos.topPct}%`,
                              }}
                              className={cn(
                                'absolute z-30 max-w-full truncate rounded-sm px-1 font-mono text-[10px] whitespace-nowrap',
                                selected ? 'bg-warning text-black font-semibold' : 'bg-background/90 text-foreground',
                              )}
                            >
                              {entity.id} · {entity.object_class.replace(/_/g, ' ')}
                            </button>
                          )}
                        </div>
                      )
                    })}
                </SceneImage>
              </div>
            </div>
          </div>
        )}
        {image && (
          <p className="mt-3 text-xs text-muted-foreground">
            Select a box to highlight its entity in the Ground Truth Inspector. Boxes are ground-truth annotations,
            not model output.
          </p>
        )}
      </CardContent>
    </Card>
  )
}
