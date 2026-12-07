'use client'

import { useState } from 'react'
import { KeyRound, Loader2, RefreshCw, ShieldCheck } from 'lucide-react'
import { DemoBanner, EmptyState, PageIntro, ProviderBadge } from '@/components/common/page-primitives'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { API_BASE_URL, APP_ENVIRONMENT_LABEL, APP_VERSION } from '@/lib/config'
import { api } from '@/lib/api/client'
import { useBackendHealth, useModelProviders } from '@/lib/api/use-backend'
import { formatDateTime } from '@/lib/format'
import { PIPELINE_COMPONENT_LABELS, PIPELINE_STATUS_LABELS, PROVIDER_STATUS_LABELS } from '@/lib/labels'
import type { OpenRouterKeyDiagnostic, PipelineStatusEntry } from '@/lib/types'

const OPENROUTER_DIAGNOSTIC_LABELS: Record<OpenRouterKeyDiagnostic['status'], string> = {
  api_key_missing: 'Key not configured',
  credentials_verified: 'Credentials verified',
  auth_error: 'Authentication failed',
  temporarily_unavailable: 'Temporarily unavailable',
}

export function SettingsView() {
  const { state, source, health, error, refresh } = useBackendHealth()
  const { models } = useModelProviders()
  const [diagnostic, setDiagnostic] = useState<OpenRouterKeyDiagnostic | null>(null)
  const [diagnosticLoading, setDiagnosticLoading] = useState(false)
  const [diagnosticError, setDiagnosticError] = useState<string | null>(null)

  const checkOpenRouterKey = async () => {
    setDiagnosticLoading(true)
    setDiagnosticError(null)
    setDiagnostic(null)
    try {
      setDiagnostic(await api.diagnoseOpenRouterKey())
    } catch (diagnosticFailure) {
      setDiagnosticError(diagnosticFailure instanceof Error ? diagnosticFailure.message : 'Credential check failed.')
    } finally {
      setDiagnosticLoading(false)
    }
  }

  return (
    <>
      <PageIntro
        source={source}
        description="Connection, provider and pipeline configuration. Secrets are never shown or stored in the browser."
        actions={
          <Button variant="outline" size="sm" onClick={refresh}>
            <RefreshCw aria-hidden className="size-4" />
            Check connection
          </Button>
        }
      />
      <DemoBanner source={source} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card className="border-border bg-card">
          <CardHeader>
            <CardTitle className="text-base">Backend</CardTitle>
            <CardDescription>Connection to the AeroVana API.</CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="flex flex-col gap-3 text-sm">
              <SettingRow label="API connectivity" value={state === 'online' ? 'Connected' : state === 'offline' ? 'Unreachable' : 'Checking'} />
              <SettingRow label="API base URL" value={API_BASE_URL} mono />
              <SettingRow label="Health status" value={health?.status ?? 'Unknown'} />
              <SettingRow label="Backend version" value={health?.version ?? 'Unknown'} />
              <SettingRow label="Backend environment" value={health?.environment ?? 'Unknown'} />
              <SettingRow label="Frontend version" value={APP_VERSION} />
              <SettingRow label="Frontend environment" value={APP_ENVIRONMENT_LABEL} />
              {error && <SettingRow label="Last error" value={error.message} />}
            </dl>
          </CardContent>
        </Card>

        <Card className="border-border bg-card">
          <CardHeader>
            <CardTitle className="text-base">Image generation</CardTitle>
            <CardDescription>Rendering provider used to produce scene images.</CardDescription>
          </CardHeader>
          <CardContent>
            {health ? (
              <dl className="flex flex-col gap-3 text-sm">
                <SettingRow label="Active rendering provider" value={health.image_provider.name} />
                <SettingRow label="Model" value={health.image_provider.model ?? 'Not applicable'} mono={Boolean(health.image_provider.model)} />
                <div className="flex items-center justify-between gap-4">
                  <dt className="text-muted-foreground">Provider health</dt>
                  <dd>
                    <ProviderBadge status={health.image_provider.status} />
                  </dd>
                </div>
                {health.image_provider.status_message && (
                  <p className="text-xs text-muted-foreground">{health.image_provider.status_message}</p>
                )}
              </dl>
            ) : (
              <EmptyState title="Provider unknown" description="Image provider status is available once the backend is connected." />
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-card xl:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">Vision model providers</CardTitle>
            <CardDescription>
              Models are listed as available only when the backend has confirmed them.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {models.length === 0 ? (
              <EmptyState title="No vision models configured" description="No multimodal providers are reported by the backend." />
            ) : (
              <ul className="divide-y divide-border rounded-md border border-border">
                {models.map((model) => (
                  <li key={model.model_id} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex min-w-0 flex-col">
                      <span className="text-sm font-medium">{model.name}</span>
                      <span className="font-mono text-xs text-muted-foreground">{model.model_id}</span>
                      {model.status_message && <span className="text-xs text-muted-foreground">{model.status_message}</span>}
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline" className="text-[11px]">
                        {model.provider}
                      </Badge>
                      <ProviderBadge status={model.status} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-card xl:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">OpenRouter credential check</CardTitle>
            <CardDescription>
              Verify the backend-configured key on demand. The backend performs the check; the credential is never returned to this page.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col items-start gap-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void checkOpenRouterKey()}
              disabled={state !== 'online' || diagnosticLoading}
            >
              {diagnosticLoading
                ? <Loader2 aria-hidden className="size-4 animate-spin" />
                : diagnostic?.authenticated
                  ? <ShieldCheck aria-hidden className="size-4" />
                  : <KeyRound aria-hidden className="size-4" />}
              {diagnosticLoading ? 'Checking credentials…' : 'Verify OpenRouter credentials'}
            </Button>
            {diagnostic && (
              <div role="status" aria-live="polite" className="flex flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    variant={
                      diagnostic.status === 'credentials_verified'
                        ? 'secondary'
                        : diagnostic.status === 'temporarily_unavailable'
                          ? 'outline'
                          : 'destructive'
                    }
                  >
                    {OPENROUTER_DIAGNOSTIC_LABELS[diagnostic.status]}
                  </Badge>
                  {diagnostic.http_status !== null && (
                    <span className="font-mono text-xs text-muted-foreground">HTTP {diagnostic.http_status}</span>
                  )}
                </div>
                <p className="text-sm text-muted-foreground">{diagnostic.detail}</p>
              </div>
            )}
            {diagnosticError && <p role="alert" className="text-sm text-destructive">{diagnosticError}</p>}
          </CardContent>
        </Card>

        <Card className="border-border bg-card xl:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">Pipeline components</CardTitle>
            <CardDescription>Status of each stage in the generate-to-evaluate workflow.</CardDescription>
          </CardHeader>
          <CardContent>
            {health && health.pipeline.length > 0 ? (
              <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-6">
                {health.pipeline.map((entry) => (
                  <li key={entry.component}>
                    <PipelineItem entry={entry} />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No pipeline status" description="Pipeline status is reported by the backend health endpoint." />
            )}
          </CardContent>
        </Card>

        <Card className="border-border bg-card xl:col-span-2">
          <CardHeader>
            <CardTitle className="text-base">Configure providers</CardTitle>
            <CardDescription>Credentials are read by the backend only.</CardDescription>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-muted-foreground">
            <ol className="list-decimal space-y-2 pl-5">
              <li>Set provider credentials as environment variables on the AeroVana backend service, not in this frontend.</li>
              <li>Set <span className="font-mono text-foreground">NEXT_PUBLIC_API_BASE_URL</span> in this app only to point at the backend URL.</li>
              <li>Restart the backend, then use Check connection above. Providers appear as available only after the backend confirms them.</li>
            </ol>
          </CardContent>
        </Card>
      </div>
    </>
  )
}

function SettingRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex flex-col gap-1 border-b border-border/60 pb-2 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={mono ? 'font-mono text-xs break-all' : 'text-right'}>{value}</dd>
    </div>
  )
}

function PipelineItem({ entry }: { entry: PipelineStatusEntry }) {
  return (
    <div className="flex h-full flex-col gap-2 rounded-md border border-border p-3">
      <span className="text-sm font-medium">{PIPELINE_COMPONENT_LABELS[entry.component]}</span>
      <Badge variant="outline" className="w-fit text-[11px]">
        {PIPELINE_STATUS_LABELS[entry.status]}
      </Badge>
      {entry.last_run_at && <span className="text-xs text-muted-foreground">Last run {formatDateTime(entry.last_run_at)}</span>}
      {entry.message && <span className="text-xs text-muted-foreground">{entry.message}</span>}
    </div>
  )
}
