import Link from 'next/link'
import { Menu } from 'lucide-react'
import { BackendStatus } from '@/components/layout/backend-status'
import { NotificationsPopover } from '@/components/layout/notifications-popover'
import { PwaInstallButton } from '@/components/layout/pwa-install-button'
import { Button } from '@/components/ui/button'
import type { RouteInfo } from '@/lib/navigation'

interface AppHeaderProps {
  route: RouteInfo
  onOpenNavigation: () => void
}

export function AppHeader({ route, onOpenNavigation }: AppHeaderProps) {
  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center gap-3 border-b border-border/80 bg-background/70 px-4 backdrop-blur-xl md:px-8">
      <Button
        type="button"
        variant="ghost"
        size="icon"
        onClick={onOpenNavigation}
        className="lg:hidden"
        aria-label="Open navigation"
      >
        <Menu aria-hidden className="size-5" />
      </Button>

      <div className="flex min-w-0 flex-1 flex-col justify-center">
        <nav aria-label="Breadcrumb" className="hidden sm:block">
          <ol className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <li>
              <Link href="/" className="rounded-sm outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
                AeroVana
              </Link>
            </li>
            {route.crumbs.map((crumb, index) => (
              <li key={`${crumb.label}-${index}`} className="flex min-w-0 items-center gap-1.5">
                <span aria-hidden>/</span>
                {crumb.href ? (
                  <Link
                    href={crumb.href}
                    className="truncate rounded-sm outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {crumb.label}
                  </Link>
                ) : (
                  <span className="truncate font-mono text-foreground/80" aria-current="page">
                    {crumb.label}
                  </span>
                )}
              </li>
            ))}
          </ol>
        </nav>
        <h1 className="truncate text-lg font-semibold tracking-tight md:text-xl">{route.title}</h1>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <div className="hidden md:block">
          <BackendStatus variant="header" />
        </div>
        <PwaInstallButton />
        <NotificationsPopover />
      </div>
    </header>
  )
}
