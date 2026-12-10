import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react'
import { cn } from '../../lib/format'
import { Button, IconButton } from './primitives'

const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** Trap focus inside `ref` while mounted, close on Escape, restore focus on unmount. */
function useModalBehaviour(ref: React.RefObject<HTMLElement>, onClose: () => void) {
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const node = ref.current
    const first = node?.querySelector<HTMLElement>('[data-autofocus]') ?? node?.querySelector<HTMLElement>(FOCUSABLE)
    ;(first ?? node)?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        closeRef.current()
        return
      }
      if (e.key !== 'Tab' || !node) return
      const items = Array.from(node.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.offsetParent !== null || el === document.activeElement)
      if (items.length === 0) return
      const start = items[0]
      const end = items[items.length - 1]
      if (e.shiftKey && document.activeElement === start) {
        e.preventDefault()
        end.focus()
      } else if (!e.shiftKey && document.activeElement === end) {
        e.preventDefault()
        start.focus()
      }
    }
    document.addEventListener('keydown', onKey, true)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey, true)
      document.body.style.overflow = overflow
      previous?.focus?.()
    }
  }, [ref])
}

/* ---------------------------------------------------------------- Dialog */

interface DialogProps {
  title: string
  description?: ReactNode
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
}

export function Dialog({ title, description, onClose, children, footer, size = 'md' }: DialogProps) {
  const ref = useRef<HTMLDivElement>(null)
  const titleId = useId()
  useModalBehaviour(ref, onClose)
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6">
      <div className="absolute inset-0 animate-fade-in bg-sunken/80 backdrop-blur-sm" onClick={onClose} aria-hidden />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cn(
          'relative flex max-h-[92vh] w-full animate-pop-in flex-col rounded-t-2xl border border-line-strong bg-panel shadow-pop outline-none sm:rounded-2xl',
          size === 'sm' && 'sm:max-w-md',
          size === 'md' && 'sm:max-w-xl',
          size === 'lg' && 'sm:max-w-3xl',
        )}
      >
        <div className="flex items-start gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 id={titleId} className="text-base font-semibold text-fg">
              {title}
            </h2>
            {description && <p className="mt-1 text-[13px] leading-relaxed text-fg-3">{description}</p>}
          </div>
          <IconButton label="Close" onClick={onClose} size="sm">
            <X className="h-4 w-4" />
          </IconButton>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
      </div>
    </div>,
    document.body,
  )
}

interface ConfirmProps {
  title: string
  body: ReactNode
  confirmLabel: string
  danger?: boolean
  busy?: boolean
  onConfirm: () => void
  onClose: () => void
}

export function ConfirmDialog({ title, body, confirmLabel, danger, busy, onConfirm, onClose }: ConfirmProps) {
  return (
    <Dialog
      title={title}
      onClose={onClose}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} loading={busy} onClick={onConfirm} data-autofocus>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-sm leading-relaxed text-fg-2">{body}</div>
    </Dialog>
  )
}

/* ------------------------------------------------------------ Side panel */

