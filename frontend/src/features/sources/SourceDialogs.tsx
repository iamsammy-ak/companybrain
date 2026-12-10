import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, FileUp, FlaskConical, Play, PlugZap, RefreshCw, Trash2, Unplug, XCircle } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { ConnectResult, CsvPreview, DataSource, DataSourceList, ImportResult, JobView, RestPullResult, SyncResult, SyncRun } from '../../api/types'
import { SimulatedBadge, SourceStatusBadge, sourceStatusKind } from '../../components/badges'
import { ConfirmDialog, Dialog, useToast } from '../../components/ui/overlay'
import { Badge, Button, Checkbox, Field, Input, Select, Spinner } from '../../components/ui/primitives'
import { FormError } from '../../components/ui/states'
import { formatDateTime, humanize } from '../../lib/format'
import { OutcomeLine, PipelineBar, isFinished } from '../documents/PipelineProgress'
import { Lettermark } from './SourceCard'

const REFRESH = ['data-sources', 'source-runs', 'home', 'documents', 'graph', 'insights', 'notifications', 'explorer']

function useRefreshSources() {
  const queryClient = useQueryClient()
  return () => {
    for (const key of REFRESH) void queryClient.invalidateQueries({ queryKey: [key] })
  }
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2 text-[13px] font-semibold text-fg">{children}</h3>
}

/** Progress of the documents a sync or a pull sent to the pipeline. */
function QueuedDocuments({ documents }: { documents: { document_id: string; title: string }[] }) {
  const refresh = useRefreshSources()
  const ids = documents.map((d) => d.document_id).join(',')
  const jobs = useQuery({
    queryKey: ['processing-jobs', ids],
    queryFn: () => api.get<JobView[]>('/api/processing/jobs', { document_ids: ids }),
    enabled: documents.length > 0,
    refetchInterval: (query) => (query.state.data && query.state.data.length >= documents.length && query.state.data.every(isFinished) ? false : 300),
  })
  const byId = new Map((jobs.data ?? []).map((j) => [j.document_id, j]))
  const done = documents.length > 0 && documents.every((d) => byId.get(d.document_id) && isFinished(byId.get(d.document_id) as JobView))
  const announced = useRef(false)
  useEffect(() => {
    if (done && !announced.current) {
      announced.current = true
      refresh()
    }
  }, [done, refresh])
  if (documents.length === 0) return null
  return (
    <ul className="mt-3 space-y-2.5" data-testid="queued-documents">
      {documents.map((d) => {
        const job = byId.get(d.document_id)
        return (
          <li key={d.document_id} className="rounded-lg border border-line bg-sunken/50 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="min-w-0 truncate text-[13px] font-medium text-fg">{d.title}</p>
              {job && isFinished(job) && job.status === 'done' && (
                <Link to={`/documents/${d.document_id}`} className="text-xs font-medium text-blue hover:underline">
                  Open document
                </Link>
              )}
            </div>
            {job ? (
              <>
                <PipelineBar job={job} className="mt-2" />
                <div className="mt-1.5">
                  <OutcomeLine job={job} />
                </div>
              </>
            ) : (
              <p className="mt-1.5 flex items-center gap-1.5 text-xs text-fg-3">
                <Spinner /> Queued for processing
              </p>
            )}
          </li>
        )
      })}
    </ul>
  )
}

/* -------------------------------------------------------- Source dialog */

