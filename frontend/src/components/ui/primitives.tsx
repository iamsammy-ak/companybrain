import { forwardRef, useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { Link, type LinkProps } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { cn, initials } from '../../lib/format'

/* ---------------------------------------------------------------- Button */

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md'

const VARIANT: Record<Variant, string> = {
  primary: 'bg-violet-solid text-white hover:bg-violet-solid/90 active:bg-violet-solid/80 shadow-[0_1px_0_rgb(255_255_255/0.12)_inset]',
  secondary: 'border border-line-strong bg-raised text-fg hover:border-fg-3/60 hover:bg-line/70',
  ghost: 'text-fg-2 hover:bg-raised hover:text-fg',
  danger: 'border border-danger/40 bg-danger/10 text-danger hover:bg-danger/20',
}
const SIZE: Record<Size, string> = {
  sm: 'h-8 gap-1.5 px-2.5 text-[13px]',
  md: 'h-9 gap-2 px-3.5 text-sm',
}

export function buttonClass(variant: Variant = 'secondary', size: Size = 'md', className?: string): string {
  return cn(
    'inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
    VARIANT[variant],
    SIZE[size],
    className,
  )
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  loading?: boolean
  icon?: ReactNode
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'md', loading, icon, className, children, disabled, type = 'button', ...rest },
  ref,
) {
  return (
    <button ref={ref} type={type} className={buttonClass(variant, size, className)} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  )
})

export function LinkButton({ variant = 'secondary', size = 'md', icon, className, children, ...rest }: LinkProps & { variant?: Variant; size?: Size; icon?: ReactNode }) {
  return (
    <Link className={buttonClass(variant, size, className)} {...rest}>
      {icon}
      {children}
    </Link>
  )
}

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string
  size?: Size
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton({ label, size = 'md', className, children, type = 'button', ...rest }, ref) {
  return (
    <button
      ref={ref}
      type={type}
      aria-label={label}
      title={label}
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-lg text-fg-2 transition-colors hover:bg-raised hover:text-fg disabled:cursor-not-allowed disabled:opacity-50',
        size === 'sm' ? 'h-7 w-7' : 'h-9 w-9',
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  )
})

/* ----------------------------------------------------------------- Badge */

export type Tone = 'neutral' | 'violet' | 'blue' | 'ok' | 'warn' | 'danger'

const TONE: Record<Tone, string> = {
  neutral: 'border-line-strong bg-raised text-fg-2',
  violet: 'border-violet/30 bg-violet/10 text-violet',
  blue: 'border-blue/30 bg-blue/10 text-blue',
  ok: 'border-ok/30 bg-ok/10 text-ok',
  warn: 'border-warn/35 bg-warn/10 text-warn',
  danger: 'border-danger/35 bg-danger/10 text-danger',
}

export function Badge({ tone = 'neutral', icon, children, className, title }: { tone?: Tone; icon?: ReactNode; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cn('inline-flex h-[22px] max-w-full shrink-0 items-center gap-1 rounded-md border px-1.5 text-xs font-medium leading-none', TONE[tone], className)}>
      {icon}
      <span className="truncate">{children}</span>
    </span>
  )
}

/* ------------------------------------------------------------------ Card */

export function Card({ className, children, as: Tag = 'div' }: { className?: string; children: ReactNode; as?: 'div' | 'section' | 'article' | 'li' }) {
  return <Tag className={cn('rounded-xl border border-line bg-panel', className)}>{children}</Tag>
}

export function SectionTitle({ children, count, action, className }: { children: ReactNode; count?: number; action?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-h-8 items-center justify-between gap-3', className)}>
      <h2 className="flex items-baseline gap-2 text-sm font-semibold text-fg">
        {children}
        {typeof count === 'number' && <span className="tabular text-xs font-normal text-fg-3">{count}</span>}
      </h2>
      {action}
    </div>
  )
}

/* ----------------------------------------------------------------- Forms */

const CONTROL =
  'w-full rounded-lg border border-line-strong bg-sunken px-3 text-sm text-fg transition-colors hover:border-fg-3/50 focus:border-violet focus:outline-none focus:ring-2 focus:ring-violet/25 disabled:cursor-not-allowed disabled:opacity-60'

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...rest }, ref) {
  return <input ref={ref} className={cn(CONTROL, 'h-9', className)} {...rest} />
})

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...rest }, ref) {
  return <textarea ref={ref} className={cn(CONTROL, 'min-h-[88px] py-2 leading-relaxed', className)} {...rest} />
})

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...rest }, ref) {
  return (
    <select
      ref={ref}
      className={cn(
        CONTROL,
        'h-9 appearance-none bg-[length:16px] bg-[right_0.55rem_center] bg-no-repeat pr-8',
        className,
      )}
      style={{
        backgroundImage:
          "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%238790ad' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")",
      }}
      {...rest}
    >
      {children}
    </select>
  )
})

