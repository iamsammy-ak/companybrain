import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ArrowLeft, ArrowUpRight, FileText, FolderKanban, Gavel, ListChecks, MessageSquareText, Pencil, ShieldAlert, UserRoundX, Users } from 'lucide-react'
import { api } from '../../api/client'
import type { ActionItemOut, DecisionOut, MeetingReport } from '../../api/types'
import { StatusBadge } from '../../components/badges'
import { EvidenceQuote } from '../../components/Evidence'
import { Avatar, Badge, Button, Card, EntityChip, PersonLink, Skeleton, buttonClass } from '../../components/ui/primitives'
import { ErrorState, Page } from '../../components/ui/states'
import { cn, formatDate, humanize } from '../../lib/format'
import { useDocumentTitle } from '../../lib/hooks'
import { ActionEditDialog, DecisionEditDialog, MeetingEditDialog } from './corrections'
import { sameText } from './sameText'

function Section({ title, icon, count, children, method, testId }: { title: string; icon: React.ReactNode; count: number; children: React.ReactNode; method?: string; testId: string }) {
  return (
    <Card as="section" className="p-4 sm:p-5">
      <div data-testid={testId}>
        <h2 className="flex items-center gap-2 text-sm font-semibold text-fg">
          {icon}
          {title}
          <span className="tabular text-xs font-normal text-fg-3">{count}</span>
        </h2>
        <div className="mt-3">{children}</div>
        {method && <p className="mt-3 border-t border-line pt-2.5 text-xs text-fg-3">Extracted by {method}</p>}
      </div>
    </Card>
  )
}

