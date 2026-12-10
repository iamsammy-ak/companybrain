import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { cn } from '../lib/format'
import { Card } from './ui/primitives'

/** A titled card holding a list of linked records, used on profile and project pages. */
export function RecordSection({ title, count, children, empty, action, className, testId }: { title: string; count?: number; children?: ReactNode; empty: string; action?: ReactNode; className?: string; testId?: string }) {
  return (
    <Card as="section" className={cn('p-4', className)}>
      <div className="mb-2 flex items-center justify-between gap-2" data-testid={testId}>
        <h2 className="flex items-baseline gap-2 text-[13px] font-semibold text-fg">
          {title}
          {typeof count === 'number' && <span className="tabular text-xs font-normal text-fg-3">{count}</span>}
        </h2>
        {action}
      </div>
      {count === 0 || !children ? <p className="text-[13px] text-fg-3">{empty}</p> : <ul className="-mx-2 divide-y divide-line/60">{children}</ul>}
    </Card>
  )
}

export function RecordRow({ to, title, meta, trailing, body }: { to: string; title: ReactNode; meta?: ReactNode; trailing?: ReactNode; body?: ReactNode }) {
  return (
    <li>
      <Link to={to} className="flex items-start justify-between gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-raised/60">
        <span className="min-w-0">
          <span className="block text-[13.5px] font-medium leading-snug text-fg [overflow-wrap:anywhere]">{title}</span>
          {body && <span className="mt-0.5 line-clamp-2 block text-[13px] leading-relaxed text-fg-3">{body}</span>}
          {meta && <span className="mt-0.5 block text-xs text-fg-3">{meta}</span>}
        </span>
        {trailing && <span className="shrink-0">{trailing}</span>}
      </Link>
    </li>
  )
}
