'use client'

import Link from 'next/link'
import { NAV_ITEMS, APP_ENVIRONMENT_LABEL, APP_VERSION } from '@/lib/config'
import { cn } from '@/lib/utils'
import { AeroVanaLogo } from '@/components/layout/aerovana-logo'
import { BackendStatus } from '@/components/layout/backend-status'

interface SidebarNavigationProps {
  pathname: string
  onNavigate?: () => void
}

function isActive(pathname: string, href: string): boolean {
  return href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(`${href}/`)
}

export function SidebarNavigation({ pathname, onNavigate }: SidebarNavigationProps) {
  return (
    <div className="flex h-full w-full flex-col">
      <div className="px-5 pt-6 pb-5">
        <AeroVanaLogo />
      </div>

      <nav aria-label="Primary" className="flex-1 overflow-y-auto px-3">
        <ul className="flex flex-col gap-1">
          {NAV_ITEMS.map((item) => {
            const active = isActive(pathname, item.href)
            const Icon = item.icon
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? 'page' : undefined}
                  className={cn(
                    'group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    active
                      ? 'bg-gradient-to-r from-sidebar-accent to-primary/10 text-sidebar-accent-foreground shadow-sm shadow-primary/5'
                      : 'text-sidebar-foreground/75 hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground',
                  )}
                >
                  {active && (
                    <span aria-hidden className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-primary" />
                  )}
                  <Icon aria-hidden className={cn('size-4 shrink-0', active ? 'text-primary' : 'text-muted-foreground group-hover:text-sidebar-foreground')} />
                  <span className="truncate">{item.label}</span>
                </Link>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="flex flex-col gap-3 border-t border-sidebar-border px-5 py-4 text-xs text-muted-foreground">
        <BackendStatus variant="sidebar" />
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
          <dt>Environment</dt>
          <dd className="text-right font-medium text-sidebar-foreground">{APP_ENVIRONMENT_LABEL}</dd>
          <dt>Version</dt>
          <dd className="text-right font-mono text-sidebar-foreground">v{APP_VERSION}</dd>
        </dl>
      </div>
    </div>
  )
}
