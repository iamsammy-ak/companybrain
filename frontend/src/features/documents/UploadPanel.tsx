import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ChevronDown, FileUp, UploadCloud, X } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { DocumentDetail, JobView, MetaOptions, UploadResponse } from '../../api/types'
import { Button, IconButton, Select, Spinner } from '../../components/ui/primitives'
import { cn, formatBytes } from '../../lib/format'
import { OutcomeLine, PipelineBar, PipelineStages, isFinished, jobOutcome } from './PipelineProgress'

interface UploadItem {
  key: string
  filename: string
  size: number
  state: 'uploading' | 'rejected' | 'tracking'
  error?: string
  documentId?: string
}

interface UploadPanelProps {
  /** `/api/documents/upload` or `/api/meetings/upload`. */
  endpoint: string
  title: string
  hint: string
  /** Extra multipart fields sent with every upload (for example `as_meeting`). */
  fields?: Record<string, string>
  /** Query keys to refresh once every file has finished. */
  refresh: string[][]
  showAccess?: boolean
  /** Link finished files to the meeting report created from them instead of the document. */
  meetingLinks?: boolean
}

let sequence = 0

function DoneLink({ documentId, meeting }: { documentId: string; meeting?: boolean }) {
  const detail = useQuery({ queryKey: ['document', documentId], queryFn: () => api.get<DocumentDetail>(`/api/documents/${documentId}`), enabled: Boolean(meeting) })
  const meetingId = meeting && detail.data?.meeting && typeof detail.data.meeting.id === 'string' ? detail.data.meeting.id : null
  return meetingId ? (
    <Link to={`/meetings/${meetingId}`} className="text-xs font-medium text-blue hover:underline">
      Open the meeting report
    </Link>
  ) : (
    <Link to={`/documents/${documentId}`} className="text-xs font-medium text-blue hover:underline">
      Open document
    </Link>
  )
}

