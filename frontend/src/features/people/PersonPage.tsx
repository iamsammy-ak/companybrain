import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Mail, MapPin, Waypoints } from 'lucide-react'
import { api } from '../../api/client'
import type { PersonProfile } from '../../api/types'
import { HealthBadge, StatusBadge } from '../../components/badges'
import { RecordRow, RecordSection } from '../../components/RecordList'
import { Avatar, Badge, Card, Skeleton, buttonClass } from '../../components/ui/primitives'
import { ErrorState, Page } from '../../components/ui/states'
import { formatDate, formatNumber, humanize } from '../../lib/format'
import { useDocumentTitle } from '../../lib/hooks'
import { graphUrl } from '../../lib/records'

interface DocRow {
  id: string
  title: string
  doc_type?: string
  date?: string | null
  department?: string
}
interface MeetingRow {
  id: string
  title: string
  date?: string | null
  department?: string
  chaired?: boolean
}
interface DecisionRow {
  id: string
  title: string
  date?: string | null
  status?: string
  role?: string
}
interface ActionRow {
  id: string
  text: string
  deadline?: string | null
  status?: string
  meeting_id?: string | null
  overdue?: boolean
}
interface ContributionRow {
  id: string
  title: string
  category?: string
  date?: string | null
  role?: string
}
interface MiniPerson {
  id: string
  name: string
  title?: string
}

