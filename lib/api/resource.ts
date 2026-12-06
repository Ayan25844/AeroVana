import type { AnalyticsFilters } from '@/lib/types'

/** Every cacheable backend read. Shared by the live client and the demo data layer. */
export type Resource =
  | { kind: 'health' }
  | { kind: 'tasks' }
  | { kind: 'task'; id: string }
  | { kind: 'task_evaluations'; id: string }
  | { kind: 'evaluation'; id: string }
  | { kind: 'analytics'; filters: AnalyticsFilters }
