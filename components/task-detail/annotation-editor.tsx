'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { CheckCircle2, Loader2, Plus, Save, Sparkles, Trash2 } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api/client'
import { computeNonOverlappingLabelPositions } from '@/lib/label-layout'
import type {
  AnnotationProposalResult,
  BoundingBox,
  EntityVisibility,
  OcclusionLevel,
  SceneEntity,
  VerifiedObjectInput,
  VisualTask,
} from '@/lib/types'
import { cn } from '@/lib/utils'

interface AnnotationEditorProps {
  task: VisualTask
  selectedEntityId?: string | null
  onSelectEntity?: (id: string | null) => void
  onVerified: () => void
}

interface EditableAnnotation extends VerifiedObjectInput {
  id: string
  confidence?: number
  source?: 'ai_proposal' | 'draft' | 'verified' | 'manual'
}

type DragMode =
  | { kind: 'draw'; startX: number; startY: number }
  | { kind: 'move'; id: string; offsetX: number; offsetY: number; box: BoundingBox }
  | { kind: 'resize'; id: string; startX: number; startY: number; origBox: BoundingBox }

function nextStableId(objectClass: string, existing: EditableAnnotation[]): string {
  const used = new Set(existing.map((e) => e.id))
  let idx = 1
  while (used.has(`${objectClass}_${idx}`)) {
    idx += 1
  }
  return `${objectClass}_${idx}`
}

function fromSceneEntities(
  entities: SceneEntity[],
  source: 'draft' | 'verified',
): EditableAnnotation[] {
  return entities.map((e) => ({
    id: e.id,
    object_class: e.object_class,
    bounding_box: { ...e.bounding_box },
    visibility: e.visibility,
    occlusion: e.occlusion,
    visibility_ratio: e.visibility_ratio ?? null,
    situation: typeof e.attributes?.situation === 'string' ? e.attributes.situation : '',
    source,
  }))
}

function fromAiProposals(
  proposals: AnnotationProposalResult,
  imgW: number,
  imgH: number,
): EditableAnnotation[] {
  const used = new Set<string>()
  return proposals.detections.map((d, idx) => {
    let id = d.object_id || `${d.object_class}_${idx + 1}`
    if (used.has(id)) {
      let c = 1
      while (used.has(`${d.object_class}_${c}`)) c += 1
      id = `${d.object_class}_${c}`
    }
    used.add(id)
    const [xMin, yMin, xMax, yMax] = d.bounding_box
    const x = Math.max(0, Math.round(xMin * imgW))
    const y = Math.max(0, Math.round(yMin * imgH))
    const width = Math.max(6, Math.min(imgW - x, Math.round((xMax - xMin) * imgW)))
    const height = Math.max(6, Math.min(imgH - y, Math.round((yMax - yMin) * imgH)))
    const visibility: EntityVisibility = d.visibility === 'full' ? 'visible' : 'partially_visible'
    const occlusion: OcclusionLevel =
      d.visibility === 'heavily_occluded' ? 'heavy' : d.visibility === 'partial' ? 'partial' : 'none'
    return {
      id,
      object_class: d.object_class,
      bounding_box: { x, y, width, height },
      visibility,
      occlusion,
      situation: d.notes ?? '',
      confidence: d.confidence,
      source: 'ai_proposal',
    }
  })
}

function hydrateInitialAnnotations(task: VisualTask): EditableAnnotation[] {
  const imgW = task.image?.width ?? 1024
  const imgH = task.image?.height ?? 768
  if (task.ground_truth_verified && task.entities.length > 0) {
    return fromSceneEntities(task.entities, 'verified')
  }
  if (task.draft_annotations && task.draft_annotations.length > 0) {
    return fromSceneEntities(task.draft_annotations, 'draft')
  }
  if (task.ai_proposals && task.ai_proposals.detections.length > 0) {
    return fromAiProposals(task.ai_proposals, imgW, imgH)
  }
  return []
}

