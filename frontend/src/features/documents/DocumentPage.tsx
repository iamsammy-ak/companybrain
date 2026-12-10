import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Building2, CalendarDays, ChevronDown, ChevronUp, Download, FolderKanban, Gavel, History, KeyRound, Pencil, RefreshCw, Search, Sparkles, Trash2, UserRound, Users, Waypoints, X } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { DocumentDetail, DocumentSearch, DocumentText, JobView, MetaOptions, PeopleList } from '../../api/types'
import { DocStatusBadge, SimulatedBadge, StatusBadge, SupersededBadge, VisibilityBadge } from '../../components/badges'
import { ConfirmDialog, Dialog, useToast } from '../../components/ui/overlay'
import { Badge, Button, Card, Checkbox, EntityChip, Field, Input, MetaList, PersonLink, Select, Skeleton, Spinner, Tabs, buttonClass } from '../../components/ui/primitives'
import { ErrorState, FormError, Page } from '../../components/ui/states'
import { cn, formatBytes, formatDate, formatDateTime, formatNumber, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle } from '../../lib/hooks'
import { graphUrl, passageUrl } from '../../lib/records'
import { DocumentViewer } from './DocumentViewer'
import { FileTypeTile } from './DocumentsPage'
import { OutcomeLine, PipelineBar, PipelineStages, isFinished } from './PipelineProgress'

const VISIBILITY_HELP: Record<string, string> = {
  company: 'Every employee of the company can open it.',
  department: 'Only the listed departments (and executives) can open it.',
  restricted: 'Only the listed people and roles can open it.',
  confidential: 'Only the head of the owning department, administrators and the listed people can open it.',
}

const METHOD_LABEL: Record<string, string> = {
  extractive: 'Extractive: sentences taken from the document, no language model',
  model: 'Written by the connected language model from the document text',
  rules: 'Keyword and pattern rules',
  'tf-idf': 'TF-IDF term weighting',
  'gazetteer + patterns': 'Directory match and patterns',
  user: 'Set by a person',
  uploader: 'Set by the uploader',
  seed: 'Demo data',
}
const methodLabel = (value: string | undefined) => (value ? (METHOD_LABEL[value] ?? humanize(value)) : 'Not recorded')

/* ---------------------------------------------------------------- Dialogs */

