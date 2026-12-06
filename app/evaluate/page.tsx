import { EvaluateView } from '@/components/evaluate/evaluate-view'

interface EvaluatePageProps {
  searchParams: Promise<{ taskId?: string }>
}

export default async function EvaluatePage({ searchParams }: EvaluatePageProps) {
  const { taskId } = await searchParams
  return <EvaluateView initialTaskId={taskId} />
}