export function SourceDialog({ sourceKey, frequencies, onClose }: { sourceKey: string; frequencies: string[]; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const refresh = useRefreshSources()
  const [connectResult, setConnectResult] = useState<ConnectResult | null>(null)
  const [syncResult, setSyncResult] = useState<SyncResult | null>(null)
  const [confirm, setConfirm] = useState<'remove' | 'stop' | null>(null)
  const [url, setUrl] = useState('')

  const list = queryClient.getQueryData<DataSourceList>(['data-sources'])
  const source = useQuery({
    queryKey: ['data-sources', sourceKey],
    queryFn: () => api.get<DataSource>(`/api/data-sources/${sourceKey}`),
    initialData: () => list?.items.find((s) => s.key === sourceKey),
  })
  const runs = useQuery({ queryKey: ['source-runs', sourceKey], queryFn: () => api.get<SyncRun[]>(`/api/data-sources/${sourceKey}/runs`, { limit: 20 }) })

  const adopt = (next: DataSource) => {
    queryClient.setQueryData(['data-sources', sourceKey], next)
    refresh()
  }

  const connect = useMutation({
    mutationFn: () => api.post<ConnectResult>(`/api/data-sources/${sourceKey}/connect`, sourceKey === 'rest_api' && url.trim() ? { url: url.trim() } : undefined),
    onSuccess: (result) => {
      setConnectResult(result)
      adopt(result.source)
    },
  })
  const simulate = useMutation({
    mutationFn: () => api.post<DataSource>(`/api/data-sources/${sourceKey}/simulate`),
    onSuccess: (next) => {
      adopt(next)
      toast.info(`${next.name} simulator started`, 'The card now reads Simulated. Nothing is ingested until you sync.')
    },
    onError: (e) => toast.error('Could not start the simulator', errorMessage(e)),
  })
  const sync = useMutation({
    mutationFn: () => api.post<SyncResult>(`/api/data-sources/${sourceKey}/sync`),
    onSuccess: (result) => {
      setSyncResult(result)
      adopt(result.source)
    },
    onError: (e) => toast.error('Sync failed', errorMessage(e)),
  })
  const removeData = useMutation({
    mutationFn: () => api.delete<{ removed_documents: number; source: DataSource }>(`/api/data-sources/${sourceKey}/data`),
    onSuccess: (result) => {
      setConfirm(null)
      setSyncResult(null)
      adopt(result.source)
      toast.ok('Simulated data removed', `${result.removed_documents} sample ${result.removed_documents === 1 ? 'document' : 'documents'} and everything derived from them were deleted.`)
    },
    onError: (e) => toast.error('Could not remove the simulated data', errorMessage(e)),
  })
  const disconnect = useMutation({
    mutationFn: () => api.post<{ removed_documents: number; source: DataSource }>(`/api/data-sources/${sourceKey}/disconnect`, undefined, { remove_data: true }),
    onSuccess: (result) => {
      setConfirm(null)
      setSyncResult(null)
      setConnectResult(null)
      adopt(result.source)
      toast.ok(`${result.source.name} disconnected`, result.removed_documents > 0 ? `${result.removed_documents} simulated documents were removed.` : undefined)
    },
    onError: (e) => toast.error('Could not disconnect', errorMessage(e)),
  })
  const settings = useMutation({
    mutationFn: (changes: { sync_frequency?: string; permission_mode?: string; categories?: string[] }) => api.patch<DataSource>(`/api/data-sources/${sourceKey}`, changes),
    onSuccess: (next) => adopt(next),
    onError: (e) => toast.error('Could not save the setting', errorMessage(e)),
  })

  const s = source.data
  if (!s) {
    return (
      <Dialog title="Data source" onClose={onClose}>
        {source.isError ? <FormError error={source.error} /> : <Spinner />}
      </Dialog>
    )
  }
  const kind = sourceStatusKind(s.status)
  const manage = s.can_manage
  const isStub = s.kind === 'stub'

  return (
    <Dialog
      title={s.name}
      description={s.description}
      size="lg"
      onClose={onClose}
      footer={
        <Button variant="ghost" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-6" data-testid="source-dialog" data-status={kind}>
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-sunken/50 p-3.5">
          <Lettermark source={s} size={44} />
          <div className="min-w-0 flex-1">
            <SourceStatusBadge status={s.status} label={s.status_label} />
            <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">
              {kind === 'connected' && 'A real check against this system succeeded.'}
              {kind === 'simulated' && 'The demo simulator is on. It ingests bundled sample content through the real pipeline. Nothing is read from the real system.'}
              {kind === 'not_connected' && (isStub ? 'No connection to the real system exists. This version ships the connector interface, not the integration itself.' : 'Not connected yet.')}
              {kind === 'built_in' && 'Built into this version: it works without any external system.'}
              {kind === 'error' && 'The last connection attempt failed.'}
            </p>
          </div>
        </div>

        {!manage && (
          <p className="rounded-lg border border-line bg-raised/40 px-3 py-2.5 text-[13px] text-fg-3" role="note">
            Only administrators and department heads can connect, simulate or configure data sources. You can read the details.
          </p>
        )}

        {s.key !== 'csv' && (
          <section>
            <SectionTitle>Real connection</SectionTitle>
            {s.requirements.length > 0 && (
              <>
                <p className="text-[13px] text-fg-3">A real connection needs:</p>
                <ul className="mt-1.5 space-y-1 text-[13px] text-fg-2" data-testid="requirements">
                  {s.requirements.map((r) => (
                    <li key={r} className="flex gap-2">
                      <span className="mt-[7px] h-1 w-1 shrink-0 rounded-full bg-fg-3" aria-hidden />
                      {r}
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p className="mt-2 text-[13px] leading-relaxed text-fg-3">
              <span className="text-fg-2">Production path:</span> {s.production_path}
            </p>
            {manage && s.key === 'rest_api' && (
              <Field label="Endpoint URL" hint="An http or https address that returns JSON. The request is made by the server, with a timeout and a size cap, and is audited." className="mt-3">
                {(id) => <Input id={id} type="url" inputMode="url" placeholder="https://example.com/api/items" value={url} onChange={(e) => setUrl(e.target.value)} />}
              </Field>
            )}
            {manage && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button icon={<PlugZap className="h-4 w-4" />} loading={connect.isPending} disabled={s.key === 'rest_api' && !url.trim()} onClick={() => connect.mutate()}>
                  {isStub ? 'Try to connect' : 'Check the connection'}
                </Button>
                {(kind === 'connected' || kind === 'error') && (
                  <Button variant="ghost" icon={<Unplug className="h-4 w-4" />} onClick={() => setConfirm('stop')}>
                    Disconnect
                  </Button>
                )}
              </div>
            )}
            <FormError error={connect.error} />
            {connectResult && (
              <div
                className={connectResult.connected ? 'mt-3 rounded-lg border border-ok/40 bg-ok/10 p-3' : 'mt-3 rounded-lg border border-line-strong bg-raised/50 p-3'}
                role="status"
                data-testid="connect-result"
                data-connected={connectResult.connected}
              >
                <p className="flex items-start gap-2 text-[13px] font-medium text-fg">
                  {connectResult.connected ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-fg-3" aria-hidden />}
                  {connectResult.connected ? 'Connected' : 'Not connected'}
                </p>
                <p className="mt-1 text-[13px] leading-relaxed text-fg-2">{connectResult.message}</p>
                {connectResult.missing.length > 0 && (
                  <>
                    <p className="mt-2 text-xs text-fg-3">Missing:</p>
                    <ul className="mt-1 space-y-0.5 text-[13px] text-fg-2">
                      {connectResult.missing.map((item) => (
                        <li key={item} className="flex gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" aria-hidden />
                          {item}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>
            )}
          </section>
        )}

        {s.simulator_available && (
          <section className="rounded-xl border border-dashed border-warn/50 p-4">
            <h3 className="flex items-center gap-2 text-[13px] font-semibold text-fg">
              <FlaskConical className="h-4 w-4 text-warn" aria-hidden />
              Demo simulator
            </h3>
            <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">
              For demonstrations only. A sync sends a few bundled sample items through the real pipeline. Everything it creates is labelled Simulated wherever it appears and can be removed in one step. The status never becomes Connected.
            </p>
            {manage && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {kind !== 'simulated' ? (
                  <Button icon={<Play className="h-4 w-4" />} loading={simulate.isPending} onClick={() => simulate.mutate()}>
                    Start the simulator
                  </Button>
                ) : (
                  <>
                    <Button variant="primary" icon={<RefreshCw className="h-4 w-4" />} loading={sync.isPending} onClick={() => sync.mutate()}>
                      Sync sample content
                    </Button>
                    <Button icon={<Trash2 className="h-4 w-4" />} disabled={s.simulated_documents === 0} onClick={() => setConfirm('remove')}>
                      Remove simulated data
                    </Button>
                    <Button variant="ghost" icon={<Unplug className="h-4 w-4" />} onClick={() => setConfirm('stop')}>
                      Stop the simulator
                    </Button>
                  </>
                )}
              </div>
            )}
            {syncResult && (
              <div className="mt-3" role="status" data-testid="sync-result">
                <p className="flex flex-wrap items-center gap-2 text-[13px] text-fg-2">
                  <SimulatedBadge />
                  {syncResult.run.message}
                </p>
                <QueuedDocuments documents={syncResult.documents} />
              </div>
            )}
            {s.simulated_documents > 0 && (
              <p className="mt-3 text-xs text-fg-3">
                {s.simulated_documents} simulated {s.simulated_documents === 1 ? 'document is' : 'documents are'} in the knowledge base.{' '}
                <Link to="/documents?source=simulated" className="text-blue hover:underline">
                  Show them
                </Link>
              </p>
            )}
          </section>
        )}

        <section>
          <SectionTitle>Settings</SectionTitle>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Sync frequency" hint={s.sync_note}>
              {(id) => (
                <Select id={id} value={s.sync_frequency} disabled={!manage || settings.isPending} onChange={(e) => settings.mutate({ sync_frequency: e.target.value })}>
                  {frequencies.map((f) => (
                    <option key={f} value={f}>
                      {humanize(f)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Permission setting" hint="Who may see the items this source brings in.">
              {(id) => (
                <Select id={id} value={s.permission_mode} disabled={!manage || settings.isPending} onChange={(e) => settings.mutate({ permission_mode: e.target.value })}>
                  {s.permission_modes.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <fieldset className="mt-4">
            <legend className="mb-2 text-[13px] font-medium text-fg-2">Data categories</legend>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              {s.available_categories.map((c) => (
                <Checkbox
                  key={c}
                  checked={s.data_categories.includes(c)}
                  disabled={!manage || settings.isPending}
                  onChange={(on) => settings.mutate({ categories: on ? [...s.data_categories, c] : s.data_categories.filter((x) => x !== c) })}
                >
                  {c}
                </Checkbox>
              ))}
            </div>
          </fieldset>
          <p className="mt-3 text-xs text-fg-3">Last sync: {s.last_sync_at ? formatDateTime(s.last_sync_at) : 'never'}</p>
        </section>

        <section>
          <SectionTitle>Sync history</SectionTitle>
          {runs.isPending && <Spinner />}
          {runs.isError && <p className="text-[13px] text-danger">{errorMessage(runs.error)}</p>}
          {runs.data && runs.data.length === 0 && <p className="text-[13px] text-fg-3">No sync or import has run for this source.</p>}
          {runs.data && runs.data.length > 0 && (
            <ul className="divide-y divide-line/70 rounded-lg border border-line" data-testid="sync-history">
              {runs.data.map((run) => (
                <li key={run.id} className="px-3 py-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="tabular text-[13px] text-fg">{formatDateTime(run.started_at)}</span>
                    {run.simulated && <SimulatedBadge />}
                    <Badge tone={run.status === 'done' ? 'ok' : run.status === 'error' ? 'danger' : 'neutral'}>{humanize(run.status)}</Badge>
                    <span className="tabular ml-auto text-xs text-fg-3">
                      {run.items_ingested} of {run.items_found} items ingested
                    </span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-fg-3">{run.message}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {confirm === 'remove' && (
        <ConfirmDialog
          title="Remove the simulated data?"
          body={`Every document the ${s.name} simulator ingested is deleted with its passages and the graph edges that relied only on it. The simulator stays on.`}
          confirmLabel="Remove simulated data"
          danger
          busy={removeData.isPending}
          onConfirm={() => removeData.mutate()}
          onClose={() => setConfirm(null)}
        />
      )}
      {confirm === 'stop' && (
        <ConfirmDialog
          title={kind === 'simulated' ? 'Stop the simulator?' : `Disconnect ${s.name}?`}
          body={kind === 'simulated' ? 'The source goes back to Not connected and the simulated documents are removed from the knowledge base.' : 'The source goes back to Not connected. Documents already pulled stay in the knowledge base.'}
          confirmLabel={kind === 'simulated' ? 'Stop and remove data' : 'Disconnect'}
          danger
          busy={disconnect.isPending}
          onConfirm={() => disconnect.mutate()}
          onClose={() => setConfirm(null)}
        />
      )}
    </Dialog>
  )
}

/* ------------------------------------------------------------ CSV import */

const CSV_TARGETS = [
  { value: 'suppliers', label: 'Suppliers' },
  { value: 'customers', label: 'Customers' },
  { value: 'projects', label: 'Projects' },
  { value: 'people', label: 'People' },
]

export function CsvImportDialog({ onClose }: { onClose: () => void }) {
  const refresh = useRefreshSources()
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [target, setTarget] = useState('suppliers')
  const [file, setFile] = useState<File | null>(null)
  const [mapping, setMapping] = useState<Record<string, string>>({})

  const preview = useMutation({
    mutationFn: (args: { file: File; target: string }) => {
      const form = new FormData()
      form.append('file', args.file, args.file.name)
      form.append('target', args.target)
      return api.upload<CsvPreview>('/api/data-sources/csv/preview', form)
    },
    onSuccess: (data) => {
      const next: Record<string, string> = {}
      for (const field of data.fields) next[field.name] = data.suggested_mapping[field.name] ?? ''
      setMapping(next)
    },
  })
  const run = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.append('file', file as File, (file as File).name)
      form.append('target', target)
      form.append('mapping', JSON.stringify(Object.fromEntries(Object.entries(mapping).map(([k, v]) => [k, v || null]))))
      return api.upload<ImportResult>('/api/data-sources/csv/import', form)
    },
    onSuccess: () => {
      refresh()
      for (const key of ['suppliers', 'customers', 'projects', 'people']) void queryClient.invalidateQueries({ queryKey: [key] })
    },
  })

  const choose = (next: File | null, nextTarget = target) => {
    setFile(next)
    run.reset()
    if (next) preview.mutate({ file: next, target: nextTarget })
    else preview.reset()
  }
  const data = preview.data
  const missing = useMemo(() => (data ? data.fields.filter((f) => f.required && !mapping[f.name]) : []), [data, mapping])
  const result = run.data
  const errors = (result?.errors ?? []) as { row?: number; message?: string; error?: string }[]

  return (
    <Dialog
      title="Import records from a CSV file"
      description="A real import: rows become supplier, customer, project or people records. Map the columns, check the sample, then import. Existing records with the same name are updated."
      size="lg"
      onClose={onClose}
      footer={
        result ? (
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        ) : (
          <>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" loading={run.isPending} disabled={!data || !file || missing.length > 0} onClick={() => run.mutate()}>
              Import {data ? `${data.row_count} ${data.row_count === 1 ? 'row' : 'rows'}` : ''}
            </Button>
          </>
        )
      }
    >
      {result ? (
        <div data-testid="import-result" role="status">
          <p className="flex items-center gap-2 text-sm font-medium text-fg">
            <CheckCircle2 className="h-4 w-4 text-ok" aria-hidden />
            Import finished
          </p>
          <dl className="mt-3 grid grid-cols-3 gap-px overflow-hidden rounded-lg border border-line bg-line">
            {[
              ['Created', result.created],
              ['Updated', result.updated],
              ['Skipped', result.skipped],
            ].map(([label, value]) => (
              <div key={label} className="bg-panel px-3 py-2.5">
                <dt className="text-xs text-fg-3">{label}</dt>
                <dd className="tabular mt-0.5 text-lg font-semibold text-fg">{value}</dd>
              </div>
            ))}
          </dl>
          {errors.length > 0 && (
            <ul className="mt-3 space-y-1 text-[13px] text-warn">
              {errors.map((e, i) => (
                <li key={i}>
                  {typeof e.row === 'number' ? `Row ${e.row}: ` : ''}
                  {e.message ?? e.error ?? JSON.stringify(e)}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
            <Field label="Import as">
              {(id) => (
                <Select
                  id={id}
                  value={target}
                  onChange={(e) => {
                    setTarget(e.target.value)
                    if (file) choose(file, e.target.value)
                  }}
                >
                  {CSV_TARGETS.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <div>
              <p className="mb-1.5 text-[13px] font-medium text-fg-2">CSV file</p>
              <div className="flex flex-wrap items-center gap-2">
                <Button icon={<FileUp className="h-4 w-4" />} onClick={() => input.current?.click()}>
                  {file ? 'Choose another file' : 'Choose a file'}
                </Button>
                {file && <span className="min-w-0 truncate text-[13px] text-fg-2">{file.name}</span>}
                <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" tabIndex={-1} aria-label="Choose a CSV file" data-testid="csv-input" onChange={(e) => choose(e.target.files?.[0] ?? null)} />
              </div>
            </div>
          </div>

          {preview.isPending && (
            <p className="flex items-center gap-2 text-[13px] text-fg-3" role="status">
              <Spinner /> Reading the file
            </p>
          )}
          <FormError error={preview.error} />

          {data && (
            <>
              <section>
                <SectionTitle>Column mapping</SectionTitle>
                <p className="mb-3 text-[13px] text-fg-3">
                  {data.row_count} {data.row_count === 1 ? 'row' : 'rows'} and {data.columns.length} columns found. Suggestions come from the column names; change any that are wrong.
                </p>
                <div className="grid gap-3 sm:grid-cols-2" data-testid="csv-mapping">
                  {data.fields.map((field) => (
                    <Field key={field.name} label={`${field.label}${field.required ? ' (required)' : ''}`} error={field.required && !mapping[field.name] ? 'Pick the column that holds this value.' : null}>
                      {(id) => (
                        <Select id={id} value={mapping[field.name] ?? ''} onChange={(e) => setMapping((m) => ({ ...m, [field.name]: e.target.value }))}>
                          <option value="">Do not import</option>
                          {data.columns.map((c) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                        </Select>
                      )}
                    </Field>
                  ))}
                </div>
              </section>
              <section>
                <SectionTitle>First rows of the file</SectionTitle>
                <div className="overflow-x-auto rounded-lg border border-line">
                  <table className="w-full min-w-[480px] text-left text-xs">
                    <thead className="text-fg-3">
                      <tr className="border-b border-line">
                        {data.columns.map((c) => (
                          <th key={c} className="whitespace-nowrap px-2.5 py-2 font-medium">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {data.sample_rows.map((row, i) => (
                        <tr key={i} className="border-b border-line/60 last:border-0">
                          {data.columns.map((c) => (
                            <td key={c} className="max-w-[220px] truncate px-2.5 py-1.5 text-fg-2">
                              {row[c]}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
          <FormError error={run.error} />
        </div>
      )}
    </Dialog>
  )
}

/* -------------------------------------------------------------- REST pull */

export function RestPullDialog({ onClose }: { onClose: () => void }) {
  const refresh = useRefreshSources()
  const [url, setUrl] = useState('')
  const [target, setTarget] = useState('documents')
  const [itemsPath, setItemsPath] = useState('')
  const [titleField, setTitleField] = useState('')
  const [textField, setTextField] = useState('')
  const pull = useMutation({
    mutationFn: () =>
      api.post<RestPullResult>('/api/data-sources/rest/pull', {
        url: url.trim(),
        target,
        items_path: itemsPath.trim() || null,
        title_field: titleField.trim() || null,
        text_field: textField.trim() || null,
      }),
    onSuccess: () => refresh(),
  })
  const result = pull.data
  const errors = (result?.errors ?? []) as { message?: string; error?: string }[]

  return (
    <Dialog
      title="Pull from a REST endpoint"
      description="A real request: the server sends one GET to the address, reads the JSON it returns and turns the items into documents or records. The request has a timeout and a size cap, accepts http and https only, and is written to the audit log."
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {result ? 'Close' : 'Cancel'}
          </Button>
          <Button variant="primary" loading={pull.isPending} disabled={url.trim().length < 8} onClick={() => pull.mutate()}>
            {result ? 'Pull again' : 'Pull now'}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Endpoint URL">{(id) => <Input id={id} type="url" inputMode="url" placeholder="https://example.com/api/items" value={url} onChange={(e) => setUrl(e.target.value)} data-autofocus />}</Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Turn the items into">
            {(id) => (
              <Select id={id} value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="documents">Documents (one per item)</option>
                {CSV_TARGETS.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label} records
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Path to the list" hint="Dotted path inside the response, for example data.items. Leave empty if the response is the list.">
            {(id) => <Input id={id} value={itemsPath} onChange={(e) => setItemsPath(e.target.value)} placeholder="data.items" />}
          </Field>
          {target === 'documents' && (
            <>
              <Field label="Title field" hint="Optional.">
                {(id) => <Input id={id} value={titleField} onChange={(e) => setTitleField(e.target.value)} placeholder="title" />}
              </Field>
              <Field label="Text field" hint="Optional. Other fields are kept as rows.">
                {(id) => <Input id={id} value={textField} onChange={(e) => setTextField(e.target.value)} placeholder="body" />}
              </Field>
            </>
          )}
        </div>
        <FormError error={pull.error} />
        {result && (
          <div className="rounded-lg border border-ok/40 bg-ok/10 p-3" role="status" data-testid="pull-result">
            <p className="flex items-start gap-2 text-[13px] font-medium text-fg">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" aria-hidden />
              {result.message}
            </p>
            <p className="mt-1 text-xs text-fg-3">
              {result.items_found} {result.items_found === 1 ? 'item' : 'items'} found
              {result.target !== 'documents' ? `; ${result.created} created, ${result.updated} updated, ${result.skipped} skipped` : ''}.
            </p>
            {errors.length > 0 && (
              <ul className="mt-2 space-y-0.5 text-xs text-warn">
                {errors.map((e, i) => (
                  <li key={i}>{e.message ?? e.error ?? JSON.stringify(e)}</li>
                ))}
              </ul>
            )}
            <QueuedDocuments documents={result.documents} />
          </div>
        )}
      </div>
    </Dialog>
  )
}
