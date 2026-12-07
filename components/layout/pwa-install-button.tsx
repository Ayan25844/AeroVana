'use client'

import { useEffect, useState } from 'react'
import { Download, Info } from 'lucide-react'
import { buttonVariants } from '@/components/ui/button'
import {
  Popover,
  PopoverContent,
  PopoverDescription,
  PopoverHeader,
  PopoverTitle,
  PopoverTrigger,
} from '@/components/ui/popover'
import { cn } from '@/lib/utils'

interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>
}

export function PwaInstallButton() {
  const [installPrompt, setInstallPrompt] = useState<InstallPromptEvent | null>(null)
  const [isInstalled, setIsInstalled] = useState(false)
  const [showInstructions, setShowInstructions] = useState(false)
  const [installError, setInstallError] = useState<string | null>(null)

  useEffect(() => {
    const isStandalone = () =>
      window.matchMedia('(display-mode: standalone)').matches ||
      (window.navigator as Navigator & { standalone?: boolean }).standalone === true

    setIsInstalled(isStandalone())

    const handleInstallPrompt = (event: Event) => {
      event.preventDefault()
      setInstallPrompt(event as InstallPromptEvent)
    }
    const handleInstalled = () => {
      setInstallPrompt(null)
      setIsInstalled(true)
    }

    window.addEventListener('beforeinstallprompt', handleInstallPrompt)
    window.addEventListener('appinstalled', handleInstalled)
    return () => {
      window.removeEventListener('beforeinstallprompt', handleInstallPrompt)
      window.removeEventListener('appinstalled', handleInstalled)
    }
  }, [])

  if (isInstalled) return null

  const handleInstall = async () => {
    if (!installPrompt) return
    setInstallPrompt(null)
    try {
      await installPrompt.prompt()
      const choice = await installPrompt.userChoice
      if (choice.outcome === 'accepted') setIsInstalled(true)
    } catch (error: unknown) {
      setInstallError(error instanceof Error ? error.message : 'The browser could not open the install prompt.')
      setShowInstructions(true)
    }
  }

  return (
    <Popover open={showInstructions} onOpenChange={setShowInstructions}>
      {installPrompt ? (
        <button
          type="button"
          onClick={() => void handleInstall()}
          aria-label="Install AeroVana"
          className={cn(buttonVariants({ variant: 'outline', size: 'sm' }), 'gap-1.5 px-2.5 sm:px-3')}
        >
          <Download aria-hidden className="size-4" />
          <span className="hidden sm:inline">Install app</span>
        </button>
      ) : (
        <PopoverTrigger
          type="button"
          aria-label="Install AeroVana"
          className={cn(buttonVariants({ variant: 'outline', size: 'sm' }), 'gap-1.5 px-2.5 sm:px-3')}
        >
          <Download aria-hidden className="size-4" />
          <span className="hidden sm:inline">Install app</span>
        </PopoverTrigger>
      )}
      <PopoverContent align="end" className="w-[min(20rem,calc(100vw-2rem))] border-white/70 bg-white/90 p-4 shadow-xl backdrop-blur-2xl">
        <PopoverHeader>
          <PopoverTitle className="flex items-center gap-2 text-base">
            <Info aria-hidden className="size-4 text-primary" />
            Add AeroVana to your device
          </PopoverTitle>
          <PopoverDescription className="text-sm leading-relaxed">
            Open your browser menu and choose <strong>Install app</strong> or <strong>Add to Home Screen</strong>.
            On iPhone or iPad, tap Share, then Add to Home Screen.
          </PopoverDescription>
          {installError && (
            <p role="alert" className="text-sm text-destructive">
              The install prompt could not be opened: {installError}
            </p>
          )}
        </PopoverHeader>
      </PopoverContent>
    </Popover>
  )
}
