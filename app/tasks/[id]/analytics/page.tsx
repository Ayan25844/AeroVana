import { TaskAnalyticsView } from '@/components/task-analytics/task-analytics-view'

interface TaskAnalyticsPageProps {
  params: Promise<{ id: string }>
  searchParams: Promise<{ evaluationId?: string }>
}

export default async function TaskAnalyticsPage({
  params,
  searchParams,
}: TaskAnalyticsPageProps) {
  const { id } = await params
  const { evaluationId } = await searchParams
  return (
    <TaskAnalyticsView
      taskId={decodeURIComponent(id)}
      initialEvaluationId={evaluationId ? decodeURIComponent(evaluationId) : undefined}
    />
  )
}
