'use client'

import { useState } from 'react'
import { ImageOff } from 'lucide-react'
import { cn } from '@/lib/utils'

interface SceneImageProps {
  src: string | null | undefined
  alt: string
  className?: string
  imageClassName?: string
  /** Fallback copy shown when no image URL is available or it fails to load. */
  missingLabel?: string
  children?: React.ReactNode
}

/**
 * Scene thumbnail or preview. Missing or broken image URLs render an explicit
 * placeholder instead of a broken-image icon. Error state is tracked per source
 * so a corrected URL is shown without a remount.
 */
export function SceneImage({ src, alt, className, imageClassName, missingLabel = 'Image unavailable', children }: SceneImageProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const unavailable = !src || failedSrc === src

  return (
    <div className={cn('relative overflow-hidden bg-muted', className)}>
      {unavailable ? (
        <div className="flex h-full w-full flex-col items-center justify-center gap-2 text-muted-foreground">
          <ImageOff aria-hidden className="size-6" />
          <span className="text-xs">{missingLabel}</span>
        </div>
      ) : (
        // eslint-disable-next-line @next/next/no-img-element -- scene URLs come from the backend at runtime
        <img
          src={src}
          alt={alt}
          onError={() => setFailedSrc(src)}
          className={cn('h-full w-full object-cover', imageClassName)}
        />
      )}
      {children}
    </div>
  )
}
