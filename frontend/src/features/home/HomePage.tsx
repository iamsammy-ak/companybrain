import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowRight, BookMarked, Cable, Cpu, FileText, FolderKanban, Gavel, Lightbulb, MessagesSquare, Sparkles, Table2, Users, type LucideIcon } from 'lucide-react'
import { api } from '../../api/client'
import type { ActivityOut, ChangeLine, Home } from '../../api/types'
import { SeverityBadge, SimulatedBadge } from '../../components/badges'
import { Card, SectionTitle, Skeleton, buttonClass } from '../../components/ui/primitives'
import { EmptyState, ErrorState, Page } from '../../components/ui/states'
import { cn, formatDate, formatNumber, relativeTime } from '../../lib/format'
import { useDocumentTitle } from '../../lib/hooks'
import { recordUrl } from '../../lib/records'
import { useSession } from '../../state/session'

interface Counter {
  key: string
  label: string
  to: string
  icon: LucideIcon
  /** Shown only when the API sends no note for this counter. */
  caption: string
}

// The six counters of the brief, in its order. Values and notes come from /api/home.
const COUNTERS: Counter[] = [
  { key: 'connected_data_sources', label: 'Connected data sources', to: '/sources', icon: Cable, caption: 'Sources with a verified connection.' },
  { key: 'indexed_documents', label: 'Indexed documents', to: '/documents', icon: FileText, caption: 'Documents you may open and search.' },
  { key: 'knowledge_records', label: 'Knowledge records', to: '/explorer', icon: BookMarked, caption: 'Structured records visible to you.' },
  { key: 'active_projects', label: 'Active projects', to: '/projects', icon: FolderKanban, caption: 'Projects that are still running.' },
  { key: 'recent_decisions', label: 'Recent decisions', to: '/decisions?tab=decisions', icon: Gavel, caption: 'Recently dated decisions.' },
  { key: 'recent_knowledge_updates', label: 'Recent knowledge updates', to: '/explorer?sort=date', icon: Activity, caption: 'Recently added or changed knowledge.' },
]

function activityIcon(kind: string): LucideIcon {
  if (kind.startsWith('meeting')) return Users
  if (kind.startsWith('decision')) return Gavel
  if (kind.startsWith('memory')) return BookMarked
  if (kind.startsWith('insight')) return Lightbulb
  if (kind.startsWith('source') || kind.startsWith('sync')) return Cable
  if (kind.startsWith('import')) return Table2
  if (kind.startsWith('project')) return FolderKanban
  return FileText
}

function CounterStrip({ home }: { home: Home }) {
  const simulated = home.counters.simulated_data_sources ?? 0
  return (
    <Card className="grid grid-cols-2 overflow-hidden md:grid-cols-3 xl:grid-cols-6">
      {COUNTERS.map((c) => {
        const value = home.counters[c.key]
        const note = home.counter_notes[c.key]
        return (
          <Link
            key={c.key}
            to={c.to}
            data-testid={`counter-${c.key}`}
            title={note}
            className="group relative -mb-px -mr-px border-b border-r border-line p-4 transition-colors hover:bg-raised/50"
          >
            <span className="flex items-center gap-2 text-xs text-fg-3">
              <c.icon className="h-3.5 w-3.5 text-violet" aria-hidden />
              {c.label}
            </span>
            <span className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="tabular text-[28px] font-semibold leading-none tracking-[-0.02em] text-fg">{formatNumber(value)}</span>
              {c.key === 'connected_data_sources' && (
                <span className={cn('rounded-md border border-dashed px-1.5 py-0.5 text-2xs font-medium', simulated > 0 ? 'border-warn/60 text-warn' : 'border-line-strong text-fg-3')} data-testid="simulated-count">
                  {formatNumber(simulated)} simulated, not counted here
                </span>
              )}
            </span>
            <span className="mt-2 block text-[11.5px] leading-snug text-fg-3">{note ?? c.caption}</span>
          </Link>
        )
      })}
    </Card>
  )
}

function ChangeRow({ line }: { line: ChangeLine }) {
  return (
    <li className="py-3 first:pt-0 last:pb-0" data-testid="change-line">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm leading-relaxed text-fg">{line.text}</p>
        {line.link && (
          <Link to={line.link} className="mt-0.5 shrink-0 text-xs text-blue hover:underline">
            View
          </Link>
        )}
      </div>
      {line.items.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {line.items.map((item) => {
            const url = recordUrl(item.type, item.id)
            const cls = 'inline-flex max-w-full items-center rounded-md border border-line-strong bg-raised/60 px-2 py-1 text-xs text-fg-2'
            return url ? (
              <Link key={`${item.type}:${item.id}`} to={url} className={cn(cls, 'transition-colors hover:border-violet/50 hover:text-fg')}>
                <span className="truncate">{item.title}</span>
              </Link>
            ) : (
              <span key={`${item.type}:${item.id}`} className={cls}>
                <span className="truncate">{item.title}</span>
              </span>
            )
          })}
        </div>
      )}
    </li>
  )
}

