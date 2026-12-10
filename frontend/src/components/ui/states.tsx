import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, EyeOff, RotateCw } from 'lucide-react'
import { ApiError, errorMessage } from '../../api/client'
import { cn } from '../../lib/format'
import { Button, Skeleton, buttonClass } from './primitives'

export function PageHeader({ title, description, actions, children }: { title: string; description?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-5">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 max-w-3xl">
          <h1 className="text-[22px] font-semibold leading-tight text-fg">{title}</h1>
          {description && <p className="mt-1.5 text-sm leading-relaxed text-fg-3">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </header>
  )
}

export function Page({ children, className, wide }: { children: ReactNode; className?: string; wide?: boolean }) {
  return <div className={cn('mx-auto w-full px-4 py-6 sm:px-6 lg:px-8', wide ? 'max-w-[1560px]' : 'max-w-[1320px]', className)}>{children}</div>
}

export function EmptyState({ icon, title, body, action, className }: { icon?: ReactNode; title: string; body?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-col items-center justify-center rounded-xl border border-dashed border-line-strong px-6 py-12 text-center', className)}>
      {icon && <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-raised text-fg-3">{icon}</div>}
      <p className="text-sm font-medium text-fg">{title}</p>
      {body && <p className="mt-1.5 max-w-md text-[13px] leading-relaxed text-fg-3">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/** A hidden record answers 404 like a missing one, so the wording covers both. */
export function NotFoundState({ what = 'This record', backTo, backLabel }: { what?: string; backTo?: string; backLabel?: string }) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-6 py-20 text-center" role="alert">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-line-strong bg-raised text-fg-3">
        <EyeOff className="h-5 w-5" aria-hidden />
      </div>
      <h1 className="text-lg font-semibold text-fg">Not found or not available to you</h1>
      <p className="mt-2 text-sm leading-relaxed text-fg-3">
        {what} does not exist, or your role does not include access to it. CompanyBrain gives the same answer in both cases.
      </p>
      {backTo && (
        <Link to={backTo} className={buttonClass('secondary', 'md', 'mt-5')}>
          {backLabel ?? 'Go back'}
        </Link>
      )}
    </div>
  )
}

export function ErrorState({ error, onRetry, what, backTo, backLabel, compact }: { error: unknown; onRetry?: () => void; what?: string; backTo?: string; backLabel?: string; compact?: boolean }) {
  if (error instanceof ApiError && error.status === 404) return <NotFoundState what={what} backTo={backTo} backLabel={backLabel} />
  const forbidden = error instanceof ApiError && error.status === 403
  return (
    <div className={cn('flex flex-col items-center rounded-xl border border-danger/25 bg-danger/5 px-6 text-center', compact ? 'py-6' : 'py-12')} role="alert">
      <AlertTriangle className="mb-3 h-5 w-5 text-danger" aria-hidden />
      <p className="text-sm font-medium text-fg">{forbidden ? 'Your role does not allow this' : 'This could not be loaded'}</p>
      <p className="mt-1.5 max-w-md text-[13px] leading-relaxed text-fg-2">{errorMessage(error)}</p>
      {onRetry && !forbidden && (
        <Button className="mt-4" size="sm" icon={<RotateCw className="h-3.5 w-3.5" />} onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function LoadingRows({ rows = 6, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('space-y-2.5', className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-11 w-full" />
      ))}
    </div>
  )
}

export function LoadingCards({ count = 6, className, height = 'h-36' }: { count?: number; className?: string; height?: string }) {
  return (
    <div className={cn('grid gap-3 sm:grid-cols-2 xl:grid-cols-3', className)} role="status" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} className={cn('w-full rounded-xl', height)} />
      ))}
    </div>
  )
}

/** Inline form error under a dialog body. */
export function FormError({ error }: { error: unknown }) {
  if (!error) return null
  return (
    <p className="flex items-start gap-2 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-[13px] leading-relaxed text-danger" role="alert">
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <span className="[overflow-wrap:anywhere]">{errorMessage(error)}</span>
    </p>
  )
}
