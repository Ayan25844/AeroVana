import { EvaluationComparisonView } from '@/components/evaluations/evaluation-comparison-view'

interface EvaluationPageProps {
  params: Promise<{ id: string }>
}

export default async function EvaluationPage({ params }: EvaluationPageProps) {
  const { id } = await params
  return <EvaluationComparisonView evaluationId={decodeURIComponent(id)} />
}