function WhatChanged({ home }: { home: Home }) {
  const [window, setWindow] = useState<'week' | 'month'>('week')
  const data = home.what_changed[window]
  return (
    <Card as="section" className="relative overflow-hidden">
      <div className="hairline-gradient absolute inset-x-0 top-0 h-px" aria-hidden />
      <div className="flex flex-wrap items-start justify-between gap-3 p-5 pb-0">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-fg">
            <Sparkles className="h-4 w-4 text-violet" aria-hidden />
            What changed in your company?
          </h2>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-fg-3" data-testid="what-changed-engine">
            <Cpu className="h-3 w-3" aria-hidden />
            {home.what_changed.engine_label}
          </p>
        </div>
        <div className="flex rounded-lg border border-line-strong bg-sunken p-0.5" role="group" aria-label="Period">
          {(['week', 'month'] as const).map((w) => (
            <button
              key={w}
              type="button"
              aria-pressed={window === w}
              onClick={() => setWindow(w)}
              className={cn('h-7 rounded-md px-2.5 text-xs font-medium transition-colors', window === w ? 'bg-raised text-fg' : 'text-fg-3 hover:text-fg')}
            >
              Last {home.what_changed[w].days} days
            </button>
          ))}
        </div>
      </div>
      <div className="p-5">
        {data.lines.length === 0 ? (
          <p className="text-sm text-fg-3">Nothing you can see changed since {formatDate(data.since)}.</p>
        ) : (
          <ul className="divide-y divide-line">
            {data.lines.map((line) => (
              <ChangeRow key={line.kind} line={line} />
            ))}
          </ul>
        )}
        <p className="mt-4 text-xs text-fg-3">Since {formatDate(data.since)}. Every line is counted from records you may view.</p>
      </div>
    </Card>
  )
}

function ActivityRow({ item }: { item: ActivityOut }) {
  const Icon = activityIcon(item.kind)
  const body = (
    <>
      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-line bg-raised text-fg-3">
        <Icon className="h-3.5 w-3.5" aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[13.5px] font-medium leading-snug text-fg">{item.title}</span>
          {item.simulated && <SimulatedBadge />}
        </span>
        {item.summary && <span className="mt-0.5 line-clamp-2 block text-[13px] leading-relaxed text-fg-3">{item.summary}</span>}
        <span className="mt-1 block text-xs text-fg-3">
          {[item.actor?.name, item.department, relativeTime(item.created_at)].filter(Boolean).join(' · ')}
        </span>
      </span>
    </>
  )
  return (
    <li data-testid="activity-item">
      {item.link ? (
        <Link to={item.link} className="-mx-2 flex gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-raised/50">
          {body}
        </Link>
      ) : (
        <div className="-mx-2 flex gap-3 px-2 py-2.5">{body}</div>
      )}
    </li>
  )
}

function ActivityFeed({ items }: { items: ActivityOut[] }) {
  const [all, setAll] = useState(false)
  const shown = all ? items : items.slice(0, 8)
  return (
    <>
      <ul className="mt-2 divide-y divide-line/70">
        {shown.map((item) => (
          <ActivityRow key={item.id} item={item} />
        ))}
      </ul>
      {items.length > 8 && (
        <button type="button" onClick={() => setAll((v) => !v)} aria-expanded={all} className="mt-2 text-[13px] text-blue hover:underline">
          {all ? 'Show fewer' : `Show all ${items.length}`}
        </button>
      )}
    </>
  )
}

function HomeSkeleton() {
  return (
    <div role="status" aria-label="Loading Intelligence Home" className="space-y-5">
      <Skeleton className="h-[124px] rounded-xl" />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Skeleton className="h-[360px] rounded-xl" />
        <Skeleton className="h-[360px] rounded-xl" />
      </div>
    </div>
  )
}

