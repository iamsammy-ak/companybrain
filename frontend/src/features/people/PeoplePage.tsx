import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Award, Search, Users, X } from 'lucide-react'
import { api } from '../../api/client'
import type { ExpertiseResults, PeopleList, PersonOut } from '../../api/types'
import { EvidenceQuote } from '../../components/Evidence'
import { Avatar, Badge, Button, Card, FilterChip, Input, Spinner } from '../../components/ui/primitives'
import { EmptyState, ErrorState, LoadingRows, Page, PageHeader } from '../../components/ui/states'
import { DataTable, type Column } from '../../components/ui/table'
import { cn, formatDate, formatNumber, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'
import { recordUrl } from '../../lib/records'

const COLUMNS: Column<PersonOut>[] = [
  {
    key: 'name',
    header: 'Name',
    sort: (p) => p.name,
    csv: (p) => p.name,
    cell: (p) => (
      <div className="flex min-w-[190px] items-center gap-3">
        <Avatar name={p.name} size={32} />
        <div className="min-w-0">
          <Link to={`/people/${p.id}`} className="block truncate text-[13.5px] font-medium text-fg hover:text-violet hover:underline">
            {p.name}
          </Link>
          <p className="truncate text-xs text-fg-3">{p.title}</p>
        </div>
      </div>
    ),
  },
  { key: 'department', header: 'Department', sort: (p) => p.department, csv: (p) => p.department, hideOnMobile: true, cell: (p) => p.department },
  { key: 'role', header: 'Access role', sort: (p) => p.role_label, csv: (p) => p.role_label, hideOnMobile: true, cell: (p) => <Badge tone={p.role === 'administrator' ? 'violet' : p.role === 'employee' ? 'neutral' : 'blue'}>{p.role_label}</Badge> },
  {
    key: 'projects',
    header: 'Projects',
    csv: (p) => (p.projects ?? []).map((x) => `${x.name} (${x.role})`).join('; '),
    hideOnMobile: true,
    cell: (p) =>
      (p.projects ?? []).length === 0 ? (
        <span className="text-fg-3">None recorded</span>
      ) : (
        <span className="flex max-w-[280px] flex-wrap gap-1">
          {(p.projects ?? []).map((x) => (
            <Link key={`${x.id}:${x.role}`} to={`/projects/${x.id}`} className="rounded-md border border-line-strong bg-raised/60 px-1.5 py-0.5 text-xs text-fg-2 hover:border-violet/50 hover:text-fg" title={humanize(x.role)}>
              {x.name}
            </Link>
          ))}
        </span>
      ),
  },
  {
    key: 'expertise',
    header: 'Documented expertise',
    csv: (p) => p.expertise.join('; '),
    hideOnMobile: true,
    cell: (p) => <span className="line-clamp-2 max-w-[260px] text-fg-3">{p.expertise.join(', ') || 'None recorded'}</span>,
  },
  { key: 'documents', header: 'Documents', align: 'right', sort: (p) => p.documents_authored ?? 0, csv: (p) => p.documents_authored ?? 0, cell: (p) => formatNumber(p.documents_authored ?? 0) },
  { key: 'email', header: 'Email', csv: (p) => p.email, exportOnly: true, cell: () => null },
]

function ExpertiseSearch() {
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('expertise') ?? '')
  const query = params.get('expertise') ?? ''
  const results = useQuery({
    queryKey: ['expertise', query],
    queryFn: () => api.get<ExpertiseResults>('/api/people/expertise', { q: query, limit: 8 }),
    enabled: query.length >= 2,
  })
  const [open, setOpen] = useState<string | null>(null)
  useEffect(() => setOpen(results.data?.results[0]?.person.id ?? null), [results.data])

  return (
    <Card as="section" className="relative mb-6 overflow-hidden p-5">
      <div className="hairline-gradient absolute inset-x-0 top-0 h-px" aria-hidden />
      <h2 className="flex items-center gap-2 text-base font-semibold text-fg">
        <Award className="h-4 w-4 text-violet" aria-hidden />
        Find expertise
      </h2>
      <p className="mt-1 max-w-2xl text-[13px] leading-relaxed text-fg-3">
        Ranks people by documented evidence only: project roles, authored documents, meetings and memory records you may view. Nothing personal is inferred.
      </p>
      <form
        className="mt-3 flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          setUrl({ expertise: text.trim() || null }, { replace: false })
        }}
      >
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Describe the experience you are looking for" placeholder="For example: SAP procurement implementation" className="h-10 pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Button type="submit" variant="primary" className="h-10" disabled={text.trim().length < 2}>
          Find people
        </Button>
        {query && (
          <Button
            className="h-10"
            variant="ghost"
            icon={<X className="h-4 w-4" />}
            onClick={() => {
              setText('')
              setUrl({ expertise: null })
            }}
          >
            Clear
          </Button>
        )}
      </form>

      {query.length >= 2 && (
        <div className="mt-4" data-testid="expertise-results">
          {results.isPending && (
            <p className="flex items-center gap-2 text-[13px] text-fg-3" role="status">
              <Spinner /> Looking through project roles, documents, meetings and memories
            </p>
          )}
          {results.isError && <ErrorState error={results.error} compact onRetry={() => void results.refetch()} />}
          {results.data && results.data.results.length === 0 && (
            <p className="rounded-lg border border-line bg-sunken/50 px-3 py-3 text-[13px] text-fg-3">No documented experience with "{results.data.query}" was found in the records you can see.</p>
          )}
          {results.data && results.data.results.length > 0 && (
            <>
              <ol className="space-y-2">
                {results.data.results.map((r, index) => {
                  const expanded = open === r.person.id
                  return (
                    <li key={r.person.id} className={cn('rounded-xl border bg-raised/30', expanded ? 'border-violet/40' : 'border-line')} data-testid="expertise-person">
                      <button type="button" aria-expanded={expanded} onClick={() => setOpen(expanded ? null : r.person.id)} className="flex w-full items-center gap-3 p-3 text-left">
                        <span className="tabular w-5 shrink-0 text-center text-xs text-fg-3">{index + 1}</span>
                        <Avatar name={r.person.name} size={34} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-fg">{r.person.name}</span>
                          <span className="block truncate text-xs text-fg-3">
                            {r.person.title}, {r.person.department}
                          </span>
                        </span>
                        <span className="shrink-0 text-right">
                          <span className="tabular block text-[13px] font-medium text-fg">
                            {r.evidence_count} {r.evidence_count === 1 ? 'piece' : 'pieces'} of evidence
                          </span>
                          <span className="tabular block text-xs text-fg-3">score {r.score.toFixed(1)}</span>
                        </span>
                      </button>
                      {expanded && (
                        <div className="space-y-2.5 border-t border-line p-3">
                          {r.evidence.map((ev, i) => {
                            const url = recordUrl(ev.record.type, ev.record.id)
                            return (
                              <div key={i} data-testid="expertise-evidence">
                                <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-fg-2">
                                  <Badge tone="violet">{ev.label}</Badge>
                                  {url ? (
                                    <Link to={url} className="text-fg hover:text-violet hover:underline">
                                      {ev.record.title}
                                    </Link>
                                  ) : (
                                    <span className="text-fg">{ev.record.title}</span>
                                  )}
                                  {ev.date && <span className="tabular text-xs text-fg-3">{formatDate(ev.date)}</span>}
                                </p>
                                <p className="mt-1 text-[13px] leading-relaxed text-fg-3">{ev.text}</p>
                                {ev.evidence?.quote && <EvidenceQuote className="mt-1.5" text={ev.evidence.quote} documentId={ev.evidence.document_id} documentTitle={ev.evidence.document_title} start={ev.evidence.start} end={ev.evidence.end} />}
                              </div>
                            )
                          })}
                          <Link to={`/people/${r.person.id}`} className="inline-block text-[13px] text-blue hover:underline">
                            Open the profile of {r.person.name}
                          </Link>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ol>
              <p className="mt-3 text-xs leading-relaxed text-fg-3" data-testid="expertise-method">
                {results.data.method}
              </p>
            </>
          )}
        </div>
      )}
    </Card>
  )
}

export function PeoplePage() {
  useDocumentTitle('People & Teams')
  const navigate = useNavigate()
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  const department = params.get('department') ?? ''
  const list = useQuery({
    queryKey: ['people', { q: params.get('q') ?? '', department }],
    queryFn: () => api.get<PeopleList>('/api/people', { q: params.get('q'), department }),
    placeholderData: keepPreviousData,
  })
  const team = list.data?.departments.find((d) => d.name === department)

  return (
    <Page>
      <PageHeader title="People & Teams" description="The company directory with each person's projects, responsibilities and documented contributions. Profiles show only professional, documented facts." />
      <ExpertiseSearch />

      <div className="mb-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="Team">
        <FilterChip active={!department} onClick={() => setUrl({ department: null })}>
          Everyone
        </FilterChip>
        {list.data?.departments.map((d) => (
          <FilterChip key={d.id} active={department === d.name} count={d.listed} onClick={() => setUrl({ department: department === d.name ? null : d.name })}>
            {d.name}
          </FilterChip>
        ))}
      </div>

      {team && (
        <Card className="mb-4 flex flex-wrap items-center gap-x-8 gap-y-3 p-4" data-testid="team-card">
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-fg">{team.name}</p>
            <p className="mt-0.5 text-[13px] leading-relaxed text-fg-3">{team.description}</p>
          </div>
          <dl className="flex gap-8 text-[13px]">
            <div>
              <dt className="text-xs text-fg-3">Head</dt>
              <dd>
                {team.head_id ? (
                  <Link to={`/people/${team.head_id}`} className="text-fg hover:text-violet hover:underline">
                    {team.head_name}
                  </Link>
                ) : (
                  <span className="text-fg-3">None recorded</span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-fg-3">Headcount</dt>
              <dd className="tabular text-fg">{formatNumber(team.headcount)}</dd>
            </div>
            <div>
              <dt className="text-xs text-fg-3">In this directory</dt>
              <dd className="tabular text-fg">{formatNumber(team.listed)}</dd>
            </div>
          </dl>
        </Card>
      )}

      {list.isPending && <LoadingRows rows={8} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data && (
        <DataTable
          columns={COLUMNS}
          rows={list.data.items}
          rowKey={(p) => p.id}
          caption="Company directory"
          pageSize={15}
          exportName="companybrain-directory"
          initialSort={{ key: 'name', dir: 'asc' }}
          onRowClick={(p) => navigate(`/people/${p.id}`)}
          toolbar={
            <>
              <div className="relative w-full max-w-xs">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
                <Input aria-label="Search the directory" placeholder="Search by name, title or expertise" className="h-8 pl-9 text-[13px]" value={text} onChange={(e) => setText(e.target.value)} />
              </div>
              <span className="tabular text-[13px] text-fg-3" data-testid="people-total">
                {list.data.total} {list.data.total === 1 ? 'person' : 'people'}
              </span>
            </>
          }
          empty={<EmptyState className="border-0" icon={<Users className="h-5 w-5" />} title="Nobody matches" body="Change the search or pick another team." />}
        />
      )}
    </Page>
  )
}
