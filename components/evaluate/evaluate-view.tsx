'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { Controller, useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowRight, Loader2, Play, Send } from 'lucide-react'
import { DemoBanner, DemoBadge, EmptyState, ErrorState, PageIntro, ProviderBadge } from '@/components/common/page-primitives'
import { TaskWorkflowBar } from '@/components/common/task-workflow-bar'
import { EvaluationRunPanel } from '@/components/evaluate/evaluation-run-panel'
import { useEvaluationRun } from '@/components/evaluate/use-evaluation-run'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api/client'
import { useBackendHealth, useModelProviders, useTaskSummaries, useVisualTask } from '@/lib/api/use-backend'
import { CAPABILITY_LABELS } from '@/lib/labels'
import { evaluationFormSchema, type EvaluationFormValues } from '@/lib/schemas'
import type { EvaluationRequest, ProviderStatus } from '@/lib/types'

const DEFAULT_VALUES: EvaluationFormValues = {
  task_id: '',
  model_ids: [],
  question_scope: 'all',
  question_ids: [],
}

export function EvaluateView({ initialTaskId }: { initialTaskId?: string }) {
  const router = useRouter()
  const { source } = useBackendHealth()
  const { models, isLoading: modelsLoading } = useModelProviders()
  const { data: tasks, error: tasksError, isLoading: tasksLoading } = useTaskSummaries()
  const { run, start, reset } = useEvaluationRun()
  const [manualModelId, setManualModelId] = useState('chatgpt-web')
  const [manualModelName, setManualModelName] = useState('ChatGPT (Manual)')
  const [manualResponses, setManualResponses] = useState<Record<string, string>>({})
  const [manualSubmitting, setManualSubmitting] = useState(false)
  const [manualError, setManualError] = useState<string | null>(null)

  const evaluableTasks = (tasks ?? []).filter((task) => task.status === 'completed' && task.question_count > 0)

  const form = useForm<EvaluationFormValues>({
    resolver: zodResolver(evaluationFormSchema),
    defaultValues: {
      ...DEFAULT_VALUES,
      task_id: initialTaskId ?? '',
    },
  })
  const { control, handleSubmit, watch, setValue, formState } = form
  const selectedTaskId = watch('task_id')

  useEffect(() => {
    if (initialTaskId && !selectedTaskId) {
      setValue('task_id', initialTaskId)
    }
  }, [initialTaskId, selectedTaskId, setValue])
  const selectedModelIds = watch('model_ids')
  const questionScope = watch('question_scope')
  const selectedQuestionIds = watch('question_ids')

  const { data: taskDetail, isLoading: questionsLoading } = useVisualTask(selectedTaskId || null)
  const questions = taskDetail?.questions ?? []
  const isRunning = run.phase === 'running'

  const toggleModel = (modelId: string, checked: boolean) => {
    const next = checked ? [...selectedModelIds, modelId] : selectedModelIds.filter((id) => id !== modelId)
    setValue('model_ids', next, { shouldValidate: true })
  }

  const toggleQuestion = (questionId: string, checked: boolean) => {
    const next = checked
      ? [...selectedQuestionIds, questionId]
      : selectedQuestionIds.filter((id) => id !== questionId)
    setValue('question_ids', next, { shouldValidate: true })
  }

  const submit = handleSubmit((values) => {
    const request: EvaluationRequest = {
      task_id: values.task_id,
      model_ids: values.model_ids,
      question_ids: values.question_scope === 'all' ? null : values.question_ids,
    }
    void start(request)
  })

  return (
    <>
      <PageIntro
        source={source}
        description="Run configured vision models against one task's visual questions. Every answer is scored against the stored reference answer, not against another AI model."
      />
      <DemoBanner source={source} />
      {selectedTaskId && (
        <TaskWorkflowBar taskId={selectedTaskId} activeStep="evaluate" isBenchmarkReady={Boolean(taskDetail?.ground_truth_verified && (taskDetail?.questions.length ?? 0) > 0)} />
      )}

      <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="flex flex-col gap-6 xl:col-span-7">
          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">1. Choose a visual task</CardTitle>
              <CardDescription>Only completed tasks with generated questions can be evaluated.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              <Label htmlFor="task-select">Task</Label>
              <Controller
                control={control}
                name="task_id"
                render={({ field }) => (
                  <Select
                    value={field.value}
                    onValueChange={(value) => {
                      field.onChange(value)
                      setValue('question_ids', [])
                      setManualResponses({})
                      setManualError(null)
                    }}
                    disabled={isRunning || tasksLoading}
                  >
                    <SelectTrigger id="task-select" className="w-full" aria-invalid={Boolean(formState.errors.task_id)}>
                      <SelectValue placeholder={tasksLoading ? 'Loading tasks…' : 'Select a task'} />
                    </SelectTrigger>
                    <SelectContent alignItemWithTrigger={false} className="max-h-80">
                      {evaluableTasks.map((task) => (
                        <SelectItem key={task.id} value={task.id}>
                          {task.id} · {CAPABILITY_LABELS[task.capability]} · {task.question_count} questions
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
              {tasksError && <ErrorState title="Tasks could not be loaded" message={tasksError.message} />}
              {!tasksLoading && !tasksError && evaluableTasks.length === 0 && (
                <EmptyState
                  title="No evaluable tasks"
                  description="Generate and validate a task with questions before running an evaluation."
                  action={
                    <Button variant="outline" size="sm" render={<Link href="/generate" />}>Generate visual task</Button>
                  }
                />
              )}
              {formState.errors.task_id && (
                <p role="alert" className="text-xs text-destructive">
                  {formState.errors.task_id.message}
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-card">
            <CardHeader>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <CardTitle className="text-base">2. Select models</CardTitle>
                  <Badge variant="outline" className="border-success/40 bg-success/10 text-success text-[10px]">
                    Free Only
                  </Badge>
                </div>
                {source === 'demo' && <DemoBadge />}
              </div>
              <CardDescription>
                {source === 'demo'
                  ? 'Backend unreachable. The catalogue below is a demo list and no model has been confirmed.'
                  : 'Free-only evaluation is active: only verified zero-cost and free-tier models are selectable.'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {modelsLoading ? (
                <p className="text-sm text-muted-foreground">Checking provider availability…</p>
              ) : models.length === 0 ? (
                <EmptyState
                  title="No vision models configured"
                  description="Add provider credentials to the backend environment, then refresh this page. See Settings for instructions."
                  action={
                    <Button variant="outline" size="sm" render={<Link href="/settings" />}>Open settings</Button>
                  }
                />
              ) : (
                <fieldset className="flex flex-col gap-4" disabled={isRunning}>
                  <legend className="sr-only">Vision models</legend>
                  {(
                    [
                      { key: 'frontier', label: 'Frontier models' },
                      { key: 'mid_tier', label: 'Mid-tier models' },
                      { key: 'lightweight', label: 'Lightweight models' },
                    ] as const
                  ).map((group) => {
                    const groupModels = models.filter(
                      (m) =>
                        !m.is_mock &&
                        m.provider !== 'mock' &&
                        !m.is_exploratory_router &&
                        (m.tier ?? 'mid_tier') === group.key,
                    )
                    if (groupModels.length === 0) return null
                    return (
                      <div key={group.key} className="flex flex-col gap-2">
                        <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                          {group.label}
                        </p>
                        {groupModels.map((model) => {
                          const isFreeAllowed =
                            model.free_tier_status === 'zero_cost_model' ||
                            model.free_tier_status === 'free_tier_account_access'
                          const selectable =
                            isFreeAllowed &&
                            (model.status === 'available' ||
                              model.status === 'api_key_configured_unverified' ||
                              model.status === 'credentials_verified' ||
                              model.status === 'image_inference_verified')
                          const checkboxId = `model-${model.model_id}`
                          const freeLabel =
                            model.free_tier_status === 'zero_cost_model'
                              ? 'Zero-cost model'
                              : model.free_tier_status === 'free_tier_account_access'
                                ? 'Free-tier account access'
                                : model.free_tier_status === 'trial_credits'
                                  ? 'Trial credits'
                                  : model.free_tier_status === 'paid_token_pricing'
                                    ? 'Paid token pricing'
                                    : 'Unknown pricing'
                          return (
                            <div
                              key={model.model_id}
                              className="flex flex-col gap-1.5 rounded-md border border-border px-3 py-2.5"
                            >
                              <div className="flex items-start justify-between gap-3">
                                <div className="flex min-w-0 items-start gap-3">
                                  <Checkbox
                                    id={checkboxId}
                                    className="mt-0.5"
                                    disabled={!selectable}
                                    checked={selectedModelIds.includes(model.model_id)}
                                    onCheckedChange={(checked) => toggleModel(model.model_id, checked === true)}
                                  />
                                  <div className="flex min-w-0 flex-col gap-1">
                                    <Label htmlFor={checkboxId} className="text-sm font-medium">
                                      {model.name}
                                    </Label>
                                    <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                                      <span className="font-mono">{model.provider}</span>
                                      <span>·</span>
                                      <span className="truncate font-mono">{model.model_id}</span>
                                    </div>
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <Badge variant="outline" className="text-[10px]">
                                        {model.supports_image_input !== false ? 'Image input' : 'No image'}
                                      </Badge>
                                      <Badge variant="outline" className="text-[10px]">
                                        {freeLabel}
                                      </Badge>
                                    </div>
                                    {model.pricing_summary && (
                                      <p className="text-[11px] text-muted-foreground">{model.pricing_summary}</p>
                                    )}
                                    {model.rate_limit_summary && (
                                      <p className="text-[11px] text-muted-foreground">{model.rate_limit_summary}</p>
                                    )}
                                    {model.data_use_disclosure && (
                                      <p className="text-[11px] text-warning">{model.data_use_disclosure}</p>
                                    )}
                                  </div>
                                </div>
                                <ProviderBadge
                                  status={source === 'demo' ? ('temporarily_unavailable' as ProviderStatus) : model.status}
                                />
                              </div>
                              {model.status_message && (
                                <p className="pl-7 text-xs text-muted-foreground">{model.status_message}</p>
                              )}
                            </div>
                          )
                        })}
                      </div>
                    )
                  })}

                  {models.some((m) => m.is_exploratory_router) && (
                    <div className="flex flex-col gap-2 border-t border-border pt-3">
                      <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        Optional exploratory router (non-benchmark)
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Dynamic routers select a backend model per request. Actual model IDs are recorded, but outputs are never aggregated as a fixed-model benchmark score.
                      </p>
                      {models
                        .filter((m) => m.is_exploratory_router)
                        .map((model) => {
                          const selectable =
                            model.status === 'available' ||
                            model.status === 'api_key_configured_unverified' ||
                            model.status === 'credentials_verified' ||
                            model.status === 'image_inference_verified'
                          const checkboxId = `model-${model.model_id}`
                          return (
                            <div
                              key={model.model_id}
                              className="flex flex-col gap-1 rounded-md border border-dashed border-border px-3 py-2.5"
                            >
                              <div className="flex items-start justify-between gap-3">
                                <div className="flex min-w-0 items-start gap-3">
                                  <Checkbox
                                    id={checkboxId}
                                    className="mt-0.5"
                                    disabled={!selectable}
                                    checked={selectedModelIds.includes(model.model_id)}
                                    onCheckedChange={(checked) => toggleModel(model.model_id, checked === true)}
                                  />
                                  <div className="flex min-w-0 flex-col gap-0.5">
                                    <Label htmlFor={checkboxId} className="text-sm font-medium">
                                      {model.name}
                                    </Label>
                                    <span className="truncate font-mono text-[11px] text-muted-foreground">
                                      {model.provider} · {model.model_id}
                                    </span>
                                  </div>
                                </div>
                                <ProviderBadge
                                  status={source === 'demo' ? ('temporarily_unavailable' as ProviderStatus) : model.status}
                                />
                              </div>
                              {model.status_message && (
                                <p className="pl-7 text-xs text-muted-foreground">{model.status_message}</p>
                              )}
                            </div>
                          )
                        })}
                    </div>
                  )}

                  {models.some((m) => m.is_mock || m.provider === 'mock') && (
                    <div className="flex flex-col gap-2 border-t border-border pt-3">
                      <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                        Simulated local mock adapters (testing only — not real VLMs)
                      </p>
                      {models
                        .filter((m) => m.is_mock || m.provider === 'mock')
                        .map((model) => {
                          const selectable = model.status === 'available'
                          const checkboxId = `model-${model.model_id}`
                          return (
                            <div
                              key={model.model_id}
                              className="flex items-center justify-between gap-3 rounded-md border border-dashed border-border bg-muted/20 px-3 py-2"
                            >
                              <div className="flex min-w-0 items-center gap-3">
                                <Checkbox
                                  id={checkboxId}
                                  disabled={!selectable}
                                  checked={selectedModelIds.includes(model.model_id)}
                                  onCheckedChange={(checked) => toggleModel(model.model_id, checked === true)}
                                />
                                <div className="flex min-w-0 flex-col">
                                  <Label htmlFor={checkboxId} className="text-sm font-medium">
                                    {model.name}
                                  </Label>
                                  <span className="truncate font-mono text-[11px] text-muted-foreground">
                                    {model.model_id} · Simulated
                                  </span>
                                </div>
                              </div>
                              <Badge variant="outline" className="border-warning/40 text-warning text-[10px]">
                                Simulated
                              </Badge>
                            </div>
                          )
                        })}
                    </div>
                  )}
                </fieldset>
              )}
              {formState.errors.model_ids && (
                <p role="alert" className="mt-2 text-xs text-destructive">
                  {formState.errors.model_ids.message}
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="border-border bg-card">
            <CardHeader>
              <CardTitle className="text-base">3. Select questions</CardTitle>
              <CardDescription>Evaluate every question or only the ones you choose.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <Controller
                control={control}
                name="question_scope"
                render={({ field }) => (
                  <Select
                    value={field.value}
                    onValueChange={(value) => {
                      field.onChange(value)
                      setValue('question_ids', [])
                      setManualResponses({})
                      setManualError(null)
                    }}
                    disabled={isRunning || !selectedTaskId}
                  >
                    <SelectTrigger id="question-scope" className="w-full sm:w-72" aria-label="Question scope">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">All questions{taskDetail ? ` (${taskDetail.questions.length})` : ''}</SelectItem>
                      <SelectItem value="selected">Individual questions</SelectItem>
                    </SelectContent>
                  </Select>
                )}
              />
              {!selectedTaskId && <p className="text-sm text-muted-foreground">Choose a task to see its questions.</p>}
              {selectedTaskId && questionsLoading && <p className="text-sm text-muted-foreground">Loading questions…</p>}
              {selectedTaskId && questionScope === 'selected' && questions.length > 0 && (
                <fieldset className="flex flex-col gap-2" disabled={isRunning}>
                  <legend className="sr-only">Questions to evaluate</legend>
                  {questions.map((question, index) => {
                    const checkboxId = `question-${question.id}`
                    return (
                      <div key={question.id} className="flex items-start gap-3 rounded-md border border-border px-3 py-2.5">
                        <Checkbox
                          id={checkboxId}
                          className="mt-0.5"
                          checked={selectedQuestionIds.includes(question.id)}
                          onCheckedChange={(checked) => toggleQuestion(question.id, checked === true)}
                        />
                        <Label htmlFor={checkboxId} className="flex flex-col gap-0.5 text-sm font-normal">
                          <span className="font-medium">
                            Q{String(index + 1).padStart(2, '0')} · {CAPABILITY_LABELS[question.capability]}
                          </span>
                          <span className="text-muted-foreground">{question.question}</span>
                        </Label>
                      </div>
                    )
                  })}
                </fieldset>
              )}
              {formState.errors.question_ids && (
                <p role="alert" className="text-xs text-destructive">
                  {formState.errors.question_ids.message}
                </p>
              )}
            </CardContent>
          </Card>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-muted-foreground">
              Models are scored against stored reference answers. Each answer is recorded with its execution time.
            </p>
            <Button type="submit" size="lg" disabled={isRunning} className="w-full sm:w-auto">
              {isRunning ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <Play aria-hidden className="size-4" />}
              {isRunning ? 'Running evaluation…' : 'Run Evaluation'}
            </Button>
          </div>
        </div>

        <div className="xl:col-span-5">
          <EvaluationRunPanel run={run} onReset={reset} modelNames={models} />
          {run.phase === 'completed' && run.result && (
            <Button className="mt-4 w-full" render={<Link href={`/evaluations/${encodeURIComponent(run.result.id)}`} />}>
                Open full comparison
                <ArrowRight aria-hidden className="size-4" />
              </Button>
          )}

          {selectedTaskId && questions.length > 0 && source === 'live' && (
            <Card className="mt-6 border-border bg-card">
              <CardHeader>
                <CardTitle className="text-base">Manual external model submission</CardTitle>
                <CardDescription>
                  Submit responses from external interfaces (e.g. ChatGPT or Gemini Web) to score deterministically against reference answers.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="flex flex-col gap-1">
                    <Label htmlFor="manual-model-id" className="text-xs">Model ID</Label>
                    <Input
                      id="manual-model-id"
                      value={manualModelId}
                      onChange={(e) => setManualModelId(e.target.value)}
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <Label htmlFor="manual-model-name" className="text-xs">Display Name</Label>
                    <Input
                      id="manual-model-name"
                      value={manualModelName}
                      onChange={(e) => setManualModelName(e.target.value)}
                    />
                  </div>
                </div>
                {questions.map((q, idx) => (
                  <div key={q.id} className="flex flex-col gap-1">
                    <Label htmlFor={`manual-${q.id}`} className="text-xs text-muted-foreground">
                      Q{String(idx + 1).padStart(2, '0')}: {q.question}
                    </Label>
                    <Input
                      id={`manual-${q.id}`}
                      placeholder="Enter model response…"
                      value={manualResponses[q.id] ?? ''}
                      onChange={(e) =>
                        setManualResponses((prev) => ({ ...prev, [q.id]: e.target.value }))
                      }
                    />
                  </div>
                ))}
                {manualError && (
                  <p role="alert" className="text-xs text-destructive">
                    {manualError}
                  </p>
                )}
                <Button
                  type="button"
                  variant="secondary"
                  disabled={manualSubmitting}
                  onClick={async () => {
                    const filtered = Object.fromEntries(
                      Object.entries(manualResponses).filter(([, v]) => v.trim() !== ''),
                    )
                    if (Object.keys(filtered).length === 0) {
                      setManualError('Enter at least one question response.')
                      return
                    }
                    setManualError(null)
                    setManualSubmitting(true)
                    try {
                      const res = await api.submitManualEvaluation({
                        task_id: selectedTaskId,
                        model_id: manualModelId.trim() || 'manual-external',
                        model_name: manualModelName.trim() || 'Manual External Model',
                        responses: filtered,
                      })
                      router.push(`/evaluations/${encodeURIComponent(res.id)}`)
                    } catch (err) {
                      setManualError(err instanceof Error ? err.message : 'Manual submission failed.')
                    } finally {
                      setManualSubmitting(false)
                    }
                  }}
                >
                  {manualSubmitting ? <Loader2 aria-hidden className="size-4 animate-spin" /> : <Send aria-hidden className="size-4" />}
                  {manualSubmitting ? 'Scoring…' : 'Submit & Score Manual Responses'}
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      </form>
    </>
  )
}