export function UploadPanel({ endpoint, title, hint, fields, refresh, showAccess = true, meetingLinks }: UploadPanelProps) {
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [items, setItems] = useState<UploadItem[]>([])
  const [dragging, setDragging] = useState(false)
  const [visibility, setVisibility] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })

  const allowed = meta.data?.allowed_extensions
  const maxBytes = (meta.data?.max_upload_mb ?? 25) * 1024 * 1024

  const tracked = useMemo(() => items.filter((i) => i.state === 'tracking' && i.documentId).map((i) => i.documentId as string), [items])
  const jobs = useQuery({
    queryKey: ['processing-jobs', tracked.join(',')],
    queryFn: () => api.get<JobView[]>('/api/processing/jobs', { document_ids: tracked.join(',') }),
    enabled: tracked.length > 0,
    // Poll while any file is still moving through the pipeline.
    refetchInterval: (query) => {
      const data = query.state.data
      if (!data) return 250
      const seen = new Set(data.map((j) => j.document_id))
      return tracked.every((id) => seen.has(id)) && data.every(isFinished) ? false : 250
    },
    staleTime: 0,
  })
  const byDocument = useMemo(() => new Map((jobs.data ?? []).map((j) => [j.document_id, j])), [jobs.data])

  const active = items.some((i) => i.state === 'uploading' || (i.state === 'tracking' && !(i.documentId && byDocument.get(i.documentId) && isFinished(byDocument.get(i.documentId) as JobView))))
  const wasActive = useRef(false)
  useEffect(() => {
    if (wasActive.current && !active) for (const key of refresh) void queryClient.invalidateQueries({ queryKey: key })
    wasActive.current = active
  }, [active, queryClient, refresh])

  const send = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return
      const batch: { item: UploadItem; file: File | null }[] = files.map((file) => {
        const key = `u${++sequence}`
        const ext = file.name.includes('.') ? file.name.slice(file.name.lastIndexOf('.')).toLowerCase() : ''
        if (allowed && !allowed.includes(ext)) {
          return { file: null, item: { key, filename: file.name, size: file.size, state: 'rejected', error: `${ext || 'This file type'} is not supported. Accepted: ${allowed.join(', ')}.` } }
        }
        if (file.size > maxBytes) {
          return { file: null, item: { key, filename: file.name, size: file.size, state: 'rejected', error: `Larger than the ${formatBytes(maxBytes)} limit.` } }
        }
        return { file, item: { key, filename: file.name, size: file.size, state: 'uploading' } }
      })
      setItems((list) => [...batch.map((b) => b.item), ...list])
      const sending = batch.filter((b): b is { item: UploadItem; file: File } => b.file !== null)
      if (sending.length === 0) return

      const form = new FormData()
      for (const b of sending) form.append('files', b.file, b.file.name)
      if (visibility) form.append('visibility', visibility)
      for (const [name, value] of Object.entries(fields ?? {})) form.append(name, value)

      try {
        const response = await api.upload<UploadResponse>(endpoint, form)
        setItems((list) =>
          list.map((item) => {
            const index = sending.findIndex((b) => b.item.key === item.key)
            if (index < 0) return item
            const result = response.results[index]
            if (!result) return { ...item, state: 'rejected', error: 'The server returned no result for this file.' }
            if (!result.accepted || !result.document_id) return { ...item, state: 'rejected', error: result.error || 'The file was rejected.' }
            return { ...item, state: 'tracking', documentId: result.document_id }
          }),
        )
      } catch (error) {
        const message = errorMessage(error)
        setItems((list) => list.map((item) => (sending.some((b) => b.item.key === item.key) ? { ...item, state: 'rejected', error: message } : item)))
      }
    },
    [allowed, maxBytes, visibility, fields, endpoint],
  )

  const finishedCount = items.filter((i) => i.state === 'rejected' || (i.documentId && byDocument.get(i.documentId) && isFinished(byDocument.get(i.documentId) as JobView))).length

  return (
    <section aria-label={title} data-testid="upload-panel">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false)
        }}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          void send(Array.from(e.dataTransfer.files))
        }}
        data-testid="dropzone"
        className={cn(
          'flex flex-col items-center gap-3 rounded-xl border-2 border-dashed px-5 py-7 text-center transition-colors sm:flex-row sm:text-left',
          dragging ? 'border-violet bg-violet/10' : 'border-line-strong bg-panel hover:border-fg-3/50',
        )}
      >
        <span className={cn('flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border', dragging ? 'border-violet/60 bg-violet/20 text-violet' : 'border-line-strong bg-raised text-fg-3')}>
          <UploadCloud className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-fg">{dragging ? 'Drop to upload' : title}</p>
          <p className="mt-0.5 text-[13px] leading-relaxed text-fg-3">
            {hint} {allowed ? `Accepted: ${allowed.map((e) => e.replace('.', '').toUpperCase()).join(', ')}.` : ''} Up to {meta.data?.max_upload_mb ?? 25} MB per file.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center justify-center gap-2">
          {showAccess && (
            <Select aria-label="Access for the uploaded files" value={visibility} onChange={(e) => setVisibility(e.target.value)} className="h-9 !w-auto min-w-[190px]">
              <option value="">Access: default for the type</option>
              {meta.data?.visibilities.map((v) => (
                <option key={v.value} value={v.value}>
                  Access: {v.label}
                </option>
              ))}
            </Select>
          )}
          <Button variant="primary" icon={<FileUp className="h-4 w-4" />} onClick={() => input.current?.click()}>
            Choose files
          </Button>
          <input
            ref={input}
            type="file"
            multiple
            className="sr-only"
            tabIndex={-1}
            aria-label="Choose files to upload"
            data-testid="file-input"
            accept={allowed?.join(',')}
            onChange={(e) => {
              void send(Array.from(e.target.files ?? []))
              e.target.value = ''
            }}
          />
        </div>
      </div>

      {items.length > 0 && (
        <div className="mt-3 rounded-xl border border-line bg-panel">
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
            <p className="flex items-center gap-2 text-[13px] font-medium text-fg" role="status" data-testid="upload-summary">
              {active && <Spinner />}
              {finishedCount} of {items.length} {items.length === 1 ? 'file' : 'files'} finished
            </p>
            <Button size="sm" variant="ghost" disabled={active} onClick={() => setItems([])}>
              Clear list
            </Button>
          </div>
          <ul className="divide-y divide-line/70">
            {items.map((item) => {
              const job = item.documentId ? byDocument.get(item.documentId) : undefined
              const outcome = job ? jobOutcome(job) : null
              const open = expanded === item.key
              return (
                <li key={item.key} className="px-4 py-3" data-testid="upload-item" data-state={item.state === 'rejected' ? 'rejected' : (outcome?.kind ?? 'uploading')}>
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline gap-x-2">
                        <p className="min-w-0 truncate text-[13.5px] font-medium text-fg">{job?.title || item.filename}</p>
                        <p className="text-xs text-fg-3">
                          {job?.title && job.title !== item.filename ? `${item.filename} · ` : ''}
                          {formatBytes(item.size)}
                        </p>
                      </div>
                      {item.state === 'uploading' && (
                        <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs text-fg-3">
                          <Spinner /> Uploading
                        </p>
                      )}
                      {item.state === 'rejected' && (
                        <p className="mt-1.5 inline-flex items-start gap-1.5 text-xs text-danger" role="alert">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                          Not uploaded: {item.error}
                        </p>
                      )}
                      {item.state === 'tracking' && !job && (
                        <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs text-fg-3">
                          <Spinner /> Queued for processing
                        </p>
                      )}
                      {job && (
                        <>
                          <PipelineBar job={job} className="mt-2 max-w-md" />
                          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1">
                            <OutcomeLine job={job} />
                            {outcome?.kind === 'done' && <DoneLink documentId={job.document_id} meeting={meetingLinks} />}
                            {outcome?.kind === 'duplicate' && outcome.of && (
                              <Link to={`/documents/${outcome.of}`} className="text-xs font-medium text-blue hover:underline">
                                Open the existing document
                              </Link>
                            )}
                            {outcome?.kind === 'error' && (
                              <Link to={`/documents/${job.document_id}`} className="text-xs font-medium text-blue hover:underline">
                                Open to reprocess or delete
                              </Link>
                            )}
                          </div>
                        </>
                      )}
                    </div>
                    {job ? (
                      <IconButton label={open ? 'Hide the stages' : 'Show the stages'} size="sm" aria-expanded={open} onClick={() => setExpanded(open ? null : item.key)}>
                        <ChevronDown className={cn('h-4 w-4 transition-transform', open && 'rotate-180')} />
                      </IconButton>
                    ) : item.state === 'rejected' ? (
                      <IconButton label="Remove from the list" size="sm" onClick={() => setItems((list) => list.filter((i) => i.key !== item.key))}>
                        <X className="h-4 w-4" />
                      </IconButton>
                    ) : null}
                  </div>
                  {job && open && (
                    <div className="mt-3 rounded-lg border border-line bg-sunken/50 p-3.5">
                      <PipelineStages job={job} />
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
          {jobs.isError && <p className="border-t border-line px-4 py-2.5 text-xs text-danger">Progress could not be refreshed: {errorMessage(jobs.error)}</p>}
        </div>
      )}
    </section>
  )
}