export function HomePage() {
  useDocumentTitle('Intelligence Home')
  const { me } = useSession()
  const home = useQuery({ queryKey: ['home'], queryFn: () => api.get<Home>('/api/home') })

  return (
    <Page>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <p className="text-[13px] text-fg-3">{home.data ? formatDate(home.data.today) : 'Intelligence Home'}</p>
          <h1 className="mt-1 text-[26px] font-semibold leading-tight tracking-[-0.02em] text-fg">{me.company.name}</h1>
          <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-fg-3">
            What {me.user.name.split(' ')[0]} can see as {me.user.role_label}
            {me.user.department ? `, ${me.user.department}` : ''}. Counts, activity and insights cover only records your role may open.
          </p>
        </div>
        <Link to="/ask" className={buttonClass('primary', 'md')}>
          <MessagesSquare className="h-4 w-4" aria-hidden />
          Ask CompanyBrain
        </Link>
      </header>

      {home.isPending && <HomeSkeleton />}
      {home.isError && <ErrorState error={home.error} onRetry={() => void home.refetch()} />}
      {home.data && (
        <div className="space-y-5">
          <CounterStrip home={home.data} />

          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-5">
              <WhatChanged home={home.data} />

              <Card as="section" className="p-5">
                <SectionTitle
                  count={home.data.activity.length}
                  action={
                    <Link to="/explorer?sort=date" className="text-xs text-blue hover:underline">
                      Browse all knowledge
                    </Link>
                  }
                >
                  Intelligence activity
                </SectionTitle>
                {home.data.activity.length === 0 ? (
                  <EmptyState className="mt-3" icon={<Activity className="h-5 w-5" />} title="No activity yet" body="Uploads, processed meetings and new decisions appear here as they happen." />
                ) : (
                  <ActivityFeed items={home.data.activity} />
                )}
              </Card>
            </div>

            <div className="min-w-0 space-y-5">
              <Card as="section" className="p-5">
                <SectionTitle
                  count={home.data.counters.open_insights}
                  action={
                    <Link to="/insights" className="inline-flex items-center gap-1 text-xs text-blue hover:underline">
                      All insights <ArrowRight className="h-3 w-3" aria-hidden />
                    </Link>
                  }
                >
                  Open insights
                </SectionTitle>
                {home.data.insights.length === 0 ? (
                  <p className="mt-3 text-[13px] text-fg-3">No open insights in the records you can see.</p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {home.data.insights.map((insight) => (
                      <li key={insight.id}>
                        <Link to={`/insights/${insight.id}`} className="block rounded-lg border border-line bg-raised/30 p-3 transition-colors hover:border-line-strong hover:bg-raised/60">
                          <span className="flex flex-wrap items-center gap-1.5">
                            <SeverityBadge severity={insight.severity} />
                            <span className="text-xs text-fg-3">{insight.type_label}</span>
                          </span>
                          <span className="mt-1.5 block text-[13.5px] font-medium leading-snug text-fg">{insight.title}</span>
                          <span className="mt-1 line-clamp-2 block text-[13px] leading-relaxed text-fg-3">{insight.explanation}</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card as="section" className="p-5">
                <SectionTitle
                  count={home.data.recent_decisions.length}
                  action={
                    <Link to="/decisions?tab=decisions" className="inline-flex items-center gap-1 text-xs text-blue hover:underline">
                      Decision timeline <ArrowRight className="h-3 w-3" aria-hidden />
                    </Link>
                  }
                >
                  Recent decisions
                </SectionTitle>
                {home.data.recent_decisions.length === 0 ? (
                  <p className="mt-3 text-[13px] text-fg-3">No decisions dated in the last 30 days.</p>
                ) : (
                  <ul className="mt-2 divide-y divide-line/70">
                    {home.data.recent_decisions.map((d) => (
                      <li key={d.id}>
                        <Link to={`/decisions/${d.id}`} className="-mx-2 block rounded-lg px-2 py-2.5 transition-colors hover:bg-raised/50">
                          <span className="block text-[13.5px] font-medium leading-snug text-fg">{d.title}</span>
                          <span className="mt-0.5 block text-xs text-fg-3">
                            {[d.date ? formatDate(d.date) : null, d.department, d.owner ? `Owner: ${d.owner.name}` : 'No owner assigned'].filter(Boolean).join(' · ')}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <p className="px-1 text-xs leading-relaxed text-fg-3">
                {home.data.company.is_demo ? `${me.company.name} is a fictional demo company. ` : ''}
                Knowledge graph: {formatNumber(home.data.counters.graph_nodes)} records visible to you.{' '}
                <Link to="/graph" className="text-blue hover:underline">
                  Open the graph
                </Link>
              </p>
            </div>
          </div>
        </div>
      )}
    </Page>
  )
}
