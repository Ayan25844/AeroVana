'use client'

import { useRef, useState } from 'react'
import { CheckCircle2, Loader2, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api/client'
import type { EntityVisibility, OcclusionLevel, VerifiedObjectInput, VisualTask } from '@/lib/types'

interface AnnotationEditorProps {
  task: VisualTask
  onVerified: () => void
}

export function AnnotationEditor({ task, onVerified }: AnnotationEditorProps) {
  const imgRef = useRef<HTMLImageElement | null>(null)
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null)
  const [draftBox, setDraftBox] = useState<{ x: number; y: number; width: number; height: number } | null>(null)
  const [entities, setEntities] = useState<VerifiedObjectInput[]>(() =>
    task.entities.map((e) => ({
      object_class: e.object_class,
      bounding_box: e.bounding_box,
      visibility: e.visibility,
      occlusion: e.occlusion,
      situation: '',
    })),
  )
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!task.image) return null

  const imgW = task.image.width
  const imgH = task.image.height

  const toImageCoords = (clientX: number, clientY: number) => {
    const el = imgRef.current
    if (!el) return { x: 0, y: 0 }
    const rect = el.getBoundingClientRect()
    const x = Math.max(0, Math.min(imgW, Math.round(((clientX - rect.left) / rect.width) * imgW)))
    const y = Math.max(0, Math.min(imgH, Math.round(((clientY - rect.top) / rect.height) * imgH)))
    return { x, y }
  }

  const handleMouseDown = (e: React.MouseEvent<HTMLImageElement>) => {
    const pt = toImageCoords(e.clientX, e.clientY)
    setDragStart(pt)
    setDraftBox({ x: pt.x, y: pt.y, width: 1, height: 1 })
  }

  const handleMouseMove = (e: React.MouseEvent<HTMLImageElement>) => {
    if (!dragStart) return
    const pt = toImageCoords(e.clientX, e.clientY)
    setDraftBox({
      x: Math.min(dragStart.x, pt.x),
      y: Math.min(dragStart.y, pt.y),
      width: Math.max(4, Math.abs(pt.x - dragStart.x)),
      height: Math.max(4, Math.abs(pt.y - dragStart.y)),
    })
  }

  const handleMouseUp = () => {
    if (draftBox && draftBox.width >= 6 && draftBox.height >= 6) {
      setEntities((prev) => [
        ...prev,
        {
          object_class: 'human',
          bounding_box: draftBox,
          visibility: 'visible',
          occlusion: 'none',
          situation: '',
        },
      ])
    }
    setDragStart(null)
    setDraftBox(null)
  }

  const submitVerification = async (status: 'verified' | 'no_target_visible') => {
    setError(null)
    setSubmitting(true)
    try {
      await api.verifyTaskAnnotations(task.id, {
        status,
        entities: status === 'verified' ? entities : [],
      })
      onVerified()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Annotation verification failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <CardTitle className="text-base">Independent annotation &amp; verification</CardTitle>
        <CardDescription>
          Click and drag on the generated image to draw bounding boxes for visible objects, or add entries manually. Questions are generated only after verification.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="relative inline-block w-full max-w-2xl select-none overflow-hidden rounded border border-border">
          <img
            ref={imgRef}
            src={task.image.url}
            alt="Annotation canvas"
            draggable={false}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            className="block w-full cursor-crosshair"
          />
          {entities.map((ent, idx) => (
            <div
              key={idx}
              style={{
                left: `${(ent.bounding_box.x / imgW) * 100}%`,
                top: `${(ent.bounding_box.y / imgH) * 100}%`,
                width: `${(ent.bounding_box.width / imgW) * 100}%`,
                height: `${(ent.bounding_box.height / imgH) * 100}%`,
              }}
              className="pointer-events-none absolute border-2 border-emerald-400 bg-emerald-400/10"
            >
              <span className="bg-emerald-500 px-1 text-[10px] font-semibold text-black">
                {ent.object_class}_{idx + 1}
              </span>
            </div>
          ))}
          {draftBox && (
            <div
              style={{
                left: `${(draftBox.x / imgW) * 100}%`,
                top: `${(draftBox.y / imgH) * 100}%`,
                width: `${(draftBox.width / imgW) * 100}%`,
                height: `${(draftBox.height / imgH) * 100}%`,
              }}
              className="pointer-events-none absolute border-2 border-dashed border-amber-400 bg-amber-400/15"
            />
          )}
        </div>

        <div className="flex flex-col gap-2">
          {entities.map((ent, idx) => (
            <div key={idx} className="grid grid-cols-1 gap-2 rounded border border-border p-2 sm:grid-cols-6">
              <Select
                value={ent.object_class}
                onValueChange={(val) =>
                  val &&
                  setEntities((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, object_class: val } : item)),
                  )
                }
              >
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="human">Human</SelectItem>
                  <SelectItem value="animal">Animal</SelectItem>
                  <SelectItem value="rescue_vessel">Rescue vessel</SelectItem>
                  <SelectItem value="rescue_vehicle">Rescue vehicle</SelectItem>
                </SelectContent>
              </Select>
              <Select
                value={ent.visibility}
                onValueChange={(val) =>
                  val &&
                  setEntities((prev) =>
                    prev.map((item, i) =>
                      i === idx ? { ...item, visibility: val as EntityVisibility } : item,
                    ),
                  )
                }
              >
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="visible">Visible</SelectItem>
                  <SelectItem value="partially_visible">Partially visible</SelectItem>
                  <SelectItem value="submerged">Submerged</SelectItem>
                </SelectContent>
              </Select>
              <Select
                value={ent.occlusion}
                onValueChange={(val) =>
                  val &&
                  setEntities((prev) =>
                    prev.map((item, i) =>
                      i === idx ? { ...item, occlusion: val as OcclusionLevel } : item,
                    ),
                  )
                }
              >
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">No occlusion</SelectItem>
                  <SelectItem value="partial">Partial occlusion</SelectItem>
                  <SelectItem value="heavy">Heavy occlusion</SelectItem>
                </SelectContent>
              </Select>
              <Input
                placeholder="Situation"
                value={ent.situation ?? ''}
                onChange={(e) =>
                  setEntities((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, situation: e.target.value } : item)),
                  )
                }
              />
              <Label className="flex items-center font-mono text-[11px] text-muted-foreground">
                [{Math.round(ent.bounding_box.x)}, {Math.round(ent.bounding_box.y)}, {Math.round(ent.bounding_box.width)}×{Math.round(ent.bounding_box.height)}]
              </Label>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setEntities((prev) => prev.filter((_, i) => i !== idx))}
              >
                <Trash2 className="size-4 text-destructive" />
              </Button>
            </div>
          ))}
        </div>

        {error && (
          <p role="alert" className="text-xs text-destructive">
            {error}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() =>
              setEntities((prev) => [
                ...prev,
                {
                  object_class: 'human',
                  bounding_box: { x: 100, y: 100, width: 80, height: 80 },
                  visibility: 'visible',
                  occlusion: 'none',
                  situation: '',
                },
              ])
            }
          >
            <Plus className="size-4" />
            Add box manually
          </Button>
          <Button
            type="button"
            disabled={submitting || entities.length === 0}
            onClick={() => void submitVerification('verified')}
          >
            {submitting ? <Loader2 className="size-4 animate-spin" /> : <CheckCircle2 className="size-4" />}
            Verify &amp; Generate Questions
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={submitting}
            onClick={() => void submitVerification('no_target_visible')}
          >
            Mark No Target Visible
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