export function MeetingPage() {
  const { meetingId = '' } = useParams()
  const [editing, setEditing] = useState<{ kind: 'meeting' } | { kind: 'decision'; item: DecisionOut } | { kind: 'action'; item: ActionItemOut } | null>(null)
  const meeting = useQuery({ queryKey: ['meeting', meetingId], queryFn: () => api.get<MeetingReport>(`/api/meetings/${meetingId}`) })
  useDocumentTitle(meeting.data?.title ?? 'Meeting')

  if (meeting.isPending) {
    return (
      <Page>
        <div className="space-y-4" role="status" aria-label="Loading meeting report">
          <Skeleton className="h-36 rounded-xl" />
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-56 rounded-xl" />
            <Skeleton className="h-56 rounded-xl" />
          </div>
        </div>
      </Page>
    )
  }
  if (meeting.isError) {
    return (
      <Page>
        <ErrorState error={meeting.error} what="This meeting" backTo="/decisions?tab=meetings" backLabel="Back to meetings" onRetry={() => void meeting.refetch()} />
      </Page>
    )
  }

  const m = meeting.data
  const transcript = m.transcript as { id?: string; title?: string; filename?: string } | null | undefined
  const c = m.counts

  return (
    <Page>
      <Link to="/decisions?tab=meetings" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-fg-3 hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
        Meetings
      </Link>

      <Card className="relative mb-4 overflow-hidden p-5">
        <div className="hairline-gradient absolute inset-x-0 top-0 h-px" aria-hidden />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 max-w-3xl">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="violet">{m.meeting_type_label}</Badge>
              {m.department && <Badge>{m.department}</Badge>}
              <span className="tabular text-xs text-fg-3">{m.date ? formatDate(m.date) : 'Not dated'}</span>
            </div>
            <h1 className="mt-2.5 text-[24px] font-semibold leading-tight tracking-[-0.02em] text-fg">{m.title}</h1>
            <p className="mt-1.5 text-[13px] text-fg-3">
              Structured meeting report{m.chair ? (
                <>
                  {' '}
                  · chaired by <PersonLink person={m.chair} className="text-fg-2" />
                </>
              ) : null}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {transcript?.id && (
              <Link to={`/documents/${transcript.id}`} className={buttonClass('secondary', 'md')}>
                <FileText className="h-4 w-4" aria-hidden />
                Open transcript
              </Link>
            )}
            <Button icon={<Pencil className="h-4 w-4" />} onClick={() => setEditing({ kind: 'meeting' })}>
              Correct
            </Button>
          </div>
        </div>

        <div className="mt-4 rounded-lg border border-line bg-sunken/50 p-3.5">
          <p className="text-[14px] leading-relaxed text-fg-2" data-testid="meeting-summary">
            {m.summary || 'No summary could be extracted.'}
          </p>
          <p className="mt-2 text-xs text-fg-3">Summary method: {m.summary_engine === 'extractive' ? 'extractive (sentences taken from the transcript, no language model)' : humanize(m.summary_engine)}</p>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-5">
          {[
            ['Participants', c.participants],
            ['Topics', c.topics],
            ['Decisions', c.decisions],
            ['Action items', c.action_items],
            ['Risks', c.risks],
          ].map(([label, value]) => (
            <div key={label} className="bg-panel px-3 py-2.5">
              <dt className="text-xs text-fg-3">{label}</dt>
              <dd className="tabular mt-0.5 text-lg font-semibold text-fg">{value ?? 0}</dd>
            </div>
          ))}
        </dl>
        {m.projects.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-1.5">
            {m.projects.map((p) => (
              <EntityChip key={p.id} to={`/projects/${p.id}`} icon={<FolderKanban className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
                {p.name}
              </EntityChip>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <Section title="Decisions" icon={<Gavel className="h-4 w-4 text-violet" aria-hidden />} count={m.decisions.length} method={m.methods.decisions} testId="meeting-decisions">
            {m.decisions.length === 0 ? (
              <p className="text-[13px] text-fg-3">No decision wording was found in this transcript.</p>
            ) : (
              <ul className="space-y-3">
                {m.decisions.map((d) => (
                  <li key={d.id} className="rounded-lg border border-line bg-raised/30 p-3.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <Link to={`/decisions/${d.id}`} className="min-w-0 text-[14px] font-semibold leading-snug text-fg hover:text-violet hover:underline">
                        {d.title}
                      </Link>
                      <Button size="sm" variant="ghost" aria-label={`Correct decision: ${d.title}`} onClick={() => setEditing({ kind: 'decision', item: d })}>
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                    {!sameText(d.description, d.source?.excerpt) && <p className="mt-1 text-[13px] leading-relaxed text-fg-2">{d.description}</p>}
                    <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-fg-3">
                      <StatusBadge status={d.status} />
                      {d.owner ? (
                        <span>
                          Owner: <PersonLink person={d.owner} className="text-fg-2" />
                        </span>
                      ) : (
                        <Badge tone="warn" icon={<UserRoundX className="h-3 w-3" aria-hidden />}>
                          No owner assigned
                        </Badge>
                      )}
                      {d.origin === 'user' && <Badge tone="blue">Corrected by a person</Badge>}
                    </div>
                    {d.source && <EvidenceQuote className="mt-2.5" text={d.source.excerpt} documentTitle="Open in the transcript" url={d.source.url} clamp />}
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Action items" icon={<ListChecks className="h-4 w-4 text-violet" aria-hidden />} count={m.action_items.length} method={m.methods.action_items} testId="meeting-actions">
            {m.action_items.length === 0 ? (
              <p className="text-[13px] text-fg-3">No action items were found in this transcript.</p>
            ) : (
              <ul className="divide-y divide-line/70">
                {m.action_items.map((a) => (
                  <li key={a.id} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-[13.5px] leading-snug text-fg">{a.text}</p>
                      <Button size="sm" variant="ghost" aria-label={`Correct action: ${a.text}`} onClick={() => setEditing({ kind: 'action', item: a })}>
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-fg-3">
                      {a.overdue ? <Badge tone="danger" icon={<AlertTriangle className="h-3 w-3" aria-hidden />}>Overdue</Badge> : <StatusBadge status={a.status} />}
                      <span>Owner: {a.owner ? <PersonLink person={a.owner} className="text-fg-2" /> : a.owner_name ? a.owner_name : <span className="text-warn">none</span>}</span>
                      <span className={cn('tabular', a.overdue && 'text-danger')}>{a.deadline ? `Due ${formatDate(a.deadline)}` : 'No deadline'}</span>
                      {a.source && (
                        <Link to={a.source.url} className="inline-flex items-center gap-1 text-blue hover:underline">
                          Source sentence
                          <ArrowUpRight className="h-3 w-3" aria-hidden />
                        </Link>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Risks" icon={<ShieldAlert className="h-4 w-4 text-warn" aria-hidden />} count={m.risks.length} method={m.methods.risks} testId="meeting-risks">
            {m.risks.length === 0 ? (
              <p className="text-[13px] text-fg-3">No risks were stated in this transcript.</p>
            ) : (
              <ul className="space-y-2">
                {m.risks.map((r, i) => (
                  <li key={i}>
                    <EvidenceQuote text={r.text} documentTitle="Open in the transcript" url={r.url} />
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Follow-up" icon={<MessageSquareText className="h-4 w-4 text-fg-3" aria-hidden />} count={m.follow_ups.length} method={m.methods.follow_ups} testId="meeting-followups">
            {m.follow_ups.length === 0 ? (
              <p className="text-[13px] text-fg-3">No follow-up was stated in this transcript.</p>
            ) : (
              <ul className="space-y-2">
                {m.follow_ups.map((r, i) => (
                  <li key={i}>
                    <EvidenceQuote text={r.text} documentTitle="Open in the transcript" url={r.url} />
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>

        <div className="min-w-0 space-y-4">
          <Section title="Participants" icon={<Users className="h-4 w-4 text-violet" aria-hidden />} count={m.participants.length} method={m.methods.participants} testId="meeting-participants">
            {m.participants.length === 0 ? (
              <p className="text-[13px] text-fg-3">No participants were recognised.</p>
            ) : (
              <ul className="space-y-2.5">
                {m.participants.map((p, i) => (
                  <li key={p.employee_id ?? `${p.name}-${i}`} className="flex items-center gap-3">
                    <Avatar name={p.name} size={30} />
                    <div className="min-w-0 flex-1">
                      {p.employee_id ? (
                        <Link to={`/people/${p.employee_id}`} className="block truncate text-[13.5px] font-medium text-fg hover:text-violet hover:underline">
                          {p.name}
                        </Link>
                      ) : (
                        <span className="block truncate text-[13.5px] font-medium text-fg">{p.name}</span>
                      )}
                      <span className="block truncate text-xs text-fg-3">{[p.title, p.note].filter(Boolean).join(' · ') || p.department}</span>
                    </div>
                    {!p.matched && <Badge tone="warn">Not in the directory</Badge>}
                  </li>
                ))}
              </ul>
            )}
          </Section>

          <Section title="Topics discussed" icon={<MessageSquareText className="h-4 w-4 text-violet" aria-hidden />} count={m.topics.length} method={m.methods.topics} testId="meeting-topics">
            {m.topics.length === 0 ? (
              <p className="text-[13px] text-fg-3">No topics were identified.</p>
            ) : (
              <ol className="space-y-1">
                {m.topics.map((t, i) => (
                  <li key={i}>
                    {t.url ? (
                      <Link to={t.url} className="flex items-start gap-2.5 rounded-lg px-2 py-1.5 text-[13.5px] text-fg-2 hover:bg-raised/60 hover:text-fg">
                        <span className="tabular mt-px text-xs text-fg-3">{i + 1}</span>
                        <span className="min-w-0 flex-1">{t.title}</span>
                        <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-fg-3" aria-hidden />
                      </Link>
                    ) : (
                      <span className="flex items-start gap-2.5 px-2 py-1.5 text-[13.5px] text-fg-2">
                        <span className="tabular mt-px text-xs text-fg-3">{i + 1}</span>
                        {t.title}
                      </span>
                    )}
                  </li>
                ))}
              </ol>
            )}
          </Section>
        </div>
      </div>

      {editing?.kind === 'meeting' && <MeetingEditDialog meeting={m} onClose={() => setEditing(null)} />}
      {editing?.kind === 'decision' && <DecisionEditDialog decision={editing.item} onClose={() => setEditing(null)} />}
      {editing?.kind === 'action' && <ActionEditDialog action={editing.item} onClose={() => setEditing(null)} />}
    </Page>
  )
}
