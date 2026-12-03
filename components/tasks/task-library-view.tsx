'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { ListFilter, Search, X } from 'lucide-react'
import { DemoBanner, EmptyState, ErrorState, LoadingPanel, PageIntro } from '@/components/common/page-primitives'
import { TaskCard } from '@/components/tasks/task-card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useBackendHealth, useTaskSummaries } from '@/lib/api/use-backend'
import {
  CAPABILITY_LABELS,
  DIFFICULTY_LABELS,
  ENVIRONMENT_LABELS,
  VALIDATION_LABELS,
} from '@/lib/labels'
import {
  CAPABILITIES,
  DIFFICULTIES,
  ENVIRONMENTS,
  VALIDATION_STATUSES,
  type Capability,
  type Difficulty,
  type Environment,
  type TaskSummary,
  type ValidationStatus,
} from '@/lib/types'

type FilterValue<T extends string> = T | 'all'

interface TaskFilters {
  query: string
  environment: FilterValue<Environment>
  capability: FilterValue<Capability>
  difficulty: FilterValue<Difficulty>
  validation: FilterValue<ValidationStatus>
}

const EMPTY_FILTERS: TaskFilters = {
  query: '',
  environment: 'all',
  capability: 'all',
  difficulty: 'all',
  validation: 'all',
}

export function filterTasks(tasks: TaskSummary[], filters: TaskFilters): TaskSummary[] {
  const query = filters.query.trim().toLowerCase()
  return tasks.filter((task) => {
    if (query && !task.id.toLowerCase().includes(query)) return false
    if (filters.environment !== 'all' && task.environment !== filters.environment) return false
    if (filters.capability !== 'all' && task.capability !== filters.capability) return false
    if (filters.difficulty !== 'all' && task.difficulty !== filters.difficulty) return false
    if (filters.validation !== 'all' && task.validation_status !== filters.validation) return false
    return true
  })
}

export function TaskLibraryView() {
  const { source } = useBackendHealth()
  const { data: tasks, error, isLoading, mutate } = useTaskSummaries()
  const [filters, setFilters] = useState<TaskFilters>(EMPTY_FILTERS)

  const visibleTasks = useMemo(() => (tasks ? filterTasks(tasks, filters) : []), [tasks, filters])
  const hasActiveFilters = JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS)
  const update = <K extends keyof TaskFilters>(key: K, value: TaskFilters[K]) =>
    setFilters((previous) => ({ ...previous, [key]: value }))

  return (
    <>
      <PageIntro
        source={source}
        description="Individual generated visual tasks. Open any task to inspect its image, ground truth, questions and validation report."
        actions={
          <Button render={<Link href="/generate" />}>Generate visual task</Button>
        }
      />
      <DemoBanner source={source} />

      <section aria-label="Task filters" className="mb-6 rounded-lg border border-border bg-card p-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div className="flex flex-col gap-2 xl:col-span-1">
            <Label htmlFor="task-search" className="text-xs text-muted-foreground">
              Search by task ID
            </Label>
            <div className="relative">
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="task-search"
                type="search"
                placeholder="e.g. AV-2041"
                value={filters.query}
                onChange={(event) => update('query', event.target.value)}
                className="pl-9"
              />
            </div>
          </div>
          <FilterSelect
            id="filter-environment"
            label="Environment"
            value={filters.environment}
            onChange={(value) => update('environment', value as FilterValue<Environment>)}
            options={ENVIRONMENTS.map((value) => ({ value, label: ENVIRONMENT_LABELS[value] }))}
          />
          <FilterSelect
            id="filter-capability"
            label="Capability"
            value={filters.capability}
            onChange={(value) => update('capability', value as FilterValue<Capability>)}
            options={CAPABILITIES.map((value) => ({ value, label: CAPABILITY_LABELS[value] }))}
          />
          <FilterSelect
            id="filter-difficulty"
            label="Difficulty"
            value={filters.difficulty}
            onChange={(value) => update('difficulty', value as FilterValue<Difficulty>)}
            options={DIFFICULTIES.map((value) => ({ value, label: DIFFICULTY_LABELS[value] }))}
          />
          <FilterSelect
            id="filter-validation"
            label="Validation status"
            value={filters.validation}
            onChange={(value) => update('validation', value as FilterValue<ValidationStatus>)}
            options={VALIDATION_STATUSES.map((value) => ({ value, label: VALIDATION_LABELS[value] }))}
          />
        </div>
        <div className="mt-4 flex flex-col gap-2 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="flex items-center gap-2 text-sm text-muted-foreground" aria-live="polite">
            <ListFilter aria-hidden className="size-4" />
            {tasks
              ? `Showing ${visibleTasks.length} of ${tasks.length} tasks`
              : 'Loading tasks…'}
          </p>
          {hasActiveFilters && (
            <Button variant="ghost" size="sm" onClick={() => setFilters(EMPTY_FILTERS)} className="w-fit">
              <X aria-hidden className="size-3.5" />
              Clear filters
            </Button>
          )}
        </div>
      </section>

      {error && (
        <ErrorState
          title="Task library could not be loaded"
          message={error.message}
          onRetry={() => void mutate()}
        />
      )}

      {!error && isLoading && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }, (_, index) => (
            <div key={index} className="rounded-lg border border-border bg-card p-4">
              <LoadingPanel rows={3} />
            </div>
          ))}
        </div>
      )}

      {!error && !isLoading && tasks && tasks.length === 0 && (
        <EmptyState
          title="No visual tasks yet"
          description="Generate one synthetic flood-rescue scene to create the first task in the library."
          action={
            <Button variant="outline" size="sm" render={<Link href="/generate" />}>Generate visual task</Button>
          }
        />
      )}

      {!error && !isLoading && tasks && tasks.length > 0 && visibleTasks.length === 0 && (
        <EmptyState
          title="No tasks match these filters"
          description="Adjust or clear the filters to see more tasks."
          action={
            <Button variant="outline" size="sm" onClick={() => setFilters(EMPTY_FILTERS)}>
              Clear filters
            </Button>
          }
        />
      )}

      {!error && visibleTasks.length > 0 && (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Generated visual tasks">
          {visibleTasks.map((task) => (
            <li key={task.id}>
              <TaskCard task={task} />
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

interface FilterSelectProps {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  options: { value: string; label: string }[]
}

function FilterSelect({ id, label, value, onChange, options }: FilterSelectProps) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      <Select value={value} onValueChange={(next) => next && onChange(next)}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All</SelectItem>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
