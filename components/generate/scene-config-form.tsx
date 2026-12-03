'use client'

import { zodResolver } from '@hookform/resolvers/zod'
import { Dices, Loader2, Sparkles } from 'lucide-react'
import { Controller, useForm } from 'react-hook-form'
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
import type { SceneConfig } from '@/lib/types'
import { CAMERA_PERSPECTIVES, CAPABILITIES, DIFFICULTIES, ENVIRONMENTS, FLOOD_SEVERITIES, WEATHER_CONDITIONS } from '@/lib/types'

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
  const { control, register, handleSubmit, setValue, formState } = form

  const submit = handleSubmit((values) => onSubmit(toSceneConfig(values)))

  return (
    <Card className="border-border bg-card">
      <CardHeader>
        <CardTitle className="text-base">Scene configuration</CardTitle>
        <CardDescription>Each request generates one synthetic scene and its visual task.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="flex flex-col gap-8" aria-describedby="generate-form-note">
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
