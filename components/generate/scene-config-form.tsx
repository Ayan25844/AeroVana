'use client'

import { useEffect, useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { Dices, Loader2, Sparkles, Wand2 } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
import { api } from '@/lib/api/client'
import { useBackendHealth } from '@/lib/api/use-backend'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import {
  CAMERA_LABELS,
  CAPABILITY_LABELS,
  DIFFICULTY_LABELS,
  ENVIRONMENT_LABELS,
  FLOOD_SEVERITY_LABELS,
  WEATHER_LABELS,
} from '@/lib/labels'
import { SCENE_FORM_DEFAULTS, sceneFormSchema, toSceneConfig, type SceneFormValues } from '@/lib/schemas'
import type { BackgroundCatalogItem, BenchmarkDivision, NLPSceneSpecification, SceneConfig } from '@/lib/types'
import {
  BENCHMARK_DIVISIONS,
  CAMERA_PERSPECTIVES,
  CAPABILITIES,
  DIFFICULTIES,
  ENVIRONMENTS,
  FLOOD_SEVERITIES,
  WEATHER_CONDITIONS,
} from '@/lib/types'

const DIVISION_LABELS: Record<BenchmarkDivision, string> = {
  normal: 'Normal (Clear baseline)',
  moderate: 'Moderate (Partial occlusion, mild haze/blur)',
  difficult: 'Difficult (Small target, heavy occlusion, noise/haze)',
}

interface SceneConfigFormProps {
  disabled: boolean
  onSubmit: (config: SceneConfig) => void
}

const MAX_RANDOM_SEED = 2_147_483_647

function optionsFrom<T extends string>(values: readonly T[], labels: Record<T, string>) {
  return values.map((value) => ({ value, label: labels[value] }))
}

export function SceneConfigForm({ disabled, onSubmit }: SceneConfigFormProps) {
  const form = useForm<SceneFormValues>({
    resolver: zodResolver(sceneFormSchema),
    defaultValues: SCENE_FORM_DEFAULTS,
  })
  const { state: backendState } = useBackendHealth()
  const { control, register, handleSubmit, setValue, watch, getValues, formState } = form
  const currentDivision = watch('division')
  const selectedBackgroundId = watch('background_id')

  const [backgrounds, setBackgrounds] = useState<BackgroundCatalogItem[]>([])
  const [backgroundsLoading, setBackgroundsLoading] = useState(false)
  const [backgroundsError, setBackgroundsError] = useState<string | null>(null)
  const [nlpText, setNlpText] = useState('')
  const [nlpSpec, setNlpSpec] = useState<NLPSceneSpecification | null>(null)
  const [nlpLoading, setNlpLoading] = useState(false)
  const [nlpError, setNlpError] = useState<string | null>(null)

  useEffect(() => {
    if (backendState !== 'online') {
      if (backendState === 'offline') {
        setBackgrounds([])
        setValue('background_id', 'auto')
      }
      setBackgroundsError(null)
      setBackgroundsLoading(false)
      return
    }

    let active = true
    setBackgroundsLoading(true)
    setBackgroundsError(null)
    api.listBackgrounds()
      .then((items) => {
        if (!active) return
        setBackgrounds(items)
        const selected = getValues('background_id')
        if (selected !== 'auto' && !items.some((item) => item.background_id === selected)) {
          setValue('background_id', 'auto')
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setBackgroundsError(error instanceof Error ? error.message : 'Curated backgrounds could not be loaded.')
        }
      })
      .finally(() => {
        if (active) setBackgroundsLoading(false)
      })

    return () => {
      active = false
    }
  }, [backendState, getValues, setValue])

  const selectedBackground = backgrounds.find((item) => item.background_id === selectedBackgroundId)

  const handleParseNlp = async () => {
    if (nlpText.trim().length < 5) {
      setNlpError('Enter a natural-language flood-rescue description (at least 5 characters).')
      return
    }
    setNlpError(null)
    setNlpLoading(true)
    try {
      const parsed = await api.parseNlpScene(nlpText.trim(), currentDivision)
      setNlpSpec(parsed)
      if (parsed.environment.setting === 'urban') setValue('environment', 'urban_settlement')
      else if (parsed.environment.setting === 'rural') setValue('environment', 'rural_village')
      if (parsed.environment.weather !== 'unknown') setValue('weather', parsed.environment.weather)
      if (parsed.environment.camera_perspective !== 'unknown') {
        setValue('camera_perspective', parsed.environment.camera_perspective)
      }
      setValue('division', parsed.division)
    } catch (err) {
      setNlpError(err instanceof Error ? err.message : 'Failed to parse description.')
    } finally {
      setNlpLoading(false)
    }
  }

  const submit = handleSubmit((values) =>
    onSubmit({
      ...toSceneConfig(
        values,
        values.background_id !== 'auto' || backgrounds.length > 0 || backgroundsLoading,
      ),
      nlp_spec: nlpSpec,
    }),
  )

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <CardTitle className="text-base">Scene configuration</CardTitle>
        <CardDescription>Each request generates one synthetic scene and its visual task.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="flex flex-col gap-8" aria-describedby="generate-form-note">
          <div className="flex flex-col gap-3 rounded-md border border-border bg-muted/20 p-4">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="nlp-scene-input" className="text-sm font-medium">
                Natural-language scene description (Gemini NLP)
              </Label>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={disabled || nlpLoading}
                onClick={() => void handleParseNlp()}
              >
                {nlpLoading ? <Loader2 aria-hidden className="size-3.5 animate-spin" /> : <Wand2 aria-hidden className="size-3.5" />}
                {nlpLoading ? 'Interpreting…' : 'Interpret with NLP'}
              </Button>
            </div>
            <Textarea
              id="nlp-scene-input"
              rows={3}
              placeholder="e.g. Generate a rural flood-rescue scene with two people stranded on the roof of a partially submerged house and a dog beside them. A rescue boat is approaching from the left."
              value={nlpText}
              onChange={(e) => setNlpText(e.target.value)}
              disabled={disabled || nlpLoading}
            />
            {nlpError && (
              <p role="alert" className="text-xs text-destructive">
                {nlpError}
              </p>
            )}
            {nlpSpec && (
              <div className="mt-2 flex flex-col gap-3 rounded border border-border bg-card p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-foreground">
                    Interpreted Scene Specification ({nlpSpec.parser_model})
                  </span>
                  <span className="font-mono text-muted-foreground">
                    {nlpSpec.entities.length} entity group(s) · {nlpSpec.division}
                  </span>
                </div>
                {nlpSpec.conflicts.length > 0 && (
                  <p className="text-destructive">Conflicts: {nlpSpec.conflicts.join('; ')}</p>
                )}
                {nlpSpec.ambiguities.length > 0 && (
                  <p className="text-amber-500">Ambiguities: {nlpSpec.ambiguities.join('; ')}</p>
                )}
                <div className="flex flex-col gap-2">
                  {nlpSpec.entities.map((ent, idx) => (
                    <div key={`${ent.instance_id}-${idx}`} className="grid grid-cols-1 gap-2 rounded border border-border/70 p-2 sm:grid-cols-4">
                      <SelectField
                        id={`nlp-cls-${idx}`}
                        value={ent.entity_class}
                        onValueChange={(val) =>
                          setNlpSpec((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  entities: prev.entities.map((e, i) =>
                                    i === idx ? { ...e, entity_class: val as typeof ent.entity_class } : e,
                                  ),
                                }
                              : prev,
                          )
                        }
                        options={[
                          { value: 'human', label: 'Human' },
                          { value: 'animal', label: 'Animal' },
                          { value: 'rescue_vessel', label: 'Rescue vessel' },
                          { value: 'rescue_vehicle', label: 'Rescue vehicle' },
                        ]}
                      />
                      <Input
                        type="number"
                        min={1}
                        max={20}
                        value={ent.quantity}
                        aria-label="Entity quantity"
                        onChange={(e) => {
                          const qty = Math.max(1, Number(e.target.value) || 1)
                          setNlpSpec((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  entities: prev.entities.map((item, i) =>
                                    i === idx ? { ...item, quantity: qty } : item,
                                  ),
                                }
                              : prev,
                          )
                        }}
                      />
                      <Input
                        value={ent.situation}
                        aria-label="Entity situation"
                        onChange={(e) =>
                          setNlpSpec((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  entities: prev.entities.map((item, i) =>
                                    i === idx ? { ...item, situation: e.target.value } : item,
                                  ),
                                }
                              : prev,
                          )
                        }
                      />
                      <SelectField
                        id={`nlp-occ-${idx}`}
                        value={ent.occlusion}
                        onValueChange={(val) =>
                          setNlpSpec((prev) =>
                            prev
                              ? {
                                  ...prev,
                                  entities: prev.entities.map((item, i) =>
                                    i === idx ? { ...item, occlusion: val as typeof ent.occlusion } : item,
                                  ),
                                }
                              : prev,
                          )
                        }
                        options={[
                          { value: 'none', label: 'Occlusion: None' },
                          { value: 'partial', label: 'Occlusion: Partial' },
                          { value: 'heavy', label: 'Occlusion: Heavy' },
                          { value: 'uncertain', label: 'Occlusion: Uncertain' },
                        ]}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <fieldset disabled={disabled} className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <legend className="sr-only">Scene setting</legend>
            <FormField label="Environment" htmlFor="environment">
              <Controller
                control={control}
                name="environment"
                render={({ field }) => (
                  <SelectField
                    id="environment"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(ENVIRONMENTS, ENVIRONMENT_LABELS)}
                  />
                )}
              />
            </FormField>
            <FormField label="Flood severity" htmlFor="flood_severity">
              <Controller
                control={control}
                name="flood_severity"
                render={({ field }) => (
                  <SelectField
                    id="flood_severity"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(FLOOD_SEVERITIES, FLOOD_SEVERITY_LABELS)}
                  />
                )}
              />
            </FormField>
            <FormField label="Weather" htmlFor="weather">
              <Controller
                control={control}
                name="weather"
                render={({ field }) => (
                  <SelectField
                    id="weather"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(WEATHER_CONDITIONS, WEATHER_LABELS)}
                  />
                )}
              />
            </FormField>
            <FormField label="Camera perspective" htmlFor="camera_perspective">
              <Controller
                control={control}
                name="camera_perspective"
                render={({ field }) => (
                  <SelectField
                    id="camera_perspective"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(CAMERA_PERSPECTIVES, CAMERA_LABELS)}
                  />
                )}
              />
            </FormField>
          </fieldset>

          <fieldset disabled={disabled} className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <legend className="mb-3 text-sm font-semibold text-foreground">Evaluation target</legend>
            <FormField label="Visual capability to evaluate" htmlFor="capability">
              <Controller
                control={control}
                name="capability"
                render={({ field }) => (
                  <SelectField
                    id="capability"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(CAPABILITIES, CAPABILITY_LABELS)}
                  />
                )}
              />
            </FormField>
            <FormField label="Difficulty" htmlFor="difficulty">
              <Controller
                control={control}
                name="difficulty"
                render={({ field }) => (
                  <SelectField
                    id="difficulty"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(DIFFICULTIES, DIFFICULTY_LABELS)}
                  />
                )}
              />
            </FormField>
          </fieldset>

          <fieldset disabled={disabled} className="flex flex-col gap-5">
            <legend className="mb-3 text-sm font-semibold text-foreground">Optional details</legend>
            <FormField
              label="Additional scene instructions"
              htmlFor="additional_instructions"
              hint={`${form.watch('additional_instructions').length}/500`}
              error={formState.errors.additional_instructions?.message}
            >
              <Textarea
                id="additional_instructions"
                rows={3}
                placeholder="For example: two rescue boats near the church, one vehicle partly submerged."
                aria-invalid={Boolean(formState.errors.additional_instructions)}
                {...register('additional_instructions')}
              />
            </FormField>
            <FormField
              label="Curated background"
              htmlFor="background_id"
              hint={
                backgroundsLoading || backendState === 'checking'
                  ? 'Loading catalog…'
                  : backendState === 'offline'
                    ? 'Unavailable in demo mode'
                    : `${backgrounds.length} available`
              }
            >
              <Controller
                control={control}
                name="background_id"
                render={({ field }) => (
                  <SelectField
                    id="background_id"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={[
                      { value: 'auto', label: 'Automatic selection' },
                      ...backgrounds.map((background) => ({
                        value: background.background_id,
                        label: `${background.environment_suggestion ?? background.environment_type} · ${background.camera_view_suggestion ?? background.camera_view} · ${background.original_filename}`,
                      })),
                    ]}
                  />
                )}
              />
            </FormField>
            {backgroundsError && (
              <p role="alert" className="text-xs text-destructive">
                {backgroundsError} This run will use procedural scene generation unless you selected a background.
              </p>
            )}
            {backendState === 'online' && !backgroundsLoading && backgrounds.length === 0 && !backgroundsError && (
              <p role="status" className="text-xs text-muted-foreground">
                No eligible curated backgrounds are installed. Automatic mode will use the procedural scene renderer.
              </p>
            )}
            {selectedBackground && (
              <div className="flex items-center gap-3 rounded-md border border-border bg-background/70 p-3 md:col-span-2 motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-1 motion-safe:duration-300">
                <img
                  src={api.backgroundImageUrl(selectedBackground.background_id)}
                  alt={`Preview of curated flood background ${selectedBackground.original_filename}`}
                  className="h-20 w-32 shrink-0 rounded-md border border-border object-cover"
                />
                <div className="min-w-0 text-xs text-muted-foreground">
                  <p className="truncate font-medium text-foreground">{selectedBackground.original_filename}</p>
                  <p>{selectedBackground.width} × {selectedBackground.height} · {selectedBackground.source_dataset}</p>
                  <p>Vetted background; scene targets are composed independently.</p>
                </div>
              </div>
            )}
            <FormField
              label="Reproducibility seed"
              htmlFor="seed"
              hint="Leave blank for a random seed"
              error={formState.errors.seed?.message}
            >
              <div className="flex gap-2">
                <Input
                  id="seed"
                  inputMode="numeric"
                  placeholder="e.g. 20417"
                  aria-invalid={Boolean(formState.errors.seed)}
                  className="font-mono"
                  {...register('seed')}
                />
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    setValue('seed', String(Math.floor(Math.random() * MAX_RANDOM_SEED)), {
                      shouldValidate: true,
                    })
                  }
                  aria-label="Fill a random seed"
                >
                  <Dices aria-hidden className="size-4" />
                  <span className="hidden sm:inline">Random</span>
                </Button>
              </div>
            </FormField>

            <FormField label="Benchmark division" htmlFor="division">
              <Controller
                control={control}
                name="division"
                render={({ field }) => (
                  <SelectField
                    id="division"
                    value={field.value}
                    onValueChange={field.onChange}
                    options={optionsFrom(BENCHMARK_DIVISIONS, DIVISION_LABELS)}
                  />
                )}
              />
            </FormField>

            <div className="md:col-span-2 rounded-md border border-border bg-muted/20 px-4 py-3 text-xs text-muted-foreground">
              Choose a vetted AIFloodSense background or let AeroVana select one deterministically from the seed. If the curated catalog is unavailable, the procedural renderer keeps generation available. Generated targets require annotation verification before definitive scoring.
            </div>
          </fieldset>

          <div className="flex flex-col gap-3 border-t border-border pt-6 sm:flex-row sm:items-center sm:justify-between">
            <p id="generate-form-note" className="text-xs text-muted-foreground">
              Generation runs one scene through image rendering, ground truth, questions and validation.
            </p>
            <Button type="submit" size="lg" disabled={disabled} className="w-full sm:w-auto">
              {disabled ? (
                <Loader2 aria-hidden className="size-4 animate-spin" />
              ) : (
                <Sparkles aria-hidden className="size-4" />
              )}
              {disabled ? 'Generating…' : 'Generate Visual Task'}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

interface FormFieldProps {
  label: string
  htmlFor: string
  hint?: string
  error?: string
  children: React.ReactNode
}

function FormField({ label, htmlFor, hint, error, children }: FormFieldProps) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2">
        <Label htmlFor={htmlFor} className="text-sm font-medium">
          {label}
        </Label>
        {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
      </div>
      {children}
      {error && (
        <p role="alert" className="text-xs text-destructive">
          {error}
        </p>
      )}
    </div>
  )
}

interface SelectFieldProps {
  id: string
  value: string
  onValueChange: (value: string) => void
  options: { value: string; label: string }[]
}

function SelectField({ id, value, onValueChange, options }: SelectFieldProps) {
  return (
    <Select value={value} onValueChange={(next) => next && onValueChange(next)}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
