import { AlertTriangle, Check, CircleDashed, Copy, Loader2, Minus } from 'lucide-react'
import type { JobView, StageView } from '../../api/types'
import { cn, formatDuration, formatNumber, humanize } from '../../lib/format'

export type Outcome =
  | { kind: 'queued' }
  | { kind: 'running'; stage: StageView | null }
  | { kind: 'done'; version: number | null }
  | { kind: 'duplicate'; of: string | null; message: string | null }
  | { kind: 'error'; stage: StageView | null; message: string }

/** What happened to a file, read from the job the backend reports. */
export function jobOutcome(job: JobView): Outcome {
  if (job.status === 'error') {
    const failed = job.stages.find((s) => s.status === 'error') ?? null
    return { kind: 'error', stage: failed, message: job.error || failed?.message || 'Processing failed.' }
  }
  if (job.status === 'duplicate') {
    const ingestion = job.stages.find((s) => s.key === 'ingestion')
    return { kind: 'duplicate', of: job.duplicate_of ?? null, message: ingestion?.message ?? null }
  }
  if (job.status === 'done') {
    const version = job.stages.find((s) => s.key === 'ingestion')?.counts?.version
    return { kind: 'done', version: typeof version === 'number' ? version : null }
  }
  if (job.status === 'running') {
    return { kind: 'running', stage: job.stages.find((s) => s.status === 'running') ?? job.stages.find((s) => s.stage === job.current_stage) ?? null }
  }
  return { kind: 'queued' }
}

export function isFinished(job: JobView): boolean {
  return job.status === 'done' || job.status === 'duplicate' || job.status === 'error'
}

const CELL: Record<string, string> = {
  done: 'bg-ok',
  running: 'bg-blue',
  skipped: 'bg-fg-3/40',
  error: 'bg-danger',
  pending: 'bg-line-strong',
}

/** The eleven stages as one segmented bar: a glanceable summary for upload rows and table cells. */
export function PipelineBar({ job, className }: { job: JobView; className?: string }) {
  const done = job.stages.filter((s) => s.status === 'done' || s.status === 'skipped').length
  return (
    <div
      className={cn('flex gap-[3px]', className)}
      role="progressbar"
      aria-label="Processing pipeline"
      aria-valuemin={0}
      aria-valuemax={job.stages.length}
      aria-valuenow={done}
      aria-valuetext={`${done} of ${job.stages.length} stages finished`}
      data-testid="pipeline-bar"
    >
      {job.stages.map((s) => (
        <span
          key={s.stage}
          title={`${s.stage}. ${s.name}: ${humanize(s.status)}`}
          data-stage={s.key}
          data-status={s.status}
          className={cn('relative h-1.5 flex-1 overflow-hidden rounded-full', CELL[s.status] ?? CELL.pending, s.status === 'skipped' && 'opacity-70')}
        >
          {s.status === 'running' && <span className="absolute inset-y-0 left-0 w-1/3 animate-sweep rounded-full bg-white/70" aria-hidden />}
        </span>
      ))}
    </div>
  )
}

function StageIcon({ status }: { status: string }) {
  const base = 'flex h-6 w-6 shrink-0 items-center justify-center rounded-full border'
  switch (status) {
    case 'done':
      return (
        <span className={cn(base, 'border-ok/50 bg-ok/15 text-ok')}>
          <Check className="h-3.5 w-3.5" aria-hidden />
        </span>
      )
    case 'running':
      return (
        <span className={cn(base, 'border-blue/60 bg-blue/15 text-blue')}>
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
        </span>
      )
    case 'skipped':
      return (
        <span className={cn(base, 'border-dashed border-fg-3/60 text-fg-3')}>
          <Minus className="h-3.5 w-3.5" aria-hidden />
        </span>
      )
    case 'error':
      return (
        <span className={cn(base, 'border-danger/60 bg-danger/15 text-danger')}>
          <AlertTriangle className="h-3.5 w-3.5" aria-hidden />
        </span>
      )
    default:
      return (
        <span className={cn(base, 'border-line-strong text-fg-3')}>
          <CircleDashed className="h-3.5 w-3.5" aria-hidden />
        </span>
      )
  }
}

