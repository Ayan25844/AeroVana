import Link from 'next/link'

/** Quadcopter-derived mark: a central body with four rotor rings and a cyan sensor point. */
export function AeroVanaLogo() {
  return (
    <Link href="/" className="group flex items-center gap-3 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring">
      <svg viewBox="0 0 40 40" className="size-9 shrink-0" aria-hidden>
        <rect x="1" y="1" width="38" height="38" rx="9" className="fill-sidebar-accent stroke-sidebar-border" strokeWidth="1" />
        <g className="stroke-primary" fill="none" strokeWidth="1.25">
          <circle cx="11" cy="11" r="4.5" />
          <circle cx="29" cy="11" r="4.5" />
          <circle cx="11" cy="29" r="4.5" />
          <circle cx="29" cy="29" r="4.5" />
          <path d="M14.5 14.5 L18 18 M25.5 14.5 L22 18 M14.5 25.5 L18 22 M25.5 25.5 L22 22" />
        </g>
        <rect x="16" y="16" width="8" height="8" rx="2" className="fill-primary" />
        <circle cx="20" cy="20" r="1.4" className="fill-sidebar-accent" />
      </svg>
      <div className="flex min-w-0 flex-col leading-none">
        <span className="font-mono text-[15px] font-semibold tracking-[0.18em] text-sidebar-foreground group-hover:text-primary">
          AEROVANA
        </span>
        <span className="mt-1.5 text-[11px] tracking-wide text-muted-foreground">Visual task benchmarking</span>
      </div>
    </Link>
  )
}
