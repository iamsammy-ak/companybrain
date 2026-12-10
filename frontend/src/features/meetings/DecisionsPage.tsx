import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CalendarDays, Check, ClipboardPaste, FolderKanban, Gavel, ListChecks, Pencil, Search, UserRoundX, Users } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { ActionItemList, ActionItemOut, DecisionList, DecisionOut, JobView, MeetingList, MeetingOut, MetaOptions, ProjectList, UploadResponse } from '../../api/types'
import { StatusBadge } from '../../components/badges'
import { EvidenceQuote } from '../../components/Evidence'
import { Dialog, SidePanel, useToast } from '../../components/ui/overlay'
import { Badge, Button, Card, Checkbox, EntityChip, Field, Input, MetaList, PersonLink, Select, Skeleton, Spinner, Tabs, Textarea } from '../../components/ui/primitives'
import { EmptyState, ErrorState, FormError, LoadingCards, LoadingRows, Page, PageHeader } from '../../components/ui/states'
import { DataTable, type Column } from '../../components/ui/table'
import { cn, formatDate, formatMonth, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'
import { useSession } from '../../state/session'
import { OutcomeLine, PipelineBar, isFinished } from '../documents/PipelineProgress'
import { UploadPanel } from '../documents/UploadPanel'
import { ActionEditDialog, DecisionEditDialog } from './corrections'
import { sameText } from './sameText'

type Tab = 'meetings' | 'decisions' | 'actions'
const MEETING_REFRESH = [['meetings'], ['decisions'], ['action-items'], ['documents'], ['home'], ['insights'], ['graph'], ['notifications']]

function useMeta() {
  return useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
}

/* ---------------------------------------------------------- Paste notes */

function PasteNotesDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [documentId, setDocumentId] = useState<string | null>(null)
  const submit = useMutation({
    mutationFn: () => api.post<UploadResponse>('/api/meetings/text', { title: title.trim(), text }),
    onSuccess: (response) => {
      const result = response.results[0]
      if (result?.accepted && result.document_id) setDocumentId(result.document_id)
    },
  })
  const rejected = submit.data && !submit.data.results[0]?.accepted ? (submit.data.results[0]?.error ?? 'The notes were rejected.') : null
  const jobs = useQuery({
    queryKey: ['processing-jobs', documentId],
    queryFn: () => api.get<JobView[]>('/api/processing/jobs', { document_ids: documentId }),
    enabled: Boolean(documentId),
    refetchInterval: (query) => (query.state.data?.[0] && isFinished(query.state.data[0]) ? false : 300),
  })
  const job = jobs.data?.[0]
  const finished = Boolean(job && isFinished(job))
  const detail = useQuery({
    queryKey: ['document', documentId],
    queryFn: () => api.get<{ meeting?: { id?: string } | null }>(`/api/documents/${documentId}`),
    enabled: finished && job?.status === 'done',
  })
  useEffect(() => {
    if (finished) for (const key of MEETING_REFRESH) void queryClient.invalidateQueries({ queryKey: key })
  }, [finished, queryClient])
  const meetingId = detail.data?.meeting?.id

  return (
    <Dialog
      title="Paste meeting notes"
      description="Notes go through the same pipeline as an uploaded transcript: participants, topics, decisions, action items and risks are extracted and each one links back to its sentence."
      size="lg"
      onClose={onClose}
      footer={
        documentId ? (
          <>
            <Button variant="ghost" onClick={onClose}>
              Close
            </Button>
            {meetingId && (
              <Link to={`/meetings/${meetingId}`} className="inline-flex h-9 items-center rounded-lg bg-violet-solid px-3.5 text-sm font-medium text-white hover:bg-violet-solid/90">
                Open the meeting report
              </Link>
            )}
          </>
        ) : (
          <>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" loading={submit.isPending} disabled={!title.trim() || text.trim().length < 20} onClick={() => submit.mutate()}>
              Process notes
            </Button>
          </>
        )
      }
    >
      {documentId ? (
        <div className="space-y-3" role="status">
          <p className="text-sm font-medium text-fg">{title}</p>
          {job ? (
            <>
              <PipelineBar job={job} />
              <OutcomeLine job={job} />
            </>
          ) : (
            <p className="flex items-center gap-2 text-[13px] text-fg-3">
              <Spinner /> Queued for processing
            </p>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <Field label="Meeting title">{(id) => <Input id={id} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} data-autofocus placeholder="For example: Facilities sync, 24 November" />}</Field>
          <Field label="Notes or transcript" hint="Speaker labels (Name: text) and lines starting with Decision:, Action: or Risk: are recognised. At least 20 characters.">
            {(id) => <Textarea id={id} rows={12} value={text} onChange={(e) => setText(e.target.value)} className="font-mono text-[13px]" />}
          </Field>
          {rejected && <FormError error={new Error(rejected)} />}
          <FormError error={submit.error} />
        </div>
      )}
    </Dialog>
  )
}

/* -------------------------------------------------------------- Meetings */

function MeetingCard({ meeting }: { meeting: MeetingOut }) {
  const c = meeting.counts
  return (
    <Card as="li" className="transition-colors hover:border-line-strong">
      <Link to={`/meetings/${meeting.id}`} className="block p-4" data-testid="meeting-card">
        <span className="flex flex-wrap items-center gap-1.5">
          <Badge tone="violet">{meeting.meeting_type_label}</Badge>
          {meeting.department && <Badge>{meeting.department}</Badge>}
          <span className="tabular ml-auto text-xs text-fg-3">{meeting.date ? formatDate(meeting.date) : 'Not dated'}</span>
        </span>
        <span className="mt-2.5 block text-[15px] font-semibold leading-snug text-fg">{meeting.title}</span>
        <span className="mt-1.5 line-clamp-2 block text-[13px] leading-relaxed text-fg-3">{meeting.summary}</span>
        <span className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-3">
          {meeting.chair && <span>Chair: {meeting.chair.name}</span>}
          <span className="inline-flex items-center gap-1">
            <Users className="h-3 w-3" aria-hidden />
            {c.participants ?? 0} participants
          </span>
          <span className="inline-flex items-center gap-1">
            <Gavel className="h-3 w-3" aria-hidden />
            {c.decisions ?? 0} decisions
          </span>
          <span className="inline-flex items-center gap-1">
            <ListChecks className="h-3 w-3" aria-hidden />
            {c.action_items ?? 0} actions
            {(c.open_action_items ?? 0) > 0 ? `, ${c.open_action_items} open` : ''}
          </span>
          {(c.overdue_action_items ?? 0) > 0 && (
            <span className="inline-flex items-center gap-1 font-medium text-danger">
              <AlertTriangle className="h-3 w-3" aria-hidden />
              {c.overdue_action_items} overdue
            </span>
          )}
        </span>
      </Link>
    </Card>
  )
}

function MeetingsTab() {
  const { me } = useSession()
  const [params, setUrl] = useUrlState()
  const meta = useMeta()
  const [text, setText] = useState(params.get('q') ?? '')
  const [pasting, setPasting] = useState(false)
  const q = useDebounced(text.trim(), 250)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  const department = params.get('department') ?? ''
  const type = params.get('type') ?? ''
  const list = useQuery({
    queryKey: ['meetings', { q: params.get('q') ?? '', department, type }],
    queryFn: () => api.get<MeetingList>('/api/meetings', { q: params.get('q'), department, meeting_type: type }),
    placeholderData: keepPreviousData,
  })
  const filtered = Boolean(params.get('q') || department || type)

  return (
    <div>
      {me.permissions.can_upload && (
        <div className="mb-5">
          <UploadPanel endpoint="/api/meetings/upload" title="Drop meeting transcripts or notes here" hint="Each file becomes a meeting with a structured report." refresh={MEETING_REFRESH} showAccess={false} meetingLinks />
          <Button className="mt-2" size="sm" variant="ghost" icon={<ClipboardPaste className="h-3.5 w-3.5" />} onClick={() => setPasting(true)}>
            Or paste notes as text
          </Button>
        </div>
      )}
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search meetings" placeholder="Search meetings" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Department" className="!w-auto min-w-[170px]" value={department} onChange={(e) => setUrl({ department: e.target.value })}>
          <option value="">All departments</option>
          {meta.data?.departments.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </Select>
        <Select aria-label="Meeting type" className="!w-auto min-w-[170px]" value={type} onChange={(e) => setUrl({ type: e.target.value })}>
          <option value="">All meeting types</option>
          {meta.data?.meeting_types.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </Select>
      </div>
      {list.isPending && <LoadingCards count={4} height="h-40" className="xl:grid-cols-2" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (list.data.items.length === 0 ? (
          <EmptyState icon={<Users className="h-5 w-5" />} title={filtered ? 'No meetings match' : 'No meetings yet'} body={filtered ? 'Change the search or the filters.' : 'Upload a transcript or paste notes to get a structured report with decisions and action items.'} />
        ) : (
          <>
            <p className="tabular mb-2.5 text-[13px] text-fg-3" role="status" data-testid="meetings-total">
              {list.data.total} {list.data.total === 1 ? 'meeting' : 'meetings'}
            </p>
            <ul className="grid gap-3 xl:grid-cols-2">
              {list.data.items.map((m) => (
                <MeetingCard key={m.id} meeting={m} />
              ))}
            </ul>
          </>
        ))}
      {pasting && <PasteNotesDialog onClose={() => setPasting(false)} />}
    </div>
  )
}

/* ------------------------------------------------------------- Decisions */

function NoOwner() {
  return (
    <Badge tone="warn" icon={<UserRoundX className="h-3 w-3" aria-hidden />}>
      No owner assigned
    </Badge>
  )
}

function DecisionEntry({ decision }: { decision: DecisionOut }) {
  return (
    <li className="relative pl-6" data-testid="decision-entry">
      <span className={cn('absolute left-0 top-1.5 h-2.5 w-2.5 -translate-x-[5.5px] rounded-full border-2 border-bg', decision.has_owner ? 'bg-violet' : 'bg-warn')} aria-hidden />
      <div className="rounded-xl border border-line bg-panel p-4 transition-colors hover:border-line-strong">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          <span className="tabular text-xs text-fg-3">{decision.date ? formatDate(decision.date) : 'Not dated'}</span>
          {decision.department && <Badge>{decision.department}</Badge>}
          <StatusBadge status={decision.status} />
          {!decision.has_owner && <NoOwner />}
        </div>
        <Link to={`/decisions/${decision.id}`} className="mt-2 block text-[15px] font-semibold leading-snug text-fg hover:text-violet hover:underline">
          {decision.title}
        </Link>
        {!sameText(decision.description, decision.source?.excerpt) && <p className="mt-1.5 text-[13.5px] leading-relaxed text-fg-2">{decision.description}</p>}
        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-3">
          {decision.owner && (
            <span>
              Owner: <PersonLink person={decision.owner} className="text-fg-2" />
            </span>
          )}
          {decision.decided_by.length > 0 && <span>Decided by {decision.decided_by.map((p) => p.name).join(', ')}</span>}
          {decision.project && (
            <Link to={`/projects/${decision.project.id}`} className="inline-flex items-center gap-1 text-fg-2 hover:text-violet hover:underline">
              <FolderKanban className="h-3 w-3" aria-hidden />
              {decision.project.name}
            </Link>
          )}
          {decision.meeting && (
            <Link to={`/meetings/${decision.meeting.id}`} className="inline-flex items-center gap-1 text-fg-2 hover:text-violet hover:underline">
              <Users className="h-3 w-3" aria-hidden />
              {decision.meeting.title}
            </Link>
          )}
        </div>
        {decision.source && <EvidenceQuote className="mt-3" text={decision.source.excerpt} documentTitle={decision.source.document_title} url={decision.source.url} clamp />}
      </div>
    </li>
  )
}

function DecisionsTab() {
  const [params, setUrl] = useUrlState()
  const meta = useMeta()
  const projects = useQuery({ queryKey: ['projects', 'all'], queryFn: () => api.get<ProjectList>('/api/projects'), staleTime: 5 * 60_000 })
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  const department = params.get('department') ?? ''
  const status = params.get('status') ?? ''
  const project = params.get('project') ?? ''
  const noOwner = params.get('owner') === 'none'
  const list = useQuery({
    queryKey: ['decisions', { q: params.get('q') ?? '', department, status, project, noOwner }],
    queryFn: () => api.get<DecisionList>('/api/decisions', { q: params.get('q'), department, status, project_id: project, has_owner: noOwner ? false : undefined }),
    placeholderData: keepPreviousData,
  })

  const groups = useMemo(() => {
    const map = new Map<string, DecisionOut[]>()
    for (const d of list.data?.items ?? []) {
      const key = d.date ? d.date.slice(0, 7) : ''
      map.set(key, [...(map.get(key) ?? []), d])
    }
    return [...map.entries()].sort((a, b) => (a[0] < b[0] ? 1 : -1))
  }, [list.data])
  const filtered = Boolean(params.get('q') || department || status || project || noOwner)

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search decisions" placeholder="Search decisions" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Department" className="!w-auto min-w-[160px]" value={department} onChange={(e) => setUrl({ department: e.target.value })}>
          <option value="">All departments</option>
          {meta.data?.departments.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </Select>
        <Select aria-label="Project" className="!w-auto min-w-[160px]" value={project} onChange={(e) => setUrl({ project: e.target.value })}>
          <option value="">All projects</option>
          {projects.data?.items.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <Select aria-label="Status" className="!w-auto min-w-[140px]" value={status} onChange={(e) => setUrl({ status: e.target.value })}>
          <option value="">All statuses</option>
          {meta.data?.decision_statuses.map((s) => (
            <option key={s} value={s}>
              {humanize(s)}
            </option>
          ))}
        </Select>
      </div>
      <div className="mb-5 flex flex-wrap items-center gap-x-5 gap-y-2">
        <Checkbox checked={noOwner} onChange={(v) => setUrl({ owner: v ? 'none' : null })}>
          Only decisions without an owner{list.data ? ` (${list.data.without_owner})` : ''}
        </Checkbox>
        {list.data && (
          <span className="tabular ml-auto text-[13px] text-fg-3" role="status" data-testid="decisions-total">
            {list.data.total} {list.data.total === 1 ? 'decision' : 'decisions'}
          </span>
        )}
      </div>

      {list.isPending && <LoadingRows rows={5} className="[&>*]:h-28" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (list.data.items.length === 0 ? (
          <EmptyState icon={<Gavel className="h-5 w-5" />} title={filtered ? 'No decisions match' : 'No decisions yet'} body={filtered ? 'Change the search or the filters.' : 'Decisions are extracted from meeting transcripts and documents, each linked to the sentence that states it.'} />
        ) : (
          <div className="space-y-8" data-testid="decision-timeline">
            {groups.map(([month, items]) => (
              <section key={month || 'undated'} aria-label={month ? formatMonth(month) : 'Not dated'}>
                <h2 className="mb-3 flex items-center gap-2 text-[13px] font-semibold text-fg">
                  <CalendarDays className="h-3.5 w-3.5 text-violet" aria-hidden />
                  {month ? formatMonth(month) : 'Not dated'}
                  <span className="tabular text-xs font-normal text-fg-3">
                    {items.length} {items.length === 1 ? 'decision' : 'decisions'}
                  </span>
                </h2>
                <ol className="ml-1.5 space-y-3 border-l border-line-strong">
                  {items.map((d) => (
                    <DecisionEntry key={d.id} decision={d} />
                  ))}
                </ol>
              </section>
            ))}
          </div>
        ))}
    </div>
  )
}

function DecisionPanel({ decisionId, onClose }: { decisionId: string; onClose: () => void }) {
  const [editing, setEditing] = useState(false)
  const decision = useQuery({ queryKey: ['decision', decisionId], queryFn: () => api.get<DecisionOut>(`/api/decisions/${decisionId}`) })
  const d = decision.data
  return (
    <SidePanel label="Decision" title="Decision" onClose={onClose} width="max-w-[540px]">
      {decision.isPending && (
        <div className="space-y-3 p-5" role="status" aria-label="Loading decision">
          <Skeleton className="h-6 w-3/4" />
          <Skeleton className="h-24" />
          <Skeleton className="h-32" />
        </div>
      )}
      {decision.isError && (
        <div className="p-5">
          <ErrorState error={decision.error} what="This decision" compact onRetry={() => void decision.refetch()} />
        </div>
      )}
      {d && (
        <div className="space-y-5 p-5" data-testid="decision-detail">
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <StatusBadge status={d.status} />
              {d.department && <Badge>{d.department}</Badge>}
              {!d.has_owner && <NoOwner />}
              {d.origin === 'user' && <Badge tone="blue">Corrected by a person</Badge>}
            </div>
            <h2 className="mt-2.5 text-lg font-semibold leading-snug text-fg">{d.title}</h2>
            <p className="mt-2 text-[14px] leading-relaxed text-fg-2">{d.description}</p>
          </div>
          <Button size="sm" icon={<Pencil className="h-3.5 w-3.5" />} onClick={() => setEditing(true)}>
            Correct this decision
          </Button>
          <MetaList
            items={[
              { label: 'Date', value: d.date ? formatDate(d.date) : 'Not dated' },
              { label: 'Owner', value: d.owner ? <PersonLink person={d.owner} /> : <span className="text-warn">No owner assigned</span> },
              { label: 'Decided by', value: d.decided_by.length > 0 ? d.decided_by.map((p, i) => <span key={p.id}>{i > 0 ? ', ' : ''}<PersonLink person={p} /></span>) : 'Not recorded' },
              { label: 'Affects', value: d.affects.length > 0 ? d.affects.join(', ') : 'Not recorded' },
            ]}
          />
          {(d.project || d.meeting) && (
            <div className="flex flex-wrap gap-1.5">
              {d.project && (
                <EntityChip to={`/projects/${d.project.id}`} icon={<FolderKanban className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
                  {d.project.name}
                </EntityChip>
              )}
              {d.meeting && (
                <EntityChip to={`/meetings/${d.meeting.id}`} icon={<Users className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
                  {d.meeting.title}
                </EntityChip>
              )}
            </div>
          )}
          {d.rationale && (
            <section>
              <h3 className="mb-1.5 text-[13px] font-semibold text-fg">Why</h3>
              <p className="text-[13.5px] leading-relaxed text-fg-2">{d.rationale}</p>
            </section>
          )}
          {d.alternatives && d.alternatives.length > 0 && (
            <section>
              <h3 className="mb-2 text-[13px] font-semibold text-fg">Alternatives considered</h3>
              <ul className="space-y-2">
                {d.alternatives.map((a, i) => (
                  <li key={i} className="rounded-lg border border-line bg-raised/30 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={a.outcome === 'chosen' ? 'ok' : 'neutral'} icon={a.outcome === 'chosen' ? <Check className="h-3 w-3" aria-hidden /> : undefined}>
                        {humanize(a.outcome)}
                      </Badge>
                      <span className="text-[13px] font-medium text-fg">{[a.label, a.name].filter(Boolean).join(': ')}</span>
                    </div>
                    {a.reason && <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">{a.reason}</p>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <h3 className="mb-2 text-[13px] font-semibold text-fg">Source</h3>
            {d.source ? <EvidenceQuote text={d.source.excerpt} documentTitle={d.source.document_title} url={d.source.url} /> : <p className="text-[13px] text-fg-3">No source excerpt is linked to this decision.</p>}
          </section>
        </div>
      )}
      {editing && d && <DecisionEditDialog decision={d} onClose={() => setEditing(false)} />}
    </SidePanel>
  )
}

/* ---------------------------------------------------------- Action items */

function ActionsTab() {
  const [params, setUrl] = useUrlState()
  const queryClient = useQueryClient()
  const toast = useToast()
  const [editing, setEditing] = useState<ActionItemOut | null>(null)
  const status = params.get('status') ?? ''
  const overdue = params.get('overdue') === 'true'
  const list = useQuery({
    queryKey: ['action-items', { status, overdue }],
    queryFn: () => api.get<ActionItemList>('/api/action-items', { status, overdue: overdue || undefined }),
    placeholderData: keepPreviousData,
  })
  const markDone = useMutation({
    mutationFn: (item: ActionItemOut) => api.patch<ActionItemOut>(`/api/action-items/${item.id}`, { status: 'done' }),
    onSuccess: () => {
      for (const key of ['action-items', 'meeting', 'meetings', 'insights', 'home']) void queryClient.invalidateQueries({ queryKey: [key] })
      toast.ok('Marked as done')
    },
    onError: (e) => toast.error('Could not update the action item', errorMessage(e)),
  })

  const columns: Column<ActionItemOut>[] = [
    {
      key: 'text',
      header: 'Action',
      sort: (a) => a.text,
      csv: (a) => a.text,
      cell: (a) => (
        <div className="min-w-[220px] max-w-[520px]">
          <p className="text-[13.5px] leading-snug text-fg">{a.text}</p>
          <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-fg-3">
            {a.meeting && (
              <Link to={`/meetings/${a.meeting.id}`} className="hover:text-violet hover:underline">
                {a.meeting.title}
              </Link>
            )}
            {a.source && (
              <Link to={a.source.url} className="text-blue hover:underline">
                Source sentence
              </Link>
            )}
          </p>
        </div>
      ),
    },
    { key: 'owner', header: 'Owner', sort: (a) => a.owner_name, csv: (a) => a.owner_name, cell: (a) => (a.owner ? <PersonLink person={a.owner} /> : a.owner_name ? a.owner_name : <span className="text-warn">No owner</span>) },
    {
      key: 'deadline',
      header: 'Deadline',
      sort: (a) => a.deadline ?? '',
      csv: (a) => a.deadline,
      cell: (a) => <span className={cn('tabular whitespace-nowrap', a.overdue && 'font-medium text-danger')}>{a.deadline ? formatDate(a.deadline) : 'None'}</span>,
    },
    { key: 'status', header: 'Status', sort: (a) => (a.overdue ? '0' : a.status), csv: (a) => (a.overdue ? 'overdue' : a.status), cell: (a) => (a.overdue ? <Badge tone="danger">Overdue</Badge> : <StatusBadge status={a.status} />) },
    { key: 'project', header: 'Project', sort: (a) => a.project?.name ?? '', csv: (a) => a.project?.name, hideOnMobile: true, cell: (a) => (a.project ? <Link to={`/projects/${a.project.id}`} className="hover:text-violet hover:underline">{a.project.name}</Link> : <span className="text-fg-3">None</span>) },
    {
      key: 'do',
      header: '',
      cell: (a) => (
        <div className="flex justify-end gap-1">
          {a.status === 'open' && (
            <Button size="sm" variant="ghost" icon={<Check className="h-3.5 w-3.5" />} disabled={markDone.isPending} onClick={() => markDone.mutate(a)}>
              Done
            </Button>
          )}
          <Button size="sm" variant="ghost" aria-label={`Correct: ${a.text}`} onClick={() => setEditing(a)}>
            <Pencil className="h-3.5 w-3.5" />
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-1.5" role="group" aria-label="Status">
        {[
          { key: '', label: 'All', count: list.data?.total, on: !status && !overdue, set: { status: null, overdue: null } },
          { key: 'open', label: 'Open', count: list.data?.counts.open, on: status === 'open' && !overdue, set: { status: 'open', overdue: null } },
          { key: 'overdue', label: 'Overdue', count: list.data?.counts.overdue, on: overdue, set: { status: null, overdue: 'true' } },
          { key: 'done', label: 'Done', count: list.data?.counts.done, on: status === 'done' && !overdue, set: { status: 'done', overdue: null } },
        ].map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={f.on}
            onClick={() => setUrl(f.set)}
            className={cn('inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition-colors', f.on ? 'border-violet/50 bg-violet/15 text-fg' : 'border-line-strong bg-panel text-fg-2 hover:text-fg')}
          >
            {f.label}
            {typeof f.count === 'number' && !(f.key === '' && (status || overdue)) && <span className="tabular text-xs text-fg-3">{f.count}</span>}
          </button>
        ))}
      </div>
      {list.isPending && <LoadingRows rows={8} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data && (
        <DataTable
          columns={columns}
          rows={list.data.items}
          rowKey={(a) => a.id}
          caption="Action items"
          pageSize={15}
          exportName="companybrain-action-items"
          initialSort={{ key: 'deadline', dir: 'asc' }}
          empty={overdue ? 'No overdue action items in the meetings you can see.' : 'No action items in the meetings you can see.'}
        />
      )}
      {editing && <ActionEditDialog action={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

export function DecisionsPage() {
  useDocumentTitle('Decisions & Meetings')
  const { decisionId } = useParams()
  const navigate = useNavigate()
  const [params, setUrl] = useUrlState()
  const raw = params.get('tab')
  const tab: Tab = raw === 'meetings' || raw === 'actions' || raw === 'decisions' ? raw : decisionId ? 'decisions' : 'meetings'
  const meetings = useQuery({ queryKey: ['meetings', { q: '', department: '', type: '' }], queryFn: () => api.get<MeetingList>('/api/meetings'), staleTime: 30_000 })
  const decisions = useQuery({ queryKey: ['decisions', 'count'], queryFn: () => api.get<DecisionList>('/api/decisions'), staleTime: 30_000 })
  const actions = useQuery({ queryKey: ['action-items', 'count'], queryFn: () => api.get<ActionItemList>('/api/action-items'), staleTime: 30_000 })
  const search = params.toString()

  return (
    <Page>
      <PageHeader title="Decisions & Meetings" description="Meeting transcripts become structured reports. Every decision and action item links back to the sentence it came from, and the timeline keeps the history of what was decided." />
      <Tabs
        label="Decisions and meetings"
        className="mb-5"
        value={tab}
        onChange={(next) => {
          if (decisionId) navigate(`/decisions?tab=${next}`)
          else setUrl({ tab: next, q: null, department: null, status: null, project: null, owner: null, type: null, overdue: null }, { replace: false })
        }}
        items={[
          { value: 'meetings', label: 'Meetings', count: meetings.data?.total },
          { value: 'decisions', label: 'Decision timeline', count: decisions.data?.total },
          { value: 'actions', label: 'Action items', count: actions.data?.total },
        ]}
      />
      {tab === 'meetings' && <MeetingsTab />}
      {tab === 'decisions' && <DecisionsTab />}
      {tab === 'actions' && <ActionsTab />}
      {decisionId && <DecisionPanel decisionId={decisionId} onClose={() => navigate(`/decisions?${search || 'tab=decisions'}`)} />}
    </Page>
  )
}
