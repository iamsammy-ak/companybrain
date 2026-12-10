// Status vocabulary of the product. The label text always comes from the API; this file only decides the look.
import { AlertTriangle, Archive, Building2, CheckCircle2, CircleDashed, CircleSlash2, Copy, FlaskConical, Globe2, History, Loader2, Lock, PackageCheck, ShieldAlert, Users, XCircle } from 'lucide-react'
import { cn, humanize } from '../lib/format'
import { Badge, type Tone } from './ui/primitives'

/* ------------------------------------------------------ Data source state */

interface SourceLook {
  wrap: string
  icon: typeof CheckCircle2
  fallback: string
}

// Connected, Simulated and Not connected differ in fill, border style, icon and wording,
// so they stay distinguishable without colour.
const SOURCE_LOOK: Record<string, SourceLook> = {
  connected: { wrap: 'border-ok/60 bg-ok/20 text-ok', icon: CheckCircle2, fallback: 'Connected' },
  simulated: { wrap: 'border-dashed border-warn/70 bg-warn/10 text-warn', icon: FlaskConical, fallback: 'Simulated' },
  not_connected: { wrap: 'border-line-strong bg-transparent text-fg-3', icon: CircleSlash2, fallback: 'Not connected' },
  built_in: { wrap: 'border-blue/40 bg-blue/10 text-blue', icon: PackageCheck, fallback: 'Built in' },
  error: { wrap: 'border-danger/50 bg-danger/10 text-danger', icon: XCircle, fallback: 'Error' },
}

export function sourceStatusKind(status: string): 'connected' | 'simulated' | 'not_connected' | 'built_in' | 'error' {
  return status in SOURCE_LOOK ? (status as 'connected') : 'not_connected'
}

/** The state of a data source. `label` is the backend's `status_label`. */
export function SourceStatusBadge({ status, label, size = 'md' }: { status: string; label?: string; size?: 'sm' | 'md' }) {
  const kind = sourceStatusKind(status)
  const look = SOURCE_LOOK[kind]
  const Icon = look.icon
  return (
    <span
      data-testid="source-status"
      data-status={kind}
      className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-full border font-semibold', size === 'sm' ? 'h-6 px-2 text-xs' : 'h-7 px-2.5 text-[13px]', look.wrap)}
    >
      <Icon className={size === 'sm' ? 'h-3.5 w-3.5' : 'h-4 w-4'} aria-hidden />
      {label || look.fallback}
    </span>
  )
}

/** Marks any record, document or sync that came from a demo simulator. */
export function SimulatedBadge({ className, title }: { className?: string; title?: string }) {
  return (
    <span
      data-testid="simulated-badge"
      title={title ?? 'Sample content from a demo simulator, not from the real system'}
      className={cn('inline-flex h-[22px] shrink-0 items-center gap-1 rounded-md border border-dashed border-warn/70 bg-warn/10 px-1.5 text-xs font-semibold leading-none text-warn', className)}
    >
      <FlaskConical className="h-3 w-3" aria-hidden />
      Simulated
    </span>
  )
}

/* ------------------------------------------------------------ Documents */

export function DocStatusBadge({ status }: { status: string }) {
  switch (status) {
    case 'ready':
      return <Badge tone="ok" icon={<CheckCircle2 className="h-3 w-3" aria-hidden />}>Ready</Badge>
    case 'processing':
      return <Badge tone="blue" icon={<Loader2 className="h-3 w-3 animate-spin" aria-hidden />}>Processing</Badge>
    case 'queued':
      return <Badge tone="neutral" icon={<CircleDashed className="h-3 w-3" aria-hidden />}>Queued</Badge>
    case 'duplicate':
      return <Badge tone="warn" icon={<Copy className="h-3 w-3" aria-hidden />}>Duplicate</Badge>
    case 'error':
      return <Badge tone="danger" icon={<AlertTriangle className="h-3 w-3" aria-hidden />}>Error</Badge>
    default:
      return <Badge>{humanize(status)}</Badge>
  }
}

const VISIBILITY: Record<string, { tone: Tone; icon: typeof Globe2; label: string }> = {
  company: { tone: 'neutral', icon: Globe2, label: 'Company-wide' },
  department: { tone: 'blue', icon: Building2, label: 'Department' },
  restricted: { tone: 'warn', icon: Users, label: 'Restricted' },
  confidential: { tone: 'danger', icon: Lock, label: 'Confidential' },
}

export function VisibilityBadge({ visibility, label }: { visibility: string; label?: string }) {
  const look = VISIBILITY[visibility]
  if (!look) return <Badge>{label ?? humanize(visibility)}</Badge>
  const Icon = look.icon
  return (
    <Badge tone={look.tone} icon={<Icon className="h-3 w-3" aria-hidden />}>
      {label ?? look.label}
    </Badge>
  )
}

export function SupersededBadge({ by }: { by?: string | null }) {
  return (
    <Badge tone="warn" icon={<History className="h-3 w-3" aria-hidden />} title={by ? `Superseded by ${by}` : 'A newer version exists'}>
      Superseded
    </Badge>
  )
}

export function ArchivedBadge() {
  return <Badge icon={<Archive className="h-3 w-3" aria-hidden />}>Archived</Badge>
}

/* -------------------------------------------------------- Shared scales */

export function SeverityBadge({ severity }: { severity: string }) {
  const tone: Tone = severity === 'high' ? 'danger' : severity === 'medium' ? 'warn' : 'neutral'
  return (
    <Badge tone={tone} icon={<ShieldAlert className="h-3 w-3" aria-hidden />}>
      {humanize(severity)}
    </Badge>
  )
}

export function ConfidenceBadge({ label }: { label: string }) {
  const tone: Tone = label === 'high' ? 'ok' : label === 'medium' ? 'blue' : label === 'low' ? 'warn' : 'neutral'
  return <Badge tone={tone}>{label === 'none' ? 'No evidence' : `${humanize(label)} confidence`}</Badge>
}

const HEALTH_TONE: Record<string, Tone> = { on_track: 'ok', completed: 'neutral', delayed: 'danger', behind: 'danger', at_risk: 'warn', over_budget: 'warn', stale: 'warn' }

export function HealthBadge({ health, label }: { health: string; label?: string }) {
  return <Badge tone={HEALTH_TONE[health] ?? 'neutral'}>{label ?? humanize(health)}</Badge>
}

const STATUS_TONE: Record<string, Tone> = {
  open: 'blue',
  done: 'ok',
  decided: 'violet',
  implemented: 'ok',
  in_progress: 'blue',
  proposed: 'neutral',
  superseded: 'warn',
  reversed: 'danger',
  cancelled: 'neutral',
  investigating: 'blue',
  dismissed: 'neutral',
  completed: 'ok',
  active: 'ok',
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return <Badge tone={STATUS_TONE[status] ?? 'neutral'}>{label ?? humanize(status)}</Badge>
}