export function Field({ label, hint, error, children, className }: { label: string; hint?: ReactNode; error?: string | null; children: (id: string) => ReactNode; className?: string }) {
  const id = useId()
  return (
    <div className={cn('min-w-0', className)}>
      <label htmlFor={id} className="mb-1.5 block text-[13px] font-medium text-fg-2">
        {label}
      </label>
      {children(id)}
      {error ? (
        <p className="mt-1.5 text-xs text-danger" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 text-xs text-fg-3">{hint}</p>
      ) : null}
    </div>
  )
}

export function Checkbox({ checked, onChange, children, disabled }: { checked: boolean; onChange: (next: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return (
    <label className={cn('flex cursor-pointer items-start gap-2 text-sm text-fg-2', disabled && 'cursor-not-allowed opacity-60')}>
      <input
        type="checkbox"
        className="mt-0.5 h-4 w-4 shrink-0 rounded border-line-strong bg-sunken accent-[rgb(108,92,231)]"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span className="min-w-0">{children}</span>
    </label>
  )
}

/* --------------------------------------------------------------- Loading */

export function Spinner({ className, label = 'Loading' }: { className?: string; label?: string }) {
  return <Loader2 className={cn('h-4 w-4 animate-spin text-fg-3', className)} role="status" aria-label={label} />
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('skeleton', className)} aria-hidden />
}

/* ------------------------------------------------------------------ Tabs */

export interface TabItem<T extends string> {
  value: T
  label: string
  count?: number
}

export function Tabs<T extends string>({ items, value, onChange, label, className }: { items: TabItem<T>[]; value: T; onChange: (next: T) => void; label: string; className?: string }) {
  return (
    <div role="tablist" aria-label={label} className={cn('flex gap-1 overflow-x-auto border-b border-line', className)}>
      {items.map((item) => {
        const active = item.value === value
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.value)}
            className={cn(
              '-mb-px inline-flex h-10 shrink-0 items-center gap-2 border-b-2 px-3 text-sm font-medium transition-colors',
              active ? 'border-violet text-fg' : 'border-transparent text-fg-3 hover:text-fg',
            )}
          >
            {item.label}
            {typeof item.count === 'number' && (
              <span className={cn('tabular rounded-md px-1.5 py-0.5 text-2xs', active ? 'bg-violet/15 text-violet' : 'bg-raised text-fg-3')}>{item.count}</span>
            )}
          </button>
        )
      })}
    </div>
  )
}

/** Filter chips: a row of toggles where exactly one (or "all") is active. */
export function FilterChip({ active, onClick, children, count, swatch }: { active: boolean; onClick: () => void; children: ReactNode; count?: number; swatch?: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        'inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition-colors',
        active ? 'border-violet/50 bg-violet/15 text-fg' : 'border-line-strong bg-panel text-fg-2 hover:border-fg-3/50 hover:text-fg',
      )}
    >
      {swatch}
      {children}
      {typeof count === 'number' && <span className="tabular text-xs text-fg-3">{count}</span>}
    </button>
  )
}

/* ---------------------------------------------------------------- People */

const AVATAR_TINTS = ['bg-violet/20 text-violet', 'bg-blue/20 text-blue', 'bg-ok/15 text-ok', 'bg-warn/15 text-warn', 'bg-danger/15 text-danger', 'bg-fg-3/20 text-fg-2']

export function Avatar({ name, size = 28, className }: { name: string; size?: number; className?: string }) {
  let hash = 0
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) >>> 0
  return (
    <span
      aria-hidden
      className={cn('inline-flex shrink-0 select-none items-center justify-center rounded-full font-semibold', AVATAR_TINTS[hash % AVATAR_TINTS.length], className)}
      style={{ width: size, height: size, fontSize: Math.max(10, Math.round(size * 0.38)) }}
    >
      {initials(name)}
    </span>
  )
}

/** A compact link to a record (person, project, decision ...) used wherever entities are listed. */
export function EntityChip({ to, icon, children, title }: { to: string; icon?: ReactNode; children: ReactNode; title?: string }) {
  return (
    <Link
      to={to}
      title={title}
      className="inline-flex h-7 max-w-full items-center gap-1.5 rounded-full border border-line-strong bg-raised/60 px-2.5 text-[13px] text-fg-2 transition-colors hover:border-violet/50 hover:text-fg"
    >
      {icon}
      <span className="truncate">{children}</span>
    </Link>
  )
}

export function PersonLink({ person, className }: { person: { id: string; name: string } | null | undefined; className?: string }) {
  if (!person) return <span className="text-fg-3">Unassigned</span>
  return (
    <Link to={`/people/${person.id}`} className={cn('text-fg hover:text-violet hover:underline', className)}>
      {person.name}
    </Link>
  )
}

/** Label / value rows used in detail panels. */
export function MetaList({ items, className }: { items: { label: string; value: ReactNode }[]; className?: string }) {
  return (
    <dl className={cn('grid grid-cols-[minmax(92px,auto)_1fr] gap-x-4 gap-y-2 text-[13px]', className)}>
      {items.map((item) => (
        <div key={item.label} className="contents">
          <dt className="text-fg-3">{item.label}</dt>
          <dd className="min-w-0 text-fg-2 [overflow-wrap:anywhere]">{item.value}</dd>
        </div>
      ))}
    </dl>
  )
}