const STATUS_WORD: Record<string, string> = { done: 'Done', running: 'Running', skipped: 'Skipped', error: 'Failed', pending: 'Waiting' }

function countsText(counts: Record<string, unknown>): string {
  return Object.entries(counts)
    .filter(([key, value]) => (typeof value === 'number' || typeof value === 'string') && key !== 'sha256' && key !== 'duplicate_of')
    .slice(0, 6)
    .map(([key, value]) => `${humanize(key).toLowerCase()} ${typeof value === 'number' ? formatNumber(value) : value}`)
    .join(' · ')
}

/** The full pipeline: every stage with its status, message, duration and counts. */
export function PipelineStages({ job, showCounts = true }: { job: JobView; showCounts?: boolean }) {
  return (
    <ol className="relative" data-testid="pipeline-stages" aria-label="Processing stages">
      {job.stages.map((s, index) => (
        <li key={s.stage} data-testid="pipeline-stage" data-stage={s.key} data-status={s.status} className="relative flex gap-3 pb-3.5 last:pb-0">
          {index < job.stages.length - 1 && <span className={cn('absolute left-[11.5px] top-6 h-[calc(100%-1.5rem)] w-px', s.status === 'done' ? 'bg-ok/40' : 'bg-line-strong')} aria-hidden />}
          <StageIcon status={s.status} />
          <div className="min-w-0 flex-1 pt-0.5">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <p className={cn('text-[13px] font-medium', s.status === 'pending' ? 'text-fg-3' : 'text-fg')}>
                <span className="tabular text-fg-3">{s.stage}.</span> {s.name}
              </p>
              <p className={cn('tabular text-xs', s.status === 'error' ? 'text-danger' : s.status === 'running' ? 'text-blue' : 'text-fg-3')}>
                {STATUS_WORD[s.status] ?? humanize(s.status)}
                {s.status === 'done' && typeof s.duration_ms === 'number' ? ` · ${formatDuration(s.duration_ms)}` : ''}
              </p>
            </div>
            <p className={cn('mt-0.5 text-xs leading-relaxed [overflow-wrap:anywhere]', s.status === 'error' ? 'text-danger' : 'text-fg-3')}>{s.message || s.description}</p>
            {showCounts && s.status === 'done' && Object.keys(s.counts ?? {}).length > 0 && <p className="mt-0.5 text-2xs text-fg-3/80">{countsText(s.counts)}</p>}
          </div>
        </li>
      ))}
    </ol>
  )
}

/** One line that says where a file is in the pipeline, or how it ended. */
export function OutcomeLine({ job }: { job: JobView }) {
  const outcome = jobOutcome(job)
  switch (outcome.kind) {
    case 'queued':
      return (
        <span className="inline-flex items-center gap-1.5 text-xs text-fg-3" data-outcome="queued">
          <CircleDashed className="h-3.5 w-3.5" aria-hidden /> Queued for processing
        </span>
      )
    case 'running':
      return (
        <span className="inline-flex items-center gap-1.5 text-xs text-blue" data-outcome="running">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
          {outcome.stage ? `Stage ${outcome.stage.stage} of ${job.stages.length}: ${outcome.stage.name}` : 'Processing'}
        </span>
      )
    case 'done':
      return (
        <span className="inline-flex items-center gap-1.5 text-xs text-ok" data-outcome={outcome.version && outcome.version > 1 ? 'new-version' : 'done'}>
          <Check className="h-3.5 w-3.5" aria-hidden />
          {outcome.version && outcome.version > 1 ? `Indexed as version ${outcome.version}; the earlier version is now marked superseded` : 'Indexed and searchable'}
        </span>
      )
    case 'duplicate':
      return (
        <span className="inline-flex items-start gap-1.5 text-xs text-warn" data-outcome="duplicate">
          <Copy className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          <span>{outcome.message ?? 'Duplicate: the identical file is already in the knowledge base, so it was not indexed again.'}</span>
        </span>
      )
    case 'error':
      return (
        <span className="inline-flex items-start gap-1.5 text-xs text-danger" data-outcome="error">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          <span>
            {outcome.stage ? `Failed at stage ${outcome.stage.stage} (${outcome.stage.name}): ` : 'Failed: '}
            {outcome.message}
          </span>
        </span>
      )
  }
}
