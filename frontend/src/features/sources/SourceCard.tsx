import { FlaskConical } from 'lucide-react'
import type { DataSource } from '../../api/types'
import { SourceStatusBadge, sourceStatusKind } from '../../components/badges'
import { Badge, Button } from '../../components/ui/primitives'
import { cn, formatDateTime, humanize } from '../../lib/format'

/** A lettermark tile: initials on a coloured tile. No third-party logos are used anywhere. */
export function Lettermark({ source, size = 40 }: { source: Pick<DataSource, 'lettermark' | 'colour' | 'name'>; size?: number }) {
  return (
    <span
      aria-hidden
      className="flex shrink-0 select-none items-center justify-center rounded-xl font-semibold tracking-wide text-white"
      style={{ width: size, height: size, backgroundColor: source.colour, fontSize: Math.round(size * 0.36) }}
    >
      {source.lettermark}
    </span>
  )
}

const FRAME: Record<string, string> = {
  connected: 'border-ok/60 bg-ok/[0.04]',
  simulated: 'border-dashed border-warn/70 bg-warn/[0.03]',
  built_in: 'border-blue/40',
  error: 'border-danger/50',
  not_connected: 'border-line',
}

export function primaryActionLabel(source: DataSource): string {
  const kind = sourceStatusKind(source.status)
  if (source.key === 'csv') return 'Import a CSV file'
  if (source.key === 'rest_api') return kind === 'connected' ? 'Manage' : 'Pull from a URL'
  if (kind === 'simulated') return 'Manage simulator'
  if (kind === 'connected') return 'Manage'
  return 'Connect'
}

/**
 * One data source. The frame, the badge and the wording all change with the state, so
 * Connected, Simulated and Not connected cannot be mistaken for each other.
 */
export function SourceCard({ source, onOpen }: { source: DataSource; onOpen: (source: DataSource) => void }) {
  const kind = sourceStatusKind(source.status)
  return (
    <li className={cn('flex flex-col overflow-hidden rounded-xl border bg-panel', FRAME[kind])} data-testid="source-card" data-source={source.key} data-status={kind}>
      {kind === 'simulated' && (
        <p
          className="flex items-center gap-1.5 border-b border-dashed border-warn/50 px-4 py-1.5 text-xs font-medium text-warn"
          style={{ backgroundImage: 'repeating-linear-gradient(135deg, rgb(var(--warn) / 0.10) 0 8px, transparent 8px 16px)' }}
        >
          <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden />
          Demo simulator: sample content, not a live connection
        </p>
      )}
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start gap-3">
          <span className={cn(kind === 'not_connected' && 'opacity-60 grayscale-[0.35]')}>
            <Lettermark source={source} />
          </span>
          <div className="min-w-0 flex-1">
            <h3 className="truncate text-[15px] font-semibold text-fg">{source.name}</h3>
            <div className="mt-1">
              <SourceStatusBadge status={source.status} label={source.status_label} size="sm" />
            </div>
          </div>
        </div>
        <p className="mt-3 text-[13px] leading-relaxed text-fg-3">{source.description}</p>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {source.data_categories.map((c) => (
            <Badge key={c}>{c}</Badge>
          ))}
        </div>

        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
          <div>
            <dt className="text-fg-3">Sync frequency</dt>
            <dd className="text-fg-2">{humanize(source.sync_frequency)}</dd>
          </div>
          <div>
            <dt className="text-fg-3">Last sync</dt>
            <dd className="text-fg-2">{source.last_sync_at ? formatDateTime(source.last_sync_at) : 'Never'}</dd>
          </div>
          <div>
            <dt className="text-fg-3">Permissions</dt>
            <dd className="text-fg-2">{source.permission_modes.find((m) => m.value === source.permission_mode)?.label ?? humanize(source.permission_mode)}</dd>
          </div>
          {source.simulated_documents > 0 && (
            <div>
              <dt className="text-fg-3">Simulated documents</dt>
              <dd className="tabular text-warn">{source.simulated_documents}</dd>
            </div>
          )}
        </dl>

        <div className="mt-auto flex items-center justify-between gap-2 pt-4">
          <Button size="sm" onClick={() => onOpen(source)}>
            {source.can_manage ? primaryActionLabel(source) : 'View details'}
          </Button>
          {source.kind === 'stub' && kind === 'not_connected' && <span className="text-xs text-fg-3">Needs {source.auth === 'oauth' ? 'an OAuth app' : 'credentials'}</span>}
        </div>
      </div>
    </li>
  )
}
