import {
  ChartColumn,
  Crosshair,
  LayoutDashboard,
  LibraryBig,
  Settings,
  Sparkles,
  type LucideIcon,
} from 'lucide-react'

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000/api/v1'
).replace(/\/+$/, '')

export const APP_VERSION = process.env.NEXT_PUBLIC_APP_VERSION ?? '0.1.0'

export const APP_ENVIRONMENT_LABEL = process.env.NEXT_PUBLIC_APP_ENV_LABEL ?? 'Development'

export interface NavItem {
  href: string
  label: string
  icon: LucideIcon
  description: string
}

export const NAV_ITEMS: NavItem[] = [
  { href: '/', label: 'Overview', icon: LayoutDashboard, description: 'Executive summary and pipeline health' },
  { href: '/generate', label: 'Generate Task', icon: Sparkles, description: 'Create one synthetic flood-rescue scene' },
  { href: '/tasks', label: 'Task Library', icon: LibraryBig, description: 'Previously generated visual tasks' },
  { href: '/evaluate', label: 'Evaluate Models', icon: Crosshair, description: 'Benchmark vision models on a task' },
  { href: '/analytics', label: 'Analytics', icon: ChartColumn, description: 'Accuracy across capabilities and models' },
  { href: '/settings', label: 'Settings', icon: Settings, description: 'Providers, backend and configuration' },
]

export const WORKFLOW_STEPS = [
  'Generate Scene',
  'Understand Scene',
  'Generate Questions',
  'Establish Reference Answers',
  'Validate Task',
  'Evaluate AI Models',
  'Analyse Results',
] as const
