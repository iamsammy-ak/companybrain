import { useId } from 'react'
import { cn } from '../lib/format'

/** The CompanyBrain mark: an open ring (the "C") whose ends and centre are linked nodes. */
export function BrandMark({ size = 28, className }: { size?: number; className?: string }) {
  const id = useId()
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" className={cn('shrink-0', className)} aria-hidden>
      <defs>
        <linearGradient id={id} x1="4" y1="2" x2="28" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#9a8bff" />
          <stop offset="1" stopColor="#3f8cff" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill="rgb(var(--raised))" />
      <rect x="0.5" y="0.5" width="31" height="31" rx="7.5" fill="none" stroke="rgb(var(--line-strong))" />
      <path d="M22.4 9.6A9 9 0 1 0 22.4 22.4" fill="none" stroke={`url(#${id})`} strokeWidth="2.6" strokeLinecap="round" />
      <path d="M16 16 22.4 9.6M16 16l6.4 6.4M16 16H9" fill="none" stroke={`url(#${id})`} strokeWidth="1.6" strokeLinecap="round" opacity="0.75" />
      <circle cx="22.4" cy="9.6" r="2.6" fill="#b9aeff" />
      <circle cx="22.4" cy="22.4" r="2.6" fill="#62a6ff" />
      <circle cx="16" cy="16" r="2.8" fill="#fff" />
    </svg>
  )
}

export function Wordmark({ size = 28, className }: { size?: number; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <BrandMark size={size} />
      <span className="text-[15px] font-semibold tracking-[-0.02em] text-fg" style={{ fontSize: Math.round(size * 0.55) }}>
        Company<span className="brand-text">Brain</span>
      </span>
    </span>
  )
}

export const TAGLINE = "Your Organization's Intelligence, Connected."
