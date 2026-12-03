import { ShieldCheck } from 'lucide-react'
import { ValidationBadge } from '@/components/common/page-primitives'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { ANSWER_TYPE_LABELS, CAPABILITY_LABELS, SCORING_LABELS } from '@/lib/labels'
import type { VisualQuestion } from '@/lib/types'

interface QuestionCardProps {
  question: VisualQuestion
  index: number
  onSelectEntity: (id: string | null) => void
}

export function QuestionCard({ question, index, onSelectEntity }: QuestionCardProps) {
  return (
    <Card className="h-full border-border bg-card">
      <CardHeader className="gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-muted-foreground">Q{String(index + 1).padStart(2, '0')}</span>
            <span className="font-mono text-[11px] text-muted-foreground">{question.id}</span>
          </div>
          <ValidationBadge status={question.validation_status} />
        </div>
        <h3 className="text-sm leading-relaxed font-medium text-foreground">{question.question}</h3>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5 rounded-md border border-success/30 bg-success/5 p-3">
          <p className="flex items-center gap-1.5 text-[11px] font-medium tracking-wide text-success uppercase">
            <ShieldCheck aria-hidden className="size-3.5" />
            Reference answer (ground truth)
          </p>
          <p className="text-sm font-medium">{question.reference_answer}</p>
        </div>

        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
          <div className="flex flex-col gap-0.5">
            <dt className="text-[11px] tracking-wide text-muted-foreground uppercase">Capability</dt>
            <dd>{CAPABILITY_LABELS[question.capability]}</dd>
          </div>
          <div className="flex flex-col gap-0.5">
            <dt className="text-[11px] tracking-wide text-muted-foreground uppercase">Answer type</dt>
            <dd>{ANSWER_TYPE_LABELS[question.answer_type]}</dd>
          </div>
          <div className="col-span-2 flex flex-col gap-0.5">
            <dt className="text-[11px] tracking-wide text-muted-foreground uppercase">Scoring method</dt>
            <dd>{SCORING_LABELS[question.scoring_method]}</dd>
          </div>
          <div className="col-span-2 flex flex-col gap-1.5">
            <dt className="text-[11px] tracking-wide text-muted-foreground uppercase">Evidence entity IDs</dt>
            <dd className="flex flex-wrap gap-1.5">
              {question.evidence_entity_ids.length === 0 ? (
                <span className="text-muted-foreground">None recorded</span>
              ) : (
                question.evidence_entity_ids.map((entityId) => (
                  <button
                    key={entityId}
                    type="button"
                    onClick={() => onSelectEntity(entityId)}
                    className="rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    aria-label={`Highlight entity ${entityId}`}
                  >
                    <Badge variant="outline" className="font-mono text-[11px] hover:bg-muted">
                      {entityId}
                    </Badge>
                  </button>
                ))
              )}
            </dd>
          </div>
        </dl>
      </CardContent>
    </Card>
  )
}
