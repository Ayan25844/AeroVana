'use client'

import { useState } from 'react'
import { usePathname } from 'next/navigation'
import { AppHeader } from '@/components/layout/app-header'
import { SidebarNavigation } from '@/components/layout/sidebar-navigation'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { describeRoute } from '@/lib/navigation'

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const route = describeRoute(pathname)

  return (
    <div className="app-shell flex min-h-dvh text-foreground">
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 border-r border-sidebar-border bg-sidebar backdrop-blur-2xl lg:flex">
        <SidebarNavigation pathname={pathname} />
      </aside>

      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-72 border-sidebar-border bg-sidebar p-0 text-sidebar-foreground backdrop-blur-2xl">
          <SheetHeader className="sr-only">
            <SheetTitle>Navigation</SheetTitle>
            <SheetDescription>Primary AeroVana navigation</SheetDescription>
          </SheetHeader>
          <SidebarNavigation pathname={pathname} onNavigate={() => setMobileNavOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader route={route} onOpenNavigation={() => setMobileNavOpen(true)} />
        <main id="main-content" className="flex-1 px-4 py-6 md:px-8 md:py-9">
          <div className="mx-auto w-full max-w-[88rem]">{children}</div>
        </main>
      </div>
    </div>
  )
}
