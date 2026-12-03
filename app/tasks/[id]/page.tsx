import { TaskDetailView } from '@/components/task-detail/task-detail-view'

interface TaskPageProps {
  params: Promise<{ id: string }>
}

export default async function TaskPage({ params }: TaskPageProps) {
  const { id } = await params
  return <TaskDetailView taskId={decodeURIComponent(id)} />
}