export function AnnotationEditor({
  task,
  selectedEntityId,
  onSelectEntity,
  onVerified,
}: AnnotationEditorProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const isDirtyRef = useRef(false)
  const lastTaskIdRef = useRef(task.id)
  const [dragMode, setDragMode] = useState<DragMode | null>(null)
  const [draftBox, setDraftBox] = useState<BoundingBox | null>(null)
  const [entities, setEntities] = useState<EditableAnnotation[]>(() => hydrateInitialAnnotations(task))
  const updateEntities = (updater: (prev: EditableAnnotation[]) => EditableAnnotation[]) => {
    isDirtyRef.current = true
    setEntities(updater)
  }
  const [localSelectedId, setLocalSelectedId] = useState<string | null>(null)
  const [proposing, setProposing] = useState(false)
  const [savingDraft, setSavingDraft] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const activeSelectedId = selectedEntityId !== undefined ? selectedEntityId : localSelectedId
  const setSelectedId = (id: string | null) => {
    setLocalSelectedId(id)
    onSelectEntity?.(id)
  }

  useEffect(() => {
    if (lastTaskIdRef.current !== task.id) {
      lastTaskIdRef.current = task.id
      isDirtyRef.current = false
    }
    if (!isDirtyRef.current) {
      setEntities(hydrateInitialAnnotations(task))
    }
  }, [task.id, task.entities, task.draft_annotations, task.ai_proposals, task.ground_truth_verified])

  const imgW = task.image?.width ?? 1024
  const imgH = task.image?.height ?? 768

  const labelPlacements = useMemo(
    () =>
      computeNonOverlappingLabelPositions(
        entities.map((e) => ({ id: e.id, label: e.id, bounding_box: e.bounding_box })),
        imgW,
        imgH,
        { charWidth: 8, minWidth: 68, heightRatio: 0.028 },
      ),
    [entities, imgW, imgH],
  )

  if (!task.image) return null

  const toImageCoords = (clientX: number, clientY: number) => {
    const el = containerRef.current
    if (!el) return { x: 0, y: 0 }
    const rect = el.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) return { x: 0, y: 0 }
    const x = Math.max(0, Math.min(imgW, Math.round(((clientX - rect.left) / rect.width) * imgW)))
    const y = Math.max(0, Math.min(imgH, Math.round(((clientY - rect.top) / rect.height) * imgH)))
    return { x, y }
  }

  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    const pt = toImageCoords(e.clientX, e.clientY)
    setSelectedId(null)
    setDragMode({ kind: 'draw', startX: pt.x, startY: pt.y })
    setDraftBox({ x: pt.x, y: pt.y, width: 1, height: 1 })
  }

  const handleBoxPointerDown = (e: React.PointerEvent<HTMLDivElement>, ent: EditableAnnotation) => {
    if (e.button !== 0) return
    e.stopPropagation()
    containerRef.current?.setPointerCapture(e.pointerId)
    setSelectedId(ent.id)
    const pt = toImageCoords(e.clientX, e.clientY)
    setDragMode({
      kind: 'move',
      id: ent.id,
      offsetX: pt.x - ent.bounding_box.x,
      offsetY: pt.y - ent.bounding_box.y,
      box: { ...ent.bounding_box },
    })
  }

  const handleResizePointerDown = (e: React.PointerEvent<HTMLDivElement>, ent: EditableAnnotation) => {
    if (e.button !== 0) return
    e.stopPropagation()
    containerRef.current?.setPointerCapture(e.pointerId)
    setSelectedId(ent.id)
    const pt = toImageCoords(e.clientX, e.clientY)
    setDragMode({
      kind: 'resize',
      id: ent.id,
      startX: pt.x,
      startY: pt.y,
      origBox: { ...ent.bounding_box },
    })
  }

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragMode) return
    const pt = toImageCoords(e.clientX, e.clientY)

    if (dragMode.kind === 'draw') {
      setDraftBox({
        x: Math.min(dragMode.startX, pt.x),
        y: Math.min(dragMode.startY, pt.y),
        width: Math.max(4, Math.abs(pt.x - dragMode.startX)),
        height: Math.max(4, Math.abs(pt.y - dragMode.startY)),
      })
      return
    }

    if (dragMode.kind === 'move') {
      const nextX = Math.max(0, Math.min(imgW - dragMode.box.width, pt.x - dragMode.offsetX))
      const nextY = Math.max(0, Math.min(imgH - dragMode.box.height, pt.y - dragMode.offsetY))
      updateEntities((prev) =>
        prev.map((item) =>
          item.id === dragMode.id
            ? { ...item, bounding_box: { ...item.bounding_box, x: nextX, y: nextY } }
            : item,
        ),
      )
      return
    }

    if (dragMode.kind === 'resize') {
      const nextW = Math.max(8, Math.min(imgW - dragMode.origBox.x, pt.x - dragMode.origBox.x))
      const nextH = Math.max(8, Math.min(imgH - dragMode.origBox.y, pt.y - dragMode.origBox.y))
      updateEntities((prev) =>
        prev.map((item) =>
          item.id === dragMode.id
            ? { ...item, bounding_box: { ...item.bounding_box, width: nextW, height: nextH } }
            : item,
        ),
      )
    }
  }

  const handlePointerUp = () => {
    if (dragMode?.kind === 'draw' && draftBox && draftBox.width >= 6 && draftBox.height >= 6) {
      const newId = nextStableId('human', entities)
      updateEntities((prev) => [
        ...prev,
        {
          id: newId,
          object_class: 'human',
          bounding_box: draftBox,
          visibility: 'visible',
          occlusion: 'none',
          situation: '',
          source: 'manual',
        },
      ])
      setSelectedId(newId)
    }
    setDragMode(null)
    setDraftBox(null)
  }

  const handlePropose = async () => {
    setError(null)
    setStatusMessage(null)
    setProposing(true)
    try {
      const updated = await api.proposeTaskAnnotations(task.id)
      const proposals = updated.ai_proposals
      isDirtyRef.current = false
      if (proposals) {
        const mapped = fromAiProposals(proposals, imgW, imgH)
        setEntities(mapped)
        setSelectedId(mapped[0]?.id ?? null)
        setStatusMessage(
          `Loaded ${mapped.length} unverified AI proposal(s) from ${proposals.model_id}. Review and edit before approving.`,
        )
      }
      onVerified()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate AI annotation proposals.')
    } finally {
      setProposing(false)
    }
  }

  const handleSaveDraft = async () => {
    setError(null)
    setStatusMessage(null)
    setSavingDraft(true)
    try {
      await api.saveDraftAnnotations(task.id, {
        entities: entities.map(({ id, object_class, bounding_box, visibility, occlusion, situation }) => ({
          id,
          object_class,
          bounding_box,
          visibility,
          occlusion,
          situation: situation || null,
        })),
      })
      isDirtyRef.current = false
      setStatusMessage('Draft annotations saved (unverified). Approve when ready to generate questions.')
      onVerified()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save draft annotations.')
    } finally {
      setSavingDraft(false)
    }
  }

  const submitVerification = async (status: 'verified' | 'no_target_visible') => {
    setError(null)
    setStatusMessage(null)
    setSubmitting(true)
    try {
      await api.verifyTaskAnnotations(task.id, {
        status,
        entities:
          status === 'verified'
            ? entities.map(({ id, object_class, bounding_box, visibility, occlusion, situation }) => ({
                id,
                object_class,
                bounding_box,
                visibility,
                occlusion,
                situation: situation || null,
              }))
            : [],
      })
      isDirtyRef.current = false
      setStatusMessage(
        status === 'verified'
          ? 'Ground truth verified and questions generated.'
          : 'Task marked as no target visible.',
      )
      onVerified()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Annotation verification failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const verificationLabel =
    task.ground_truth_verified
      ? task.annotation_verification_status === 'no_target_visible'
        ? 'No Target Visible'
        : 'Verified Ground Truth'
      : task.annotation_verification_status === 'draft'
        ? 'Saved Draft (Unverified)'
        : 'Pending Review'

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-base">Annotation review &amp; human verification</CardTitle>
            <CardDescription>
              Generate AI proposals, drag to draw/move/resize boxes, save drafts, and explicitly approve ground truth.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant="outline"
              className={cn(
                'font-mono text-xs',
                task.ground_truth_verified
                  ? 'border-success/40 bg-success/10 text-success'
                  : 'border-warning/40 bg-warning/10 text-warning',
              )}
            >
              {verificationLabel}
            </Badge>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={proposing || savingDraft || submitting}
              onClick={() => void handlePropose()}
            >
              {proposing ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
              {proposing ? 'Proposing…' : 'Generate AI Proposals'}
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div
          ref={containerRef}
          onPointerDown={handleCanvasPointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          className="relative inline-block w-full max-w-3xl touch-none select-none overflow-visible rounded border border-border bg-muted/20"
        >
          <img
            src={task.image.url}
            alt="Annotation canvas"
            draggable={false}
            className="block w-full cursor-crosshair rounded"
          />
          {entities.map((ent) => {
            const isSelected = ent.id === activeSelectedId
            const box = ent.bounding_box
            const labelPos = labelPlacements[ent.id] ?? {
              leftPct: (box.x / imgW) * 100,
              topPct: (box.y / imgH) * 100,
            }
            return (
              <div key={ent.id}>
                <div
                  role="button"
                  tabIndex={0}
                  aria-label={`Select ${ent.id} (${ent.object_class})`}
                  onPointerDown={(e) => handleBoxPointerDown(e, ent)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') setSelectedId(ent.id)
                  }}
                  style={{
                    left: `${(box.x / imgW) * 100}%`,
                    top: `${(box.y / imgH) * 100}%`,
                    width: `${(box.width / imgW) * 100}%`,
                    height: `${(box.height / imgH) * 100}%`,
                  }}
                  className={cn(
                    'absolute cursor-move border-2 transition-colors',
                    isSelected
                      ? 'z-20 border-amber-400 bg-amber-400/20 ring-2 ring-amber-400/50'
                      : 'z-10 border-emerald-400 bg-emerald-400/10 hover:bg-emerald-400/20',
                  )}
                >
                  {isSelected && (
                    <div
                      aria-label={`Resize ${ent.id}`}
                      onPointerDown={(e) => handleResizePointerDown(e, ent)}
                      className="absolute -right-1.5 -bottom-1.5 size-3.5 cursor-nwse-resize rounded-sm border border-background bg-amber-400"
                    />
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedId(ent.id)}
                  style={{
                    left: `${labelPos.leftPct}%`,
                    top: `${labelPos.topPct}%`,
                  }}
                  className={cn(
                    'absolute z-30 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold whitespace-nowrap shadow-sm',
                    isSelected
                      ? 'bg-amber-400 text-black'
                      : 'bg-emerald-500 text-black hover:bg-emerald-400',
                  )}
                >
                  {ent.id}
                </button>
              </div>
            )
          })}
          {draftBox && (
            <div
              style={{
                left: `${(draftBox.x / imgW) * 100}%`,
                top: `${(draftBox.y / imgH) * 100}%`,
                width: `${(draftBox.width / imgW) * 100}%`,
                height: `${(draftBox.height / imgH) * 100}%`,
              }}
              className="pointer-events-none absolute z-30 border-2 border-dashed border-amber-400 bg-amber-400/15"
            />
          )}
        </div>

        {task.ai_proposals &&
          (task.ai_proposals.uncertain_detections.length > 0 ||
            task.ai_proposals.missing_detections_note ||
            task.ai_proposals.potential_hallucinations.length > 0) && (
            <div className="rounded-md border border-warning/30 bg-warning/5 p-3 text-xs">
              <p className="font-semibold text-foreground">
                AI Proposal Notes ({task.ai_proposals.model_id} · unverified)
              </p>
              {task.ai_proposals.missing_detections_note && (
                <p className="mt-1 text-muted-foreground">
                  Missing note: {task.ai_proposals.missing_detections_note}
                </p>
              )}
              {task.ai_proposals.uncertain_detections.length > 0 && (
                <p className="mt-1 text-muted-foreground">
                  Uncertain:{' '}
                  {task.ai_proposals.uncertain_detections
                    .map((u) => `${u.label} (${u.reason})`)
                    .join('; ')}
                </p>
              )}
              {task.ai_proposals.potential_hallucinations.length > 0 && (
                <p className="mt-1 text-muted-foreground">
                  Potential hallucinations: {task.ai_proposals.potential_hallucinations.join('; ')}
                </p>
              )}
            </div>
          )}

        <div className="flex flex-col gap-2">
          {entities.map((ent) => {
            const isSelected = ent.id === activeSelectedId
            return (
              <div
                key={ent.id}
                onClick={() => setSelectedId(ent.id)}
                className={cn(
                  'grid grid-cols-1 items-center gap-2 rounded border p-2 sm:grid-cols-7',
                  isSelected ? 'border-amber-400 bg-amber-400/5' : 'border-border',
                )}
              >
                <span className="truncate font-mono text-xs font-medium text-foreground">
                  {ent.id}
                </span>
                <Select
                  value={ent.object_class}
                  onValueChange={(val) =>
                    val &&
                    updateEntities((prev) =>
                      prev.map((item) => (item.id === ent.id ? { ...item, object_class: val } : item)),
                    )
                  }
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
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
                    updateEntities((prev) =>
                      prev.map((item) =>
                        item.id === ent.id ? { ...item, visibility: val as EntityVisibility } : item,
                      ),
                    )
                  }
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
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
                    updateEntities((prev) =>
                      prev.map((item) =>
                        item.id === ent.id ? { ...item, occlusion: val as OcclusionLevel } : item,
                      ),
                    )
                  }
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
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
                    updateEntities((prev) =>
                      prev.map((item) =>
                        item.id === ent.id ? { ...item, situation: e.target.value } : item,
                      ),
                    )
                  }
                />
                <Label className="flex items-center font-mono text-[11px] text-muted-foreground">
                  [{Math.round(ent.bounding_box.x)}, {Math.round(ent.bounding_box.y)},{' '}
                  {Math.round(ent.bounding_box.width)}×{Math.round(ent.bounding_box.height)}]
                </Label>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete ${ent.id}`}
                  onClick={(e) => {
                    e.stopPropagation()
                    updateEntities((prev) => prev.filter((item) => item.id !== ent.id))
                    if (activeSelectedId === ent.id) setSelectedId(null)
                  }}
                >
                  <Trash2 className="size-4 text-destructive" />
                </Button>
              </div>
            )
          })}
        </div>

        {statusMessage && (
          <p role="status" className="text-xs text-success">
            {statusMessage}
          </p>
        )}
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
            onClick={() => {
              const id = nextStableId('human', entities)
              updateEntities((prev) => [
                ...prev,
                {
                  id,
                  object_class: 'human',
                  bounding_box: { x: 100, y: 100, width: 80, height: 80 },
                  visibility: 'visible',
                  occlusion: 'none',
                  situation: '',
                  source: 'manual',
                },
              ])
              setSelectedId(id)
            }}
          >
            <Plus className="size-4" />
            Add box manually
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={proposing || savingDraft || submitting}
            onClick={() => void handleSaveDraft()}
          >
            {savingDraft ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
            {savingDraft ? 'Saving draft…' : 'Save Draft'}
          </Button>
          <Button
            type="button"
            disabled={proposing || savingDraft || submitting || entities.length === 0}
            onClick={() => void submitVerification('verified')}
          >
            {submitting ? <Loader2 className="size-4 animate-spin" /> : <CheckCircle2 className="size-4" />}
            Approve &amp; Verify Ground Truth
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={proposing || savingDraft || submitting}
            onClick={() => void submitVerification('no_target_visible')}
          >
            Mark No Target Visible
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