export function SidePanel({ title, onClose, children, side = 'right', label, width = 'max-w-[440px]' }: { title?: ReactNode; label: string; onClose: () => void; children: ReactNode; side?: 'left' | 'right'; width?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  useModalBehaviour(ref, onClose)
  return createPortal(
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 animate-fade-in bg-sunken/70 backdrop-blur-[2px]" onClick={onClose} aria-hidden />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        tabIndex={-1}
        className={cn(
          'absolute inset-y-0 flex w-full flex-col border-line-strong bg-panel shadow-pop outline-none',
          width,
          side === 'right' ? 'right-0 animate-slide-in border-l' : 'left-0 animate-slide-in-left border-r',
        )}
      >
        {title !== undefined && (
          <div className="flex items-center gap-3 border-b border-line px-4 py-3">
            <div className="min-w-0 flex-1 text-sm font-semibold text-fg">{title}</div>
            <IconButton label="Close" onClick={onClose} size="sm">
              <X className="h-4 w-4" />
            </IconButton>
          </div>
        )}
        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>,
    document.body,
  )
}

/* ------------------------------------------------------------------ Menu */

interface MenuProps {
  /** Renders the trigger; spread `props` on a button. */
  trigger: (props: { onClick: () => void; 'aria-expanded': boolean; 'aria-haspopup': 'menu' }) => ReactNode
  children: (close: () => void) => ReactNode
  align?: 'left' | 'right'
  className?: string
  label: string
}

/** A dropdown anchored to its trigger. Closes on outside click, Escape, or when an item calls `close`. */
export function Menu({ trigger, children, align = 'right', className, label }: MenuProps) {
  const [open, setOpen] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const close = useCallback(() => setOpen(false), [])

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false)
        wrap.current?.querySelector<HTMLElement>('button')?.focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div ref={wrap} className="relative">
      {trigger({ onClick: () => setOpen((v) => !v), 'aria-expanded': open, 'aria-haspopup': 'menu' })}
      {open && (
        <div
          role="menu"
          aria-label={label}
          className={cn(
            'absolute top-full z-40 mt-2 max-h-[min(70vh,560px)] animate-pop-in overflow-y-auto rounded-xl border border-line-strong bg-panel p-1.5 shadow-pop',
            align === 'right' ? 'right-0' : 'left-0',
            className,
          )}
        >
          {children(close)}
        </div>
      )}
    </div>
  )
}

export function MenuItem({ onClick, icon, children, danger, disabled, hint }: { onClick: () => void; icon?: ReactNode; children: ReactNode; danger?: boolean; disabled?: boolean; hint?: ReactNode }) {
  return (
    <button
      type="button"
      role="menuitem"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        danger ? 'text-danger hover:bg-danger/10' : 'text-fg-2 hover:bg-raised hover:text-fg',
      )}
    >
      {icon}
      <span className="min-w-0 flex-1">{children}</span>
      {hint}
    </button>
  )
}

/* ----------------------------------------------------------------- Toast */

type ToastTone = 'ok' | 'error' | 'info'
interface ToastItem {
  id: number
  tone: ToastTone
  title: string
  body?: string
}

const ToastContext = createContext<(toast: Omit<ToastItem, 'id'>) => void>(() => {})

export function useToast() {
  const push = useContext(ToastContext)
  return useMemo(
    () => ({
      ok: (title: string, body?: string) => push({ tone: 'ok', title, body }),
      error: (title: string, body?: string) => push({ tone: 'error', title, body }),
      info: (title: string, body?: string) => push({ tone: 'info', title, body }),
    }),
    [push],
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const counter = useRef(0)
  const push = useCallback((toast: Omit<ToastItem, 'id'>) => {
    const id = ++counter.current
    setItems((list) => [...list.slice(-3), { ...toast, id }])
    window.setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), toast.tone === 'error' ? 8000 : 4500)
  }, [])
  const dismiss = (id: number) => setItems((list) => list.filter((t) => t.id !== id))

  return (
    <ToastContext.Provider value={push}>
      {children}
      {createPortal(
        <div className="pointer-events-none fixed inset-x-0 top-14 z-[70] flex flex-col items-center gap-2 p-3 sm:bottom-0 sm:top-auto sm:items-start sm:p-4" aria-live="polite">
          {items.map((t) => (
            <div
              key={t.id}
              role={t.tone === 'error' ? 'alert' : 'status'}
              className="pointer-events-auto flex w-full max-w-sm animate-rise-in items-start gap-3 rounded-xl border border-line-strong bg-raised p-3.5 shadow-pop"
            >
              {t.tone === 'ok' && <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden />}
              {t.tone === 'error' && <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" aria-hidden />}
              {t.tone === 'info' && <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue" aria-hidden />}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-fg">{t.title}</p>
                {t.body && <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2 [overflow-wrap:anywhere]">{t.body}</p>}
              </div>
              <IconButton label="Dismiss" size="sm" onClick={() => dismiss(t.id)}>
                <X className="h-3.5 w-3.5" />
              </IconButton>
            </div>
          ))}
        </div>,
        document.body,
      )}
    </ToastContext.Provider>
  )
}