export function PersonPage() {
  const { personId = '' } = useParams()
  const profile = useQuery({ queryKey: ['person', personId], queryFn: () => api.get<PersonProfile>(`/api/people/${personId}`) })
  useDocumentTitle(profile.data?.name ?? 'Person')

  if (profile.isPending) {
    return (
      <Page>
        <div className="space-y-4" role="status" aria-label="Loading profile">
          <Skeleton className="h-28 rounded-xl" />
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-48 rounded-xl" />
            <Skeleton className="h-48 rounded-xl" />
          </div>
        </div>
      </Page>
    )
  }
  if (profile.isError) {
    return (
      <Page>
        <ErrorState error={profile.error} what="This person" backTo="/people" backLabel="Back to People & Teams" onRetry={() => void profile.refetch()} />
      </Page>
    )
  }

  const p = profile.data
  const manager = p.manager as MiniPerson | null | undefined
  const reports = p.reports as unknown as MiniPerson[]
  const documents = p.documents as unknown as DocRow[]
  const meetings = p.meetings as unknown as MeetingRow[]
  const decisions = p.decisions as unknown as DecisionRow[]
  const actions = p.action_items as unknown as ActionRow[]
  const contributions = p.knowledge_contributions as unknown as ContributionRow[]
  const projects = p.projects ?? []

  return (
    <Page>
      <Link to="/people" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-fg-3 hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
        People & Teams
      </Link>

      <Card className="mb-4 p-5">
        <div className="flex flex-wrap items-start gap-4">
          <Avatar name={p.name} size={64} />
          <div className="min-w-0 flex-1">
            <h1 className="text-[22px] font-semibold leading-tight text-fg">{p.name}</h1>
            <p className="mt-1 text-sm text-fg-2">{p.title}</p>
            <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
              <Link to={`/people?department=${encodeURIComponent(p.department)}`}>
                <Badge>{p.department}</Badge>
              </Link>
              <Badge tone={p.role === 'administrator' ? 'violet' : p.role === 'employee' ? 'neutral' : 'blue'}>{p.role_label}</Badge>
              {p.is_executive && <Badge tone="blue">Executive</Badge>}
              {!p.active && <Badge tone="warn">Inactive</Badge>}
            </div>
            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-fg-3">
              <a href={`mailto:${p.email}`} className="inline-flex items-center gap-1.5 hover:text-fg">
                <Mail className="h-3.5 w-3.5" aria-hidden />
                {p.email}
              </a>
              {p.location && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5" aria-hidden />
                  {p.location}
                </span>
              )}
              {manager && (
                <span>
                  Reports to{' '}
                  <Link to={`/people/${manager.id}`} className="text-fg-2 hover:text-violet hover:underline">
                    {manager.name}
                  </Link>
                </span>
              )}
            </div>
          </div>
          <Link to={graphUrl('employee', p.id)} className={buttonClass('secondary', 'md')}>
            <Waypoints className="h-4 w-4" aria-hidden />
            Show in graph
          </Link>
        </div>

        <div className="mt-5 grid gap-5 border-t border-line pt-5 md:grid-cols-2">
          <div>
            <h2 className="text-xs font-medium text-fg-3">Areas of responsibility</h2>
            <p className="mt-1.5 text-[13.5px] leading-relaxed text-fg-2">{p.responsibilities || 'None recorded.'}</p>
          </div>
          <div>
            <h2 className="text-xs font-medium text-fg-3">Documented expertise</h2>
            {p.expertise.length === 0 ? (
              <p className="mt-1.5 text-[13.5px] text-fg-3">None recorded.</p>
            ) : (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {p.expertise.map((e) => (
                  <Link key={e} to={`/people?expertise=${encodeURIComponent(e)}`} className="rounded-md border border-line-strong bg-raised/60 px-2 py-1 text-xs text-fg-2 hover:border-violet/50 hover:text-fg">
                    {e}
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        <dl className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-5">
          {[
            ['Projects', p.counts.projects ?? projects.length],
            ['Documents', p.counts.documents ?? documents.length],
            ['Meetings', p.counts.meetings ?? meetings.length],
            ['Decisions', p.counts.decisions ?? decisions.length],
            ['Knowledge contributions', p.counts.knowledge_contributions ?? contributions.length],
          ].map(([label, value]) => (
            <div key={label} className="bg-panel px-3 py-2.5">
              <dt className="text-xs text-fg-3">{label}</dt>
              <dd className="tabular mt-0.5 text-lg font-semibold text-fg">{formatNumber(value as number)}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <RecordSection title="Projects" count={projects.length} empty="No project role is recorded for this person.">
          {projects.map((x) => (
            <RecordRow key={`${x.id}:${x.role}`} to={`/projects/${x.id}`} title={x.name} meta={humanize(x.role)} trailing={x.health ? <HealthBadge health={x.health} /> : x.status ? <StatusBadge status={x.status} /> : undefined} />
          ))}
        </RecordSection>

        <RecordSection title="Relevant documents" count={documents.length} empty="No document you can see was authored by or mentions this person.">
          {documents.map((d) => (
            <RecordRow key={d.id} to={`/documents/${d.id}`} title={d.title} meta={[d.doc_type ? humanize(d.doc_type) : null, d.department, d.date ? formatDate(d.date) : null].filter(Boolean).join(' · ')} />
          ))}
        </RecordSection>

        <RecordSection title="Meetings attended" count={meetings.length} empty="No meeting you can see lists this person.">
          {meetings.map((m) => (
            <RecordRow key={m.id} to={`/meetings/${m.id}`} title={m.title} meta={[m.date ? formatDate(m.date) : null, m.department].filter(Boolean).join(' · ')} trailing={m.chaired ? <Badge tone="violet">Chair</Badge> : undefined} />
          ))}
        </RecordSection>

        <RecordSection title="Decisions" count={decisions.length} empty="No decision you can see is owned or made by this person.">
          {decisions.map((d) => (
            <RecordRow key={d.id} to={`/decisions/${d.id}`} title={d.title} meta={[d.date ? formatDate(d.date) : null, d.role ? humanize(d.role) : null].filter(Boolean).join(' · ')} trailing={d.status ? <StatusBadge status={d.status} /> : undefined} />
          ))}
        </RecordSection>

        <RecordSection title="Knowledge contributions" count={contributions.length} empty="No memory record you can see was written by or names this person.">
          {contributions.map((c) => (
            <RecordRow key={c.id} to={`/memory/${c.id}`} title={c.title} meta={[c.category ? humanize(c.category) : null, c.date ? formatDate(c.date) : null, c.role ? humanize(c.role) : null].filter(Boolean).join(' · ')} />
          ))}
        </RecordSection>

        <RecordSection title="Action items" count={actions.length} empty="No action item you can see is assigned to this person.">
          {actions.map((a) => (
            <RecordRow
              key={a.id}
              to={a.meeting_id ? `/meetings/${a.meeting_id}` : '/decisions?tab=actions'}
              title={a.text}
              meta={a.deadline ? `Due ${formatDate(a.deadline)}` : 'No deadline'}
              trailing={a.overdue ? <Badge tone="danger">Overdue</Badge> : a.status ? <StatusBadge status={a.status} /> : undefined}
            />
          ))}
        </RecordSection>

        {reports.length > 0 && (
          <RecordSection title="Direct reports" count={reports.length} empty="">
            {reports.map((r) => (
              <RecordRow key={r.id} to={`/people/${r.id}`} title={r.name} meta={r.title} />
            ))}
          </RecordSection>
        )}
      </div>
    </Page>
  )
}
