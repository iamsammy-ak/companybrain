import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlarmClockOff, ArrowLeft, BookMarked, Building2, CheckSquare, FileText, Gavel, Handshake, MessagesSquare, Users, Waypoints, type LucideIcon } from 'lucide-react'
import { api } from '../../api/client'
import type { PersonRef, ProjectDetail } from '../../api/types'
import { HealthBadge, StatusBadge, SupersededBadge } from '../../components/badges'
import { RecordRow, RecordSection } from '../../components/RecordList'
import { Avatar, Badge, Card, EntityChip, MetaList, PersonLink, Skeleton, buttonClass } from '../../components/ui/primitives'
import { ErrorState, Page } from '../../components/ui/states'
import { formatDate, formatEur, humanize } from '../../lib/format'
import { useDocumentTitle } from '../../lib/hooks'
import { graphUrl, recordUrl } from '../../lib/records'

interface DocRow {
  id: string
  title: string
  doc_type_label?: string
  date?: string | null
  department?: string
  primary?: boolean
  superseded?: boolean
}
interface MeetingRow {
  id: string
  title: string
  date?: string | null
  department?: string
}
interface DecisionRow {
  id: string
  title: string
  date?: string | null
  status?: string
  owner?: PersonRef | null
}
interface ActionRow {
  id: string
  text: string
  owner?: PersonRef | null
  deadline?: string | null
  status?: string
  meeting_id?: string | null
  overdue?: boolean
}
interface MemoryRow {
  id: string
  title: string
  category?: string
  date?: string | null
}
interface TimelineRow {
  date?: string | null
  kind: string
  id: string
  title: string
  detail?: string
}

const TIMELINE_ICON: Record<string, LucideIcon> = { document: FileText, meeting: Users, decision: Gavel, memory: BookMarked, action_item: CheckSquare }