function EditDialog({ doc, onClose }: { doc: DocumentDetail; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const people = useQuery({ queryKey: ['people', 'all'], queryFn: () => api.get<PeopleList>('/api/people'), staleTime: 5 * 60_000 })
  const [title, setTitle] = useState(doc.title)
  const [docType, setDocType] = useState(doc.doc_type)
  const [department, setDepartment] = useState(doc.department)
  const [owner, setOwner] = useState(doc.owner?.id ?? '')
  const save = useMutation({
    mutationFn: () => api.patch<DocumentDetail>(`/api/documents/${doc.id}`, { title: title.trim(), doc_type: docType, department, owner_id: owner || null }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['document', doc.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
      toast.ok('Document details saved')
      onClose()
    },
  })
  return (
    <Dialog
      title="Edit document details"
      description="Corrections are recorded as set by a person and are kept when the document is reprocessed."
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} disabled={!title.trim()} onClick={() => save.mutate()}>
            Save details
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Title">{(id) => <Input id={id} value={title} onChange={(e) => setTitle(e.target.value)} data-autofocus />}</Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Type">
            {(id) => (
              <Select id={id} value={docType} onChange={(e) => setDocType(e.target.value)}>
                {!meta.data && <option value={doc.doc_type}>{doc.doc_type_label}</option>}
                {meta.data?.doc_types.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Department">
            {(id) => (
              <Select id={id} value={department} onChange={(e) => setDepartment(e.target.value)}>
                {!meta.data?.departments.includes(department) && <option value={department}>{department || 'None'}</option>}
                {meta.data?.departments.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <Field label="Owner">
          {(id) => (
            <Select id={id} value={owner} onChange={(e) => setOwner(e.target.value)}>
              <option value="">No owner</option>
              {doc.owner && !people.data && <option value={doc.owner.id}>{doc.owner.name}</option>}
              {people.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.department})
                </option>
              ))}
            </Select>
          )}
        </Field>
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}

function AccessDialog({ doc, onClose }: { doc: DocumentDetail; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const people = useQuery({ queryKey: ['people', 'all'], queryFn: () => api.get<PeopleList>('/api/people'), staleTime: 5 * 60_000 })
  const [visibility, setVisibility] = useState(doc.access.visibility)
  const [departments, setDepartments] = useState<string[]>(doc.access.departments)
  const [users, setUsers] = useState<string[]>(doc.access.users.map((u) => u.id))
  const [roles, setRoles] = useState<string[]>(doc.access.roles)
  const [addUser, setAddUser] = useState('')
  const toggle = (list: string[], value: string) => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value])
  const nameOf = (id: string) => people.data?.items.find((p) => p.id === id)?.name ?? doc.access.users.find((u) => u.id === id)?.name ?? id

  const save = useMutation({
    mutationFn: () => api.put<DocumentDetail>(`/api/documents/${doc.id}/access`, { visibility, departments, users, roles }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['document', doc.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
      toast.ok('Access updated', 'Search, answers and the graph use the new access from now on. The change is in the audit log.')
      onClose()
    },
  })

  return (
    <Dialog
      title="Change access"
      description={`Who may open "${doc.title}". Access is applied inside search, answers, the graph and insights, not only on this page.`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>
            Save access
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <fieldset>
          <legend className="mb-2 text-[13px] font-medium text-fg-2">Visibility</legend>
          <div className="space-y-2">
            {(meta.data?.visibilities ?? [{ value: doc.access.visibility, label: humanize(doc.access.visibility) }]).map((v) => (
              <label
                key={v.value}
                className={cn('flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors', visibility === v.value ? 'border-violet/60 bg-violet/10' : 'border-line hover:border-line-strong')}
              >
                <input type="radio" name="visibility" className="mt-1 h-4 w-4 accent-[rgb(108,92,231)]" checked={visibility === v.value} onChange={() => setVisibility(v.value)} />
                <span>
                  <span className="block text-sm font-medium text-fg">{v.label}</span>
                  <span className="block text-[13px] text-fg-3">{VISIBILITY_HELP[v.value] ?? ''}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        {(visibility === 'department' || visibility === 'confidential') && (
          <fieldset>
            <legend className="mb-2 text-[13px] font-medium text-fg-2">Departments</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {(meta.data?.departments ?? departments).map((d) => (
                <Checkbox key={d} checked={departments.includes(d)} onChange={() => setDepartments((l) => toggle(l, d))}>
                  {d}
                </Checkbox>
              ))}
            </div>
          </fieldset>
        )}

        {visibility === 'restricted' && (
          <fieldset>
            <legend className="mb-2 text-[13px] font-medium text-fg-2">Roles</legend>
            <div className="grid grid-cols-2 gap-2">
              {meta.data?.roles.map((r) => (
                <Checkbox key={r.value} checked={roles.includes(r.value)} onChange={() => setRoles((l) => toggle(l, r.value))}>
                  {r.label}
                </Checkbox>
              ))}
            </div>
          </fieldset>
        )}

        {(visibility === 'restricted' || visibility === 'confidential') && (
          <div>
            <p className="mb-2 text-[13px] font-medium text-fg-2">People with explicit access</p>
            {users.length === 0 ? (
              <p className="text-[13px] text-fg-3">Nobody is listed individually.</p>
            ) : (
              <ul className="flex flex-wrap gap-1.5">
                {users.map((id) => (
                  <li key={id} className="inline-flex h-7 items-center gap-1 rounded-full border border-line-strong bg-raised pl-2.5 pr-1 text-[13px] text-fg-2">
                    {nameOf(id)}
                    <button type="button" aria-label={`Remove ${nameOf(id)}`} onClick={() => setUsers((l) => l.filter((v) => v !== id))} className="flex h-5 w-5 items-center justify-center rounded-full hover:bg-line hover:text-fg">
                      <X className="h-3 w-3" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-2 flex gap-2">
              <Select aria-label="Add a person" value={addUser} onChange={(e) => setAddUser(e.target.value)}>
                <option value="">Add a person</option>
                {people.data?.items
                  .filter((p) => !users.includes(p.id))
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.department})
                    </option>
                  ))}
              </Select>
              <Button
                disabled={!addUser}
                onClick={() => {
                  setUsers((l) => [...l, addUser])
                  setAddUser('')
                }}
              >
                Add
              </Button>
            </div>
          </div>
        )}
        <FormError error={save.error} />
      </div>
    </Dialog>
  )
}

/* ------------------------------------------------------------- Side cards */

function SideCard({ title, icon, children, action }: { title: string; icon?: React.ReactNode; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <Card as="section" className="p-4">
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[13px] font-semibold text-fg">
          {icon}
          {title}
        </h2>
        {action}
      </div>
      {children}
    </Card>
  )
}

function Method({ children }: { children: React.ReactNode }) {
  return <p className="mt-2 text-xs leading-relaxed text-fg-3">Method: {children}</p>
}

function Intelligence({ doc, onAccess }: { doc: DocumentDetail; onAccess: () => void }) {
  const organisations = doc.organisations as { entity_id?: string; type?: string; name?: string; n?: number }[]
  const people = doc.people as { id?: string; name?: string; n?: number }[]
  const unlinked = doc.unlinked_mentions as { name?: string; text?: string; type?: string; n?: number }[]
  return (
    <div className="space-y-3">
      <SideCard title="Summary" icon={<Sparkles className="h-3.5 w-3.5 text-violet" aria-hidden />}>
        {doc.summary ? <p className="text-[13.5px] leading-relaxed text-fg-2">{doc.summary}</p> : <p className="text-[13px] text-fg-3">No summary: the document has no extracted text yet.</p>}
        <Method>
          <span data-testid="summary-method">{methodLabel(doc.methods.summary ?? doc.summary_engine)}</span>
        </Method>
      </SideCard>

      <SideCard title="Details">
        <MetaList
          items={[
            { label: 'Type', value: doc.doc_type_label },
            { label: 'Department', value: doc.department || 'None' },
            { label: 'Owner', value: <PersonLink person={doc.owner} /> },
            { label: 'Uploaded by', value: <PersonLink person={doc.uploaded_by} /> },
            { label: 'Uploaded', value: formatDateTime(doc.created_at) },
            { label: 'Document date', value: doc.doc_date ? formatDate(doc.doc_date) : 'Not found' },
            ...(doc.effective_date ? [{ label: 'Effective', value: formatDate(doc.effective_date) }] : []),
            ...(doc.expiry_date ? [{ label: 'Expires', value: formatDate(doc.expiry_date) }] : []),
            { label: 'Source', value: doc.simulated ? <SimulatedBadge /> : doc.source_label },
            { label: 'File', value: `${doc.filename} · ${formatBytes(doc.size)}` },
            { label: 'Indexed', value: `${formatNumber(doc.n_chunks)} ${doc.n_chunks === 1 ? 'passage' : 'passages'}, ${formatNumber(doc.n_chars)} characters${doc.n_pages ? `, ${doc.n_pages} ${doc.n_pages === 1 ? 'page' : 'pages'}` : ''}` },
          ]}
        />
        <Method>
          type by {methodLabel(doc.methods.doc_type).toLowerCase()}
          {doc.methods.doc_type_confidence ? ` (confidence ${doc.methods.doc_type_confidence})` : ''}; department by {methodLabel(doc.methods.department).toLowerCase()}
        </Method>
        {doc.project && (
          <div className="mt-3">
            <EntityChip to={`/projects/${doc.project.id}`} icon={<FolderKanban className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
              {doc.project.name}
            </EntityChip>
          </div>
        )}
        {doc.meeting && typeof doc.meeting.id === 'string' && (
          <div className="mt-2">
            <EntityChip to={`/meetings/${doc.meeting.id}`} icon={<Users className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
              Meeting report: {String(doc.meeting.title ?? '')}
            </EntityChip>
          </div>
        )}
      </SideCard>

      <SideCard
        title="Access"
        icon={<KeyRound className="h-3.5 w-3.5 text-fg-3" aria-hidden />}
        action={
          doc.access.can_manage ? (
            <Button size="sm" variant="ghost" onClick={onAccess}>
              Change access
            </Button>
          ) : undefined
        }
      >
        <div className="flex flex-wrap items-center gap-1.5" data-testid="document-access">
          <VisibilityBadge visibility={doc.access.visibility} />
          {doc.access.departments.map((d) => (
            <Badge key={d}>{d}</Badge>
          ))}
          {doc.access.roles.map((r) => (
            <Badge key={r}>{humanize(r)}</Badge>
          ))}
          {doc.access.users.map((u) => (
            <Badge key={u.id}>{u.name}</Badge>
          ))}
        </div>
        <p className="mt-2 text-xs leading-relaxed text-fg-3">{VISIBILITY_HELP[doc.access.visibility] ?? ''}</p>
        <Method>{methodLabel(doc.access.method).toLowerCase()}</Method>
      </SideCard>

      <SideCard title="People and organisations" icon={<Waypoints className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
        {people.length + organisations.length + unlinked.length === 0 ? (
          <p className="text-[13px] text-fg-3">No people or organisations were recognised.</p>
        ) : (
          <div className="space-y-2.5">
            {people.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {people.map((p) => (
                  <EntityChip key={p.id} to={`/people/${p.id}`} icon={<UserRound className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={p.n ? `${p.n} mentions` : undefined}>
                    {p.name}
                  </EntityChip>
                ))}
              </div>
            )}
            {organisations.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {organisations.map((o) => (
                  <EntityChip key={o.entity_id} to={o.entity_id ? `/graph?focus=${encodeURIComponent(o.entity_id)}` : '/graph'} icon={<Building2 className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={[humanize(o.type), o.n ? `${o.n} mentions` : ''].filter(Boolean).join(', ')}>
                    {o.name}
                  </EntityChip>
                ))}
              </div>
            )}
            {unlinked.length > 0 && (
              <div>
                <p className="mb-1.5 text-xs text-fg-3">Mentioned but not in the directory</p>
                <div className="flex flex-wrap gap-1.5">
                  {unlinked.map((u, i) => (
                    <Badge key={i}>{u.name ?? u.text ?? ''}</Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        <Method>{methodLabel(doc.methods.entities).toLowerCase()}</Method>
        <Link to={graphUrl('document', doc.id)} className="mt-2 inline-flex items-center gap-1.5 text-xs text-blue hover:underline">
          <Waypoints className="h-3.5 w-3.5" aria-hidden />
          Show this document in the knowledge graph
        </Link>
      </SideCard>

      <SideCard title="Important dates" icon={<CalendarDays className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
        {doc.important_dates.length === 0 ? (
          <p className="text-[13px] text-fg-3">No dates were found in the text.</p>
        ) : (
          <ul className="space-y-2">
            {doc.important_dates.map((d, i) => (
              <li key={i}>
                <Link to={passageUrl(doc.id, d.start, d.end)} className="block rounded-lg px-2 py-1.5 hover:bg-raised/60">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="tabular text-[13px] font-medium text-fg">{formatDate(d.date)}</span>
                    <span className="text-xs text-fg-3">{humanize(d.label)}</span>
                  </span>
                  <span className="mt-0.5 line-clamp-2 block text-xs leading-relaxed text-fg-3">{d.sentence}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {doc.amounts.length > 0 && (
          <div className="mt-3">
            <p className="mb-1.5 text-xs text-fg-3">Amounts</p>
            <div className="flex flex-wrap gap-1.5">
              {doc.amounts.map((a) => (
                <Badge key={a}>{a}</Badge>
              ))}
            </div>
          </div>
        )}
        <Method>{methodLabel(doc.methods.dates).toLowerCase()}</Method>
      </SideCard>

      <SideCard title="Decisions" icon={<Gavel className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
        {doc.decisions.length === 0 && doc.decision_sentences.length === 0 ? (
          <p className="text-[13px] text-fg-3">No decision wording was found in the text.</p>
        ) : (
          <ul className="space-y-2">
            {doc.decisions.map((d) => (
              <li key={d.id} className="rounded-lg border border-line bg-raised/30 p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Link to={`/decisions/${d.id}`} className="text-[13px] font-medium text-fg hover:text-violet hover:underline">
                    {d.title}
                  </Link>
                  <StatusBadge status={d.status} />
                </div>
                <Link to={passageUrl(doc.id, d.excerpt_start, d.excerpt_end)} className="mt-1 line-clamp-3 block text-xs leading-relaxed text-fg-3 hover:text-fg-2">
                  {d.excerpt}
                </Link>
              </li>
            ))}
            {doc.decisions.length === 0 &&
              doc.decision_sentences.map((s, i) => (
                <li key={i}>
                  <Link to={passageUrl(doc.id, s.start, s.end)} className="block rounded-lg border-l-2 border-blue/50 px-2.5 py-1 text-[13px] leading-relaxed text-fg-2 hover:bg-raised/60">
                    {s.text}
                  </Link>
                </li>
              ))}
          </ul>
        )}
        <Method>{methodLabel(doc.methods.decisions).toLowerCase()}</Method>
      </SideCard>

      <SideCard title="Keywords">
        {doc.keywords.length === 0 ? (
          <p className="text-[13px] text-fg-3">No keywords yet.</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {doc.keywords.map((k) => (
              <Link key={k} to={`/explorer?q=${encodeURIComponent(k)}`} className="rounded-md border border-line-strong bg-raised/60 px-2 py-0.5 text-xs text-fg-2 hover:border-violet/50 hover:text-fg">
                {k}
              </Link>
            ))}
          </div>
        )}
        <Method>{methodLabel(doc.methods.keywords)}</Method>
      </SideCard>

      <SideCard title="Versions" icon={<History className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
        <ul className="space-y-1" data-testid="versions">
          {doc.versions.map((v) => (
            <li key={v.id}>
              <Link
                to={`/documents/${v.id}`}
                aria-current={v.id === doc.id ? 'page' : undefined}
                className={cn('flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-[13px]', v.id === doc.id ? 'bg-raised text-fg' : 'text-fg-2 hover:bg-raised/60')}
              >
                <span className="min-w-0 truncate">
                  <span className="tabular font-medium">Version {v.version}</span> · {formatDate(v.created_at)}
                </span>
                {v.is_current ? <Badge tone="ok">Current</Badge> : <Badge tone="warn">Superseded</Badge>}
              </Link>
            </li>
          ))}
        </ul>
        {doc.versions.length <= 1 && <p className="mt-1.5 text-xs text-fg-3">Uploading a file with the same title and different content creates version 2 and marks this one superseded.</p>}
      </SideCard>
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

type Tab = 'text' | 'original' | 'processing'

export function DocumentPage() {
  const { documentId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const toast = useToast()
  const [tab, setTab] = useState<Tab>('text')
  const [dialog, setDialog] = useState<'edit' | 'access' | 'delete' | 'reprocess' | null>(null)
  const [searchText, setSearchText] = useState('')
  const [currentHit, setCurrentHit] = useState(-1)
  const [watching, setWatching] = useState(false)
  const q = useDebounced(searchText.trim(), 250)

  const start = Number(params.get('start'))
  const end = Number(params.get('end'))
  const passage = useMemo<[number, number] | null>(() => (params.has('start') && params.has('end') && Number.isFinite(start) && Number.isFinite(end) && end > start ? [start, end] : null), [params, start, end])

  const detail = useQuery({ queryKey: ['document', documentId], queryFn: () => api.get<DocumentDetail>(`/api/documents/${documentId}`) })
  const text = useQuery({
    queryKey: ['document-text', documentId],
    queryFn: () => api.get<DocumentText>(`/api/documents/${documentId}/text`),
    enabled: detail.isSuccess && detail.data.status !== 'duplicate',
  })
  const search = useQuery({
    queryKey: ['document-search', documentId, q],
    queryFn: () => api.get<DocumentSearch>(`/api/documents/${documentId}/search`, { q }),
    enabled: q.length >= 2 && detail.isSuccess,
  })
  const hits = q.length >= 2 ? (search.data?.matches ?? []) : []
  useEffect(() => setCurrentHit(hits.length > 0 ? 0 : -1), [search.data, q, hits.length])
  useEffect(() => {
    setTab('text')
    setSearchText('')
    setWatching(false)
  }, [documentId])

  const running = detail.data?.status === 'queued' || detail.data?.status === 'processing'
  const job = useQuery({
    queryKey: ['document-job', documentId],
    queryFn: () => api.get<JobView | null>(`/api/documents/${documentId}/processing`),
    enabled: detail.isSuccess && (watching || running),
    refetchInterval: (query) => (query.state.data && isFinished(query.state.data) ? false : 300),
    staleTime: 0,
  })
  const liveJob = job.data ?? detail.data?.processing ?? null
  const jobFinished = Boolean(job.data && isFinished(job.data))
  useEffect(() => {
    if (!jobFinished || !(watching || running)) return
    setWatching(false)
    void queryClient.invalidateQueries({ queryKey: ['document', documentId] })
    void queryClient.invalidateQueries({ queryKey: ['document-text', documentId] })
    void queryClient.invalidateQueries({ queryKey: ['documents'] })
  }, [jobFinished, watching, running, queryClient, documentId])

  const reprocess = useMutation({
    mutationFn: () => api.post<JobView>(`/api/documents/${documentId}/reprocess`),
    onSuccess: (started) => {
      queryClient.setQueryData(['document-job', documentId], started)
      setWatching(true)
      setDialog(null)
      setTab('processing')
      toast.info('Reprocessing started', 'The pipeline runs again from text extraction.')
    },
    onError: (e) => toast.error('Could not reprocess', errorMessage(e)),
  })
  const remove = useMutation({
    mutationFn: () => api.delete(`/api/documents/${documentId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents'] })
      for (const key of ['home', 'graph', 'insights', 'explorer', 'meetings', 'decisions']) void queryClient.invalidateQueries({ queryKey: [key] })
      toast.ok('Document deleted', 'Its passages, embeddings and the graph edges that relied only on it were removed and the index was rebuilt.')
      navigate('/documents')
    },
    onError: (e) => toast.error('Could not delete', errorMessage(e)),
  })

  const doc = detail.data
  useDocumentTitle(doc?.title ?? 'Document')

  if (detail.isPending) {
    return (
      <Page>
        <div className="space-y-4" role="status" aria-label="Loading document">
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-5 w-1/3" />
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
            <Skeleton className="h-[520px] rounded-xl" />
            <Skeleton className="h-[520px] rounded-xl" />
          </div>
        </div>
      </Page>
    )
  }
  if (detail.isError || !doc) {
    return (
      <Page>
        <ErrorState error={detail.error} what="This document" backTo="/documents" backLabel="Back to Documents" onRetry={() => void detail.refetch()} />
      </Page>
    )
  }

  const isPdf = doc.ext === '.pdf'
  const fileUrl = `/api/documents/${doc.id}/file`
  const tabs: { value: Tab; label: string }[] = [
    { value: 'text', label: 'Extracted text' },
    { value: 'original', label: 'Original file' },
    { value: 'processing', label: 'Processing log' },
  ]

  return (
    <Page wide>
      <Link to="/documents" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-fg-3 hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
        Documents
      </Link>

      <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 gap-3.5">
          <FileTypeTile ext={doc.ext} />
          <div className="min-w-0">
            <h1 className="text-[22px] font-semibold leading-tight text-fg [overflow-wrap:anywhere]">{doc.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-1.5">
              <Badge>{doc.doc_type_label}</Badge>
              {doc.department && <Badge>{doc.department}</Badge>}
              <Badge>Version {doc.version}</Badge>
              <VisibilityBadge visibility={doc.visibility} />
              <DocStatusBadge status={doc.status} />
              {!doc.is_current && <SupersededBadge by={doc.superseded_by_title} />}
              {doc.simulated && <SimulatedBadge />}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a href={fileUrl} download={doc.filename} className={buttonClass('secondary', 'md')}>
            <Download className="h-4 w-4" aria-hidden />
            Download original
          </a>
          {doc.access.can_manage && (
            <>
              <Button icon={<Pencil className="h-4 w-4" />} onClick={() => setDialog('edit')}>
                Edit details
              </Button>
              <Button icon={<RefreshCw className={cn('h-4 w-4', (watching || running) && 'animate-spin')} />} disabled={watching || running} onClick={() => setDialog('reprocess')}>
                Reprocess
              </Button>
              <Button variant="danger" icon={<Trash2 className="h-4 w-4" />} onClick={() => setDialog('delete')}>
                Delete
              </Button>
            </>
          )}
        </div>
      </header>

      {!doc.is_current && doc.superseded_by && (
        <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-warn/35 bg-warn/10 px-4 py-3 text-[13px] text-warn" role="status" data-testid="superseded-banner">
          <History className="h-4 w-4 shrink-0" aria-hidden />
          <span>This version has been superseded. Answers quote the current version unless a question names this one.</span>
          <Link to={`/documents/${doc.superseded_by}`} className="font-medium underline">
            Open {doc.superseded_by_title ?? 'the current version'}
          </Link>
        </div>
      )}
      {doc.status === 'duplicate' && doc.duplicate_of && (
        <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-warn/35 bg-warn/10 px-4 py-3 text-[13px] text-warn" role="status">
          <span>This upload is an identical copy of an existing file, so it was not indexed again.</span>
          <Link to={`/documents/${doc.duplicate_of}`} className="font-medium underline">
            Open {doc.duplicate_of_title ?? 'the existing document'}
          </Link>
        </div>
      )}
      {doc.status === 'error' && (
        <div className="mb-4 rounded-xl border border-danger/35 bg-danger/10 px-4 py-3 text-[13px] text-danger" role="alert">
          Processing failed{doc.error_stage ? ` at the ${humanize(doc.error_stage).toLowerCase()} stage` : ''}: {doc.error || 'no detail was recorded'}. The processing log shows the failing stage; reprocess to try again.
        </div>
      )}
      {(watching || running) && liveJob && (
        <div className="mb-4 rounded-xl border border-blue/30 bg-blue/5 px-4 py-3" role="status">
          <OutcomeLine job={liveJob} />
          <PipelineBar job={liveJob} className="mt-2 max-w-lg" />
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(320px,380px)]">
        <div className="min-w-0 lg:sticky lg:top-[68px] lg:self-start">
          <Tabs items={tabs} value={tab} onChange={setTab} label="Document views" />

          {tab === 'text' && (
            <Card className="mt-3">
              <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2.5 sm:px-4">
                <div className="relative min-w-[180px] flex-1">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
                  <Input
                    aria-label="Search inside this document"
                    placeholder="Search inside this document"
                    className="pl-9"
                    value={searchText}
                    onChange={(e) => setSearchText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && hits.length > 0) setCurrentHit((c) => (e.shiftKey ? (c - 1 + hits.length) % hits.length : (c + 1) % hits.length))
                    }}
                  />
                </div>
                {q.length >= 2 && (
                  <div className="flex items-center gap-1 text-[13px] text-fg-3" role="status" data-testid="doc-search-count">
                    {search.isFetching ? (
                      <Spinner />
                    ) : search.isError ? (
                      <span className="text-danger">Search failed</span>
                    ) : hits.length === 0 ? (
                      'No matches'
                    ) : (
                      <span className="tabular">
                        {currentHit + 1} of {search.data?.total ?? hits.length}
                      </span>
                    )}
                    <Button size="sm" variant="ghost" aria-label="Previous match" disabled={hits.length < 2} onClick={() => setCurrentHit((c) => (c - 1 + hits.length) % hits.length)}>
                      <ChevronUp className="h-4 w-4" />
                    </Button>
                    <Button size="sm" variant="ghost" aria-label="Next match" disabled={hits.length < 2} onClick={() => setCurrentHit((c) => (c + 1) % hits.length)}>
                      <ChevronDown className="h-4 w-4" />
                    </Button>
                  </div>
                )}
                {passage && (
                  <Button size="sm" variant="ghost" icon={<X className="h-3.5 w-3.5" />} onClick={() => setParams({}, { replace: true })}>
                    Clear highlight
                  </Button>
                )}
              </div>
              {passage && (
                <p className="border-b border-line bg-mark/[0.06] px-4 py-2 text-xs text-fg-2" data-testid="passage-note">
                  Showing the cited passage, characters {formatNumber(passage[0])} to {formatNumber(passage[1])} of the extracted text.
                </p>
              )}
              <div className="max-h-[calc(100vh-232px)] min-h-[320px] overflow-y-auto px-4 py-5 sm:px-7">
                {doc.status === 'duplicate' ? (
                  <p className="py-8 text-center text-sm text-fg-3">A duplicate has no text of its own. Open the existing document instead.</p>
                ) : text.isPending ? (
                  <div className="space-y-2.5" role="status" aria-label="Loading text">
                    {Array.from({ length: 10 }, (_, i) => (
                      <Skeleton key={i} className={cn('h-4', i % 3 === 2 ? 'w-8/12' : 'w-full')} />
                    ))}
                  </div>
                ) : text.isError ? (
                  <ErrorState error={text.error} compact onRetry={() => void text.refetch()} />
                ) : (
                  <DocumentViewer doc={text.data} passage={passage} hits={hits} currentHit={currentHit} />
                )}
              </div>
            </Card>
          )}

          {tab === 'original' && (
            <Card className="mt-3 overflow-hidden">
              {isPdf ? (
                <iframe title={`Original file: ${doc.filename}`} src={`${fileUrl}?inline=true`} className="h-[calc(100vh-240px)] min-h-[420px] w-full bg-raised" />
              ) : (
                <div className="flex flex-col items-center px-6 py-14 text-center">
                  <FileTypeTile ext={doc.ext} />
                  <p className="mt-3 text-sm font-medium text-fg">{doc.filename}</p>
                  <p className="mt-1 max-w-md text-[13px] leading-relaxed text-fg-3">
                    {doc.ext.replace('.', '').toUpperCase()} files are not shown inline. The extracted text tab shows what was read from the file; download the original to open it in its own application.
                  </p>
                  <a href={fileUrl} download={doc.filename} className={buttonClass('secondary', 'md', 'mt-4')}>
                    <Download className="h-4 w-4" aria-hidden />
                    Download original ({formatBytes(doc.size)})
                  </a>
                </div>
              )}
            </Card>
          )}

          {tab === 'processing' && (
            <Card className="mt-3 p-4 sm:p-5">
              {liveJob ? (
                <>
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-fg">
                        {liveJob.kind === 'reprocess' ? 'Reprocess run' : liveJob.kind === 'reindex' ? 'Re-index run' : 'Ingestion run'}
                        <span className="ml-2 text-xs font-normal text-fg-3">{formatDateTime(liveJob.started_at ?? liveJob.created_at)}</span>
                      </p>
                      <div className="mt-1">
                        <OutcomeLine job={liveJob} />
                      </div>
                    </div>
                    <PipelineBar job={liveJob} className="w-full max-w-[260px]" />
                  </div>
                  <PipelineStages job={liveJob} />
                </>
              ) : (
                <p className="py-8 text-center text-sm text-fg-3">No processing run is recorded for this document.</p>
              )}
            </Card>
          )}
        </div>

        <aside className="min-w-0" aria-label="Document intelligence">
          <Intelligence doc={doc} onAccess={() => setDialog('access')} />
        </aside>
      </div>

      {dialog === 'edit' && <EditDialog doc={doc} onClose={() => setDialog(null)} />}
      {dialog === 'access' && <AccessDialog doc={doc} onClose={() => setDialog(null)} />}
      {dialog === 'reprocess' && (
        <ConfirmDialog
          title="Reprocess this document?"
          body="The pipeline runs again from text extraction: the text is re-read, re-classified, re-chunked and re-indexed, and the graph edges from this document are rebuilt. Corrections made by a person are kept."
          confirmLabel="Reprocess"
          busy={reprocess.isPending}
          onConfirm={() => reprocess.mutate()}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'delete' && (
        <ConfirmDialog
          title="Delete this document?"
          body={
            <>
              "{doc.title}" is removed together with its file, passages, embeddings and every graph edge whose only evidence was this document. The index is rebuilt. This cannot be undone.
            </>
          }
          confirmLabel="Delete document"
          danger
          busy={remove.isPending}
          onConfirm={() => remove.mutate()}
          onClose={() => setDialog(null)}
        />
      )}
    </Page>
  )
}
