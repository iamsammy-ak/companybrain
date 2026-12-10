import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, ArchiveRestore, BookMarked, FileText, FolderKanban, History, Pencil, Plus, Search, UserRound } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { DocumentList, MemoryCreate, MemoryHistoryEntry, MemoryList, MemoryOut, MetaOptions, PeopleList, ProjectList } from '../../api/types'
import { ArchivedBadge, SupersededBadge } from '../../components/badges'
import { MultiPick } from '../../components/ui/MultiPick'
import { Dialog, SidePanel, useToast } from '../../components/ui/overlay'
import { Badge, Button, Card, EntityChip, Field, FilterChip, Input, MetaList, PersonLink, Select, Skeleton, Textarea, type Tone } from '../../components/ui/primitives'
import { EmptyState, ErrorState, FormError, LoadingCards, Page, PageHeader } from '../../components/ui/states'
import { cn, formatDate, formatDateTime, humanize, relativeTime } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'

const CONFIDENCE_TONE: Record<string, Tone> = { high: 'ok', medium: 'blue', low: 'warn' }

function ConfidenceTag({ value }: { value: string }) {
  return <Badge tone={CONFIDENCE_TONE[value] ?? 'neutral'}>{humanize(value)} confidence</Badge>
}

/* ------------------------------------------------------------------- Form */

function MemoryForm({ memory, onClose }: { memory: MemoryOut | null; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const people = useQuery({ queryKey: ['people', 'all'], queryFn: () => api.get<PeopleList>('/api/people'), staleTime: 5 * 60_000 })
  const projects = useQuery({ queryKey: ['projects', 'all'], queryFn: () => api.get<ProjectList>('/api/projects'), staleTime: 5 * 60_000 })
  const documents = useQuery({ queryKey: ['documents', 'pick'], queryFn: () => api.get<DocumentList>('/api/documents', { page_size: 200, sort: 'title' }), staleTime: 60_000 })

  const [form, setForm] = useState<Required<MemoryCreate>>({
    title: memory?.title ?? '',
    description: memory?.description ?? '',
    category: memory?.category ?? 'institutional_knowledge',
    date: memory?.date ?? '',
    department: memory?.department ?? '',
    employee_ids: memory?.employees.map((e) => e.id) ?? [],
    project_ids: memory?.projects.map((p) => p.id) ?? [],
    document_ids: memory?.sources.map((s) => s.id) ?? [],
    confidence: memory?.confidence ?? 'medium',
    visibility: memory?.visibility ?? 'company',
  })
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }))

  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, title: form.title.trim(), description: form.description.trim(), date: form.date || null, department: form.department || null }
      return memory ? api.patch<MemoryOut>(`/api/memories/${memory.id}`, body) : api.post<MemoryOut>('/api/memories', body)
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['memories'] })
      void queryClient.invalidateQueries({ queryKey: ['memory-history', saved.id] })
      queryClient.setQueryData(['memory', saved.id], saved)
      toast.ok(memory ? 'Memory updated' : 'Memory added', memory ? 'The previous wording is kept in its edit history.' : 'It is searchable and can be cited in answers.')
      onClose()
      if (!memory) navigate(`/memory/${saved.id}`)
    },
  })

  return (
    <Dialog
      title={memory ? 'Edit memory' : 'Add a memory'}
      description={memory ? 'Every change is recorded in the edit history with who made it and when.' : 'Record a decision, a lesson learned, a process or anything the organisation should remember. Link the source documents so it can be verified.'}
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} disabled={!form.title.trim()} onClick={() => save.mutate()}>
            {memory ? 'Save changes' : 'Add memory'}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Title">{(id) => <Input id={id} value={form.title} maxLength={200} onChange={(e) => set('title', e.target.value)} data-autofocus placeholder="What should be remembered, in one line" />}</Field>
        <Field label="Description" hint="What happened or was decided, and why.">
          {(id) => <Textarea id={id} rows={5} value={form.description} maxLength={6000} onChange={(e) => set('description', e.target.value)} />}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Category">
            {(id) => (
              <Select id={id} value={form.category} onChange={(e) => set('category', e.target.value)}>
                {(meta.data?.memory_categories ?? [{ value: form.category, label: humanize(form.category) }]).map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Date">{(id) => <Input id={id} type="date" value={form.date ?? ''} onChange={(e) => set('date', e.target.value)} className="[color-scheme:dark]" />}</Field>
          <Field label="Department">
            {(id) => (
              <Select id={id} value={form.department ?? ''} onChange={(e) => set('department', e.target.value)}>
                <option value="">No department</option>
                {meta.data?.departments.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Confidence" hint="How sure the organisation is about this record.">
            {(id) => (
              <Select id={id} value={form.confidence} onChange={(e) => set('confidence', e.target.value)}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>
            )}
          </Field>
          <Field label="Visible to" hint="A memory is also hidden from anyone who cannot open all of its source documents." className="sm:col-span-2">
            {(id) => (
              <Select id={id} value={form.visibility} onChange={(e) => set('visibility', e.target.value)}>
                <option value="company">The whole company</option>
                <option value="department">The department only</option>
              </Select>
            )}
          </Field>
        </div>
        <MultiPick label="Source documents" placeholder="Add a source document" emptyText="No source linked yet. A memory with a source can be checked." options={(documents.data?.items ?? []).map((d) => ({ value: d.id, label: d.title }))} value={form.document_ids} onChange={(v) => set('document_ids', v)} />
        <MultiPick label="Related people" placeholder="Add a person" options={(people.data?.items ?? []).map((p) => ({ value: p.id, label: `${p.name} (${p.department})` }))} value={form.employee_ids} onChange={(v) => set('employee_ids', v)} />
        <MultiPick label="Related projects" placeholder="Add a project" options={(projects.data?.items ?? []).map((p) => ({ value: p.id, label: p.name }))} value={form.project_ids} onChange={(v) => set('project_ids', v)} />
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}

/* ----------------------------------------------------------------- Detail */

function describeChange(entry: MemoryHistoryEntry): string[] {
  const before = entry.before ?? {}
  const after = entry.after ?? {}
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])]
  const text = (v: unknown) => (Array.isArray(v) ? `${v.length} linked` : v === null || v === undefined || v === '' ? 'empty' : String(v))
  return keys.filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k])).map((k) => (entry.before ? `${humanize(k)}: "${text(before[k])}" became "${text(after[k])}"` : `${humanize(k)}: ${text(after[k])}`))
}

