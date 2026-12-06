import type { BoundingBox } from '@/lib/types'

export interface LabelLayoutItem {
  id: string
  label: string
  bounding_box: BoundingBox
}

/**
 * Greedily places bounding-box labels so nearby objects do not obscure each other.
 * Returns percentage coordinates relative to the full image dimensions.
 */
export function computeNonOverlappingLabelPositions(
  items: LabelLayoutItem[],
  imgW: number,
  imgH: number,
  options?: { charWidth?: number; minWidth?: number; heightRatio?: number },
): Record<string, { leftPct: number; topPct: number }> {
  if (imgW <= 0 || imgH <= 0) return {}
  const charWidth = options?.charWidth ?? 7
  const minWidth = options?.minWidth ?? 68
  const heightRatio = options?.heightRatio ?? 0.028

  const placed: { x0: number; y0: number; x1: number; y1: number }[] = []
  const result: Record<string, { leftPct: number; topPct: number }> = {}
  const labelH = Math.max(18, Math.round(imgH * heightRatio))

  for (const item of items) {
    const { x, y, width, height } = item.bounding_box
    const labelW = Math.max(minWidth, Math.min(imgW - 4, item.label.length * charWidth + 16))
    const candidates = [
      { cx: x, cy: y - labelH - 2 },
      { cx: x, cy: y + height + 2 },
      { cx: x + width + 4, cy: y },
      { cx: x - labelW - 4, cy: y },
      { cx: x, cy: y + 2 },
      { cx: x, cy: y - (labelH + 2) * 2 },
      { cx: x, cy: y + height + labelH + 4 },
      { cx: x + labelW + 4, cy: y - labelH - 2 },
    ]

    let chosen: { x0: number; y0: number; x1: number; y1: number } | null = null
    for (const { cx, cy } of candidates) {
      const x0 = Math.max(2, Math.min(cx, imgW - labelW - 2))
      const y0 = Math.max(2, Math.min(cy, imgH - labelH - 2))
      const rect = { x0, y0, x1: x0 + labelW, y1: y0 + labelH }
      const overlaps = placed.some(
        (p) => !(rect.x1 <= p.x0 || p.x1 <= rect.x0 || rect.y1 <= p.y0 || p.y1 <= rect.y0),
      )
      if (!overlaps) {
        chosen = rect
        break
      }
    }
    if (!chosen) {
      const x0 = Math.max(2, Math.min(x, imgW - labelW - 2))
      const y0 = Math.max(2, Math.min(y - labelH - 2, imgH - labelH - 2))
      chosen = { x0, y0, x1: x0 + labelW, y1: y0 + labelH }
    }
    placed.push(chosen)
    result[item.id] = {
      leftPct: (chosen.x0 / imgW) * 100,
      topPct: (chosen.y0 / imgH) * 100,
    }
  }
  return result
}