export function ProjectPage() {
  const { projectId = '' } = useParams()
  const project = useQuery({ queryKey: ['project', projectId], queryFn: () => api.get<ProjectDetail>(`/api/projects/${projectId}`) })
  useDocumentTitle(project.data?.name ?? 'Project')

  if (project.isPending) {
    return (
      <Page>
        <div className="space-y-4" role="status" aria-label="Loading project">
          <Skeleton className="h-40 rounded-xl" />
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-48 rounded-xl" />
            <Skeleton className="h-48 rounded-xl" />
          </div>
        </div>
      </Page>
    )
  }
  if (project.isError) {
    return (
      <Page>
        <ErrorState error={project.error} what="This project" backTo="/projects" backLabel="Back to Projects" onRetry={() => void project.refetch()} />
      </Page>
    )
  }

  const p = project.data
  const documents = p.documents as unknown as DocRow[]
  const meetings = p.meetings as unknown as MeetingRow[]
  const decisions = p.decisions as unknown as DecisionRow[]
  const actions = p.action_items as unknown as ActionRow[]
  const memories = p.memories as unknown as MemoryRow[]
  const timeline = p.timeline as unknown as TimelineRow[]

  return (
    <Page>
      <Link to="/projects" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-fg-3 hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
        Projects
      </Link>

      <Card className="mb-4 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 max-w-3xl">
            <div className="flex flex-wrap items-center gap-1.5">
              <HealthBadge health={p.health} label={p.health_label} />
              <StatusBadge status={p.status} label={p.status_label} />
              <Badge>{p.department}</Badge>
            </div>
            <h1 className="mt-2.5 text-[24px] font-semibold leading-tight tracking-[-0.02em] text-fg">{p.name}</h1>
            <p className="mt-2 text-[14px] leading-relaxed text-fg-2">{p.description || p.summary}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link to={`/ask?q=${encodeURIComponent(`Summarize all documents related to ${p.name}.`)}`} className={buttonClass('primary', 'md')}>
              <MessagesSquare className="h-4 w-4" aria-hidden />
              Ask about this project
            </Link>
            <Link to={graphUrl('project', p.id)} className={buttonClass('secondary', 'md')}>
              <Waypoints className="h-4 w-4" aria-hidden />
              Show in graph
            </Link>
          </div>
        </div>

        {p.stale && (
          <p className="mt-4 flex items-center gap-2 rounded-lg border border-warn/35 bg-warn/10 px-3 py-2 text-[13px] text-warn" role="status" data-testid="stale-note">
            <AlarmClockOff className="h-4 w-4 shrink-0" aria-hidden />
            No document, meeting or decision has been recorded for this project in {p.days_since_update} days.
          </p>
        )}

        <div className="mt-5 grid gap-6 border-t border-line pt-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <MetaList
            items={[
              { label: 'Project lead', value: <PersonLink person={p.lead} /> },
              { label: 'Sponsor', value: <PersonLink person={p.sponsor} /> },
              { label: 'Budget', value: <span className="tabular">{formatEur(p.budget_eur)}</span> },
              { label: 'Started', value: p.start_date ? formatDate(p.start_date) : 'Not recorded' },
              { label: 'Target date', value: p.target_date ? formatDate(p.target_date) : 'Not recorded' },
              { label: 'Last update', value: p.last_update ? `${formatDate(p.last_update)}${typeof p.days_since_update === 'number' ? ` (${p.days_since_update} days ago)` : ''}` : 'None recorded' },
            ]}
          />
          <div className="space-y-4">
            <div>
              <h2 className="mb-2 text-xs font-medium text-fg-3">Team</h2>
              {p.members.length === 0 ? (
                <p className="text-[13px] text-fg-3">No members recorded besides the lead and sponsor.</p>
              ) : (
                <ul className="flex flex-wrap gap-2">
                  {p.members.map((m) => (
                    <li key={m.id}>
                      <Link to={`/people/${m.id}`} className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-raised/50 py-1 pl-1 pr-3 text-[13px] text-fg-2 hover:border-violet/50 hover:text-fg" title={m.title}>
                        <Avatar name={m.name} size={22} />
                        {m.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {(p.suppliers.length > 0 || p.customers.length > 0) && (
              <div>
                <h2 className="mb-2 text-xs font-medium text-fg-3">Suppliers and customers</h2>
                <div className="flex flex-wrap gap-1.5">
                  {p.suppliers.map((s) => (
                    <EntityChip key={s.id} to={graphUrl('supplier', s.id)} icon={<Building2 className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title="Supplier">
                      {s.name}
                    </EntityChip>
                  ))}
                  {p.customers.map((c) => (
                    <EntityChip key={c.id} to={graphUrl('customer', c.id)} icon={<Handshake className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title="Customer">
                      {c.name}
                    </EntityChip>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <RecordSection title="Documents" count={documents.length} empty="No document you can see is linked to this project.">
            {documents.map((d) => (
              <RecordRow
                key={d.id}
                to={`/documents/${d.id}`}
                title={d.title}
                meta={[d.doc_type_label, d.department, d.date ? formatDate(d.date) : null].filter(Boolean).join(' · ')}
                trailing={d.superseded ? <SupersededBadge /> : d.primary ? <Badge tone="violet">Project document</Badge> : <Badge>Mentions it</Badge>}
              />
            ))}
          </RecordSection>
          <RecordSection title="Decisions" count={decisions.length} empty="No decision you can see is linked to this project.">
            {decisions.map((d) => (
              <RecordRow key={d.id} to={`/decisions/${d.id}`} title={d.title} meta={[d.date ? formatDate(d.date) : null, d.owner ? `Owner: ${d.owner.name}` : 'No owner assigned'].filter(Boolean).join(' · ')} trailing={d.status ? <StatusBadge status={d.status} /> : undefined} />
            ))}
          </RecordSection>
          <RecordSection title="Meetings" count={meetings.length} empty="No meeting you can see discussed this project.">
            {meetings.map((m) => (
              <RecordRow key={m.id} to={`/meetings/${m.id}`} title={m.title} meta={[m.date ? formatDate(m.date) : null, m.department].filter(Boolean).join(' · ')} />
            ))}
          </RecordSection>
          <RecordSection title="Action items" count={actions.length} empty="No action item you can see belongs to this project.">
            {actions.map((a) => (
              <RecordRow
                key={a.id}
                to={a.meeting_id ? `/meetings/${a.meeting_id}` : '/decisions?tab=actions'}
                title={a.text}
                meta={[a.owner ? a.owner.name : 'No owner', a.deadline ? `due ${formatDate(a.deadline)}` : 'no deadline'].join(' · ')}
                trailing={a.overdue ? <Badge tone="danger">Overdue</Badge> : a.status ? <StatusBadge status={a.status} /> : undefined}
              />
            ))}
          </RecordSection>
          <RecordSection title="Company memory" count={memories.length} empty="No memory record you can see is linked to this project.">
            {memories.map((m) => (
              <RecordRow key={m.id} to={`/memory/${m.id}`} title={m.title} meta={[m.category ? humanize(m.category) : null, m.date ? formatDate(m.date) : null].filter(Boolean).join(' · ')} />
            ))}
          </RecordSection>
        </div>

        <Card as="section" className="self-start p-4" data-testid="project-timeline">
          <h2 className="mb-3 flex items-baseline gap-2 text-[13px] font-semibold text-fg">
            Timeline
            <span className="tabular text-xs font-normal text-fg-3">{timeline.length}</span>
          </h2>
          {timeline.length === 0 ? (
            <p className="text-[13px] text-fg-3">Nothing dated is linked to this project yet.</p>
          ) : (
            <ol className="relative space-y-4 border-l border-line-strong pl-5">
              {timeline.map((t, i) => {
                const Icon = TIMELINE_ICON[t.kind] ?? FileText
                const url = recordUrl(t.kind, t.id)
                return (
                  <li key={`${t.kind}:${t.id}:${i}`} className="relative">
                    <span className="absolute -left-[31px] top-0 flex h-5 w-5 items-center justify-center rounded-full border border-line-strong bg-raised text-fg-3">
                      <Icon className="h-3 w-3" aria-hidden />
                    </span>
                    <p className="tabular text-xs text-fg-3">{t.date ? formatDate(t.date) : 'Not dated'}</p>
                    {url ? (
                      <Link to={url} className="text-[13.5px] font-medium leading-snug text-fg hover:text-violet hover:underline">
                        {t.title}
                      </Link>
                    ) : (
                      <p className="text-[13.5px] font-medium leading-snug text-fg">{t.title}</p>
                    )}
                    <p className="text-xs text-fg-3">{[humanize(t.kind), t.detail].filter(Boolean).join(' · ')}</p>
                  </li>
                )
              })}
            </ol>
          )}
        </Card>
      </div>
    </Page>
  )
}