function MemoryDetail({ memoryId, onClose }: { memoryId: string; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const [editing, setEditing] = useState(false)
  const memory = useQuery({ queryKey: ['memory', memoryId], queryFn: () => api.get<MemoryOut>(`/api/memories/${memoryId}`) })
  const history = useQuery({ queryKey: ['memory-history', memoryId], queryFn: () => api.get<MemoryHistoryEntry[]>(`/api/memories/${memoryId}/history`), enabled: memory.isSuccess })
  const toggleArchive = useMutation({
    mutationFn: (archive: boolean) => api.post<MemoryOut>(`/api/memories/${memoryId}/${archive ? 'archive' : 'restore'}`),
    onSuccess: (saved, archive) => {
      queryClient.setQueryData(['memory', memoryId], saved)
      void queryClient.invalidateQueries({ queryKey: ['memories'] })
      void queryClient.invalidateQueries({ queryKey: ['memory-history', memoryId] })
      toast.ok(archive ? 'Memory archived' : 'Memory restored', archive ? 'It no longer appears in answers or the default list. Its sources and history are kept.' : 'It is back in the list and can be cited again.')
    },
    onError: (e) => toast.error('Could not change the memory', errorMessage(e)),
  })

  return (
    <SidePanel label="Memory" title="Company memory" onClose={onClose} width="max-w-[520px]">
      {memory.isPending && (
        <div className="space-y-3 p-5" role="status" aria-label="Loading memory">
          <Skeleton className="h-6 w-3/4" />
          <Skeleton className="h-24" />
          <Skeleton className="h-32" />
        </div>
      )}
      {memory.isError && (
        <div className="p-5">
          <ErrorState error={memory.error} what="This memory" compact onRetry={() => void memory.refetch()} />
        </div>
      )}
      {memory.data && (
        <div className="space-y-5 p-5" data-testid="memory-detail">
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="violet">{memory.data.category_label}</Badge>
              <ConfidenceTag value={memory.data.confidence} />
              {memory.data.archived && <ArchivedBadge />}
            </div>
            <h2 className="mt-2.5 text-lg font-semibold leading-snug text-fg">{memory.data.title}</h2>
            <p className="mt-2 whitespace-pre-wrap text-[14px] leading-relaxed text-fg-2">{memory.data.description || 'No description.'}</p>
          </div>

          {memory.data.can_edit && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(true)}>
                Edit
              </Button>
              {memory.data.archived ? (
                <Button size="sm" icon={<ArchiveRestore className="h-3.5 w-3.5" />} loading={toggleArchive.isPending} onClick={() => toggleArchive.mutate(false)}>
                  Restore
                </Button>
              ) : (
                <Button size="sm" icon={<Archive className="h-3.5 w-3.5" />} loading={toggleArchive.isPending} onClick={() => toggleArchive.mutate(true)}>
                  Archive
                </Button>
              )}
            </div>
          )}

          <MetaList
            items={[
              { label: 'Date', value: memory.data.date ? formatDate(memory.data.date) : 'Not dated' },
              { label: 'Department', value: memory.data.department || 'None' },
              { label: 'Visible to', value: memory.data.visibility === 'department' ? 'The department only' : 'The whole company' },
              { label: 'Recorded by', value: <PersonLink person={memory.data.created_by} /> },
              { label: 'Created', value: formatDateTime(memory.data.created_at) },
              { label: 'Last updated', value: formatDateTime(memory.data.last_updated) },
              { label: 'Origin', value: memory.data.origin === 'seed' ? 'Demo data' : memory.data.origin === 'user' ? 'Added by a person' : humanize(memory.data.origin) },
            ]}
          />

          <section>
            <h3 className="mb-2 text-[13px] font-semibold text-fg">Source documents</h3>
            {memory.data.sources.length === 0 ? (
              <p className="text-[13px] text-fg-3">No source document is linked. Treat this record as unverified.</p>
            ) : (
              <ul className="space-y-1.5">
                {memory.data.sources.map((s) => (
                  <li key={s.id}>
                    <Link to={`/documents/${s.id}`} className="flex items-center gap-2.5 rounded-lg border border-line bg-raised/30 px-3 py-2 text-[13px] text-fg-2 hover:border-violet/50 hover:text-fg">
                      <FileText className="h-4 w-4 shrink-0 text-fg-3" aria-hidden />
                      <span className="min-w-0 flex-1 truncate">{s.title}</span>
                      {s.superseded && <SupersededBadge />}
                      <span className="shrink-0 text-xs text-fg-3">{humanize(s.doc_type)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {(memory.data.employees.length > 0 || memory.data.projects.length > 0) && (
            <section>
              <h3 className="mb-2 text-[13px] font-semibold text-fg">Related</h3>
              <div className="flex flex-wrap gap-1.5">
                {memory.data.employees.map((e) => (
                  <EntityChip key={e.id} to={`/people/${e.id}`} icon={<UserRound className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={e.title}>
                    {e.name}
                  </EntityChip>
                ))}
                {memory.data.projects.map((p) => (
                  <EntityChip key={p.id} to={`/projects/${p.id}`} icon={<FolderKanban className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
                    {p.name}
                  </EntityChip>
                ))}
              </div>
            </section>
          )}

          <section data-testid="memory-history">
            <h3 className="mb-2 flex items-center gap-2 text-[13px] font-semibold text-fg">
              <History className="h-3.5 w-3.5 text-fg-3" aria-hidden />
              Edit history
            </h3>
            {history.isPending && <Skeleton className="h-16" />}
            {history.isError && <p className="text-[13px] text-danger">{errorMessage(history.error)}</p>}
            {history.data && history.data.length === 0 && <p className="text-[13px] text-fg-3">No changes recorded.</p>}
            {history.data && history.data.length > 0 && (
              <ol className="space-y-3 border-l border-line-strong pl-4">
                {history.data.map((entry) => {
                  const changes = describeChange(entry)
                  return (
                    <li key={entry.id} className="relative">
                      <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-panel bg-violet" aria-hidden />
                      <p className="text-[13px] text-fg">
                        <span className="font-medium">{humanize(entry.action)}</span>
                        {entry.changed_by ? ` by ${entry.changed_by.name}` : ''}
                      </p>
                      <p className="text-xs text-fg-3">{formatDateTime(entry.changed_at)}</p>
                      {changes.length > 0 && (
                        <ul className="mt-1 space-y-0.5 text-xs leading-relaxed text-fg-3">
                          {changes.map((c, i) => (
                            <li key={i} className="[overflow-wrap:anywhere]">
                              {c}
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  )
                })}
              </ol>
            )}
          </section>
        </div>
      )}
      {editing && memory.data && <MemoryForm memory={memory.data} onClose={() => setEditing(false)} />}
    </SidePanel>
  )
}

/* ------------------------------------------------------------------- Page */

function MemoryCard({ memory }: { memory: MemoryOut }) {
  return (
    <Card as="li" className={cn('transition-colors hover:border-line-strong', memory.archived && 'opacity-75')}>
      <Link to={`/memory/${memory.id}`} className="flex h-full flex-col p-4" data-testid="memory-card">
        <span className="flex flex-wrap items-center gap-1.5">
          <Badge tone="violet">{memory.category_label}</Badge>
          {memory.department && <Badge>{memory.department}</Badge>}
          {memory.archived && <ArchivedBadge />}
        </span>
        <span className="mt-2.5 text-[14.5px] font-semibold leading-snug text-fg">{memory.title}</span>
        <span className="mt-1.5 line-clamp-3 text-[13px] leading-relaxed text-fg-3">{memory.description}</span>
        <span className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 pt-3 text-xs text-fg-3">
          <span className="tabular">{memory.date ? formatDate(memory.date) : 'Not dated'}</span>
          <span className="inline-flex items-center gap-1">
            <FileText className="h-3 w-3" aria-hidden />
            {memory.sources.length} {memory.sources.length === 1 ? 'source' : 'sources'}
          </span>
          {memory.employees.length > 0 && (
            <span className="inline-flex items-center gap-1">
              <UserRound className="h-3 w-3" aria-hidden />
              {memory.employees.length}
            </span>
          )}
          <span>{humanize(memory.confidence)} confidence</span>
          <span className="ml-auto">Updated {relativeTime(memory.last_updated)}</span>
        </span>
      </Link>
    </Card>
  )
}

export function MemoryPage() {
  useDocumentTitle('Company Memory')
  const { memoryId } = useParams()
  const navigate = useNavigate()
  const [params, setUrl] = useUrlState()
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])

  const category = params.get('category') ?? ''
  const department = params.get('department') ?? ''
  const archived = params.get('archived') === '1'
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const list = useQuery({
    queryKey: ['memories', { q: params.get('q') ?? '', category, department, archived }],
    queryFn: () => api.get<MemoryList>('/api/memories', { q: params.get('q'), category, department, archived: archived || undefined }),
    placeholderData: keepPreviousData,
  })
  const filtered = Boolean(params.get('q') || category || department)
  const search = params.toString()

  return (
    <Page>
      <PageHeader
        title="Company Memory"
        description="Decisions, lessons learned, policies, processes and events worth remembering, each with its sources and timestamps. Memories are searchable and can be cited in answers."
        actions={
          <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setAdding(true)}>
            Add memory
          </Button>
        }
      />

      <div className="mb-3 flex flex-wrap gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search memories" placeholder="Search memories" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Department" className="!w-auto min-w-[170px]" value={department} onChange={(e) => setUrl({ department: e.target.value })}>
          <option value="">All departments</option>
          {meta.data?.departments.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </Select>
      </div>

      <div className="mb-5 flex flex-wrap items-center gap-1.5" role="group" aria-label="Category">
        <FilterChip active={!category && !archived} onClick={() => setUrl({ category: null, archived: null })}>
          All
        </FilterChip>
        {list.data?.categories.map((c) => (
          <FilterChip key={c.category} active={category === c.category} count={c.count} onClick={() => setUrl({ category: category === c.category ? null : c.category })}>
            {c.label}
          </FilterChip>
        ))}
        <span className="mx-1 h-5 w-px bg-line" aria-hidden />
        <FilterChip active={archived} count={list.data?.archived_count} onClick={() => setUrl({ archived: archived ? null : '1' })} swatch={<Archive className="h-3.5 w-3.5" aria-hidden />}>
          Archived
        </FilterChip>
      </div>

      {list.isPending && <LoadingCards count={6} height="h-44" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (list.data.items.length === 0 ? (
          <EmptyState
            icon={<BookMarked className="h-5 w-5" />}
            title={archived ? 'No archived memories' : filtered ? 'No memories match' : 'No memories yet'}
            body={archived ? 'Archived memories stay here with their sources and history, and can be restored.' : filtered ? 'Change the search or the filters.' : 'Add the first one: a decision, a lesson learned or a process worth keeping.'}
            action={
              !archived && !filtered ? (
                <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setAdding(true)}>
                  Add memory
                </Button>
              ) : undefined
            }
          />
        ) : (
          <>
            <p className="tabular mb-2.5 text-[13px] text-fg-3" role="status" data-testid="memory-total">
              {list.data.total} {list.data.total === 1 ? 'memory' : 'memories'}
              {archived ? ' archived' : ''}
            </p>
            <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {list.data.items.map((m) => (
                <MemoryCard key={m.id} memory={m} />
              ))}
            </ul>
          </>
        ))}

      {adding && <MemoryForm memory={null} onClose={() => setAdding(false)} />}
      {memoryId && <MemoryDetail memoryId={memoryId} onClose={() => navigate(`/memory${search ? `?${search}` : ''}`)} />}
    </Page>
  )
}
