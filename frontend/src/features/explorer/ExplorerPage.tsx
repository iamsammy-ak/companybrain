import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { BookMarked, Building2, CheckSquare, Compass, FileText, FolderKanban, Gavel, Handshake, ListTree, Search, UserRound, Users, Workflow, X, type LucideIcon } from 'lucide-react'
import { api } from '../../api/client'
import type { ExplorerItem, ExplorerResults, PeopleList, ProjectList } from '../../api/types'
import { SimulatedBadge } from '../../components/badges'
import { Badge, Button, Card, Input, Select } from '../../components/ui/primitives'
import { EmptyState, ErrorState, LoadingRows, Page, PageHeader } from '../../components/ui/states'
import { Pagination } from '../../components/ui/table'
import { cn, formatDate, formatNumber, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'
import { recordUrl } from '../../lib/records'

const PAGE_SIZE = 20

const TYPE_ICON: Record<string, LucideIcon> = {
  document: FileText,
  person: UserRound,
  project: FolderKanban,
  decision: Gavel,
  meeting: Users,
  memory: BookMarked,
  supplier: Building2,
  customer: Handshake,
  contract: FileText,
  process: Workflow,
  action_item: CheckSquare,
}

const SOURCE_LABEL: Record<string, string> = {
  seed: 'Demo data',
  upload: 'Uploaded in the app',
  record: 'Structured record',
  extracted: 'Extracted from a document',
  meeting: 'Meeting record',
  user: 'Added by a person',
  import: 'CSV import',
  rest: 'REST pull',
  simulated: 'Simulated sample content',
}
const sourceLabel = (value: string) => SOURCE_LABEL[value] ?? (value.startsWith('simulated') ? `Simulated: ${humanize(value.split(':')[1] ?? '')}` : humanize(value))

function ResultRow({ item }: { item: ExplorerItem }) {
  const Icon = TYPE_ICON[item.type] ?? ListTree
  const url = item.url ?? recordUrl(item.type, item.id)
  const title = <span className="text-[14px] font-medium leading-snug text-fg group-hover:text-violet">{item.title}</span>
  return (
    <li className="group px-4 py-3.5" data-testid="explorer-item">
      <div className="flex gap-3">
        <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-raised text-fg-3">
          <Icon className="h-4 w-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {url ? (
              <Link to={url} className="min-w-0 hover:underline">
                {title}
              </Link>
            ) : (
              title
            )}
            <Badge>{item.badge || item.type_label}</Badge>
            {item.simulated && <SimulatedBadge />}
          </div>
          {item.snippet && <p className="mt-1 line-clamp-2 max-w-[90ch] text-[13px] leading-relaxed text-fg-3">{item.snippet}</p>}
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-fg-3">
            <span>{item.type_label}</span>
            {item.department && <span>{item.department}</span>}
            {item.date && <span className="tabular">{formatDate(item.date)}</span>}
            {item.people.slice(0, 3).map((p) => (
              <Link key={p.id} to={`/people/${p.id}`} className="text-fg-2 hover:text-violet hover:underline">
                {p.name}
              </Link>
            ))}
            {item.projects.slice(0, 2).map((p) => (
              <Link key={p.id} to={`/projects/${p.id}`} className="text-fg-2 hover:text-violet hover:underline">
                {p.name}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </li>
  )
}

function Facet({ title, items, value, onChange, labelOf }: { title: string; items: { value: string; count: number; label?: string | null }[]; value: string; onChange: (next: string) => void; labelOf?: (v: string) => string }) {
  if (items.length === 0) return null
  return (
    <fieldset>
      <legend className="mb-1.5 text-xs font-medium text-fg-3">{title}</legend>
      <ul className="space-y-0.5">
        {items.map((f) => {
          const active = value === f.value
          return (
            <li key={f.value}>
              <button
                type="button"
                aria-pressed={active}
                onClick={() => onChange(active ? '' : f.value)}
                className={cn('flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors', active ? 'bg-violet/15 text-fg' : 'text-fg-2 hover:bg-raised/70 hover:text-fg')}
              >
                <span className="truncate">{f.label ?? labelOf?.(f.value) ?? (f.value || 'None')}</span>
                <span className="tabular shrink-0 text-xs text-fg-3">{formatNumber(f.count)}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </fieldset>
  )
}

export function ExplorerPage() {
  useDocumentTitle('Knowledge Explorer')
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)
  const urlQ = params.get('q') ?? ''

  useEffect(() => {
    if (urlQ !== q) setUrl({ q, page: null })
    // The debounced text is the only driver here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  // Arriving from the global search with a new ?q= replaces the text in the box.
  useEffect(() => {
    setText((current) => (current.trim() === urlQ ? current : urlQ))
  }, [urlQ])

  const filters = {
    q: urlQ,
    types: params.get('type') ?? '',
    department: params.get('department') ?? '',
    source: params.get('source') ?? '',
    project_id: params.get('project') ?? '',
    person_id: params.get('person') ?? '',
    date_from: params.get('from') ?? '',
    date_to: params.get('to') ?? '',
    sort: params.get('sort') ?? (urlQ ? 'relevance' : 'date'),
    page: Math.max(1, Number(params.get('page') ?? '1') || 1),
  }
  const results = useQuery({
    queryKey: ['explorer', filters],
    queryFn: () => api.get<ExplorerResults>('/api/explorer', { ...filters, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const projects = useQuery({ queryKey: ['projects', 'all'], queryFn: () => api.get<ProjectList>('/api/projects'), staleTime: 5 * 60_000 })
  const people = useQuery({ queryKey: ['people', 'all'], queryFn: () => api.get<PeopleList>('/api/people'), staleTime: 5 * 60_000 })

  const facets = results.data?.facets ?? {}
  const active = [filters.types, filters.department, filters.source, filters.project_id, filters.person_id, filters.date_from, filters.date_to].filter(Boolean).length
  const clear = () => setUrl({ type: null, department: null, source: null, project: null, person: null, from: null, to: null, page: null })

  return (
    <Page>
      <PageHeader title="Knowledge Explorer" description="Browse everything the knowledge base holds: documents, people, projects, decisions, meetings, memories, suppliers, customers, contracts and processes. Filters and counts cover only what you may view." />

      <div className="mb-5 flex flex-wrap gap-2">
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search all knowledge" placeholder="Search the full text of documents and records" className="h-11 pl-10 text-[15px]" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Sort" className="h-11 !w-auto min-w-[170px]" value={filters.sort} onChange={(e) => setUrl({ sort: e.target.value, page: null })}>
          <option value="relevance">Sort: Relevance</option>
          <option value="date">Sort: Newest first</option>
          <option value="title">Sort: Title</option>
        </Select>
      </div>

      <div className="grid gap-6 lg:grid-cols-[240px_minmax(0,1fr)]">
        <aside aria-label="Filters" className="space-y-5">
          <Facet title="Record type" items={facets.type ?? []} value={filters.types} onChange={(v) => setUrl({ type: v, page: null })} />
          <Facet title="Department" items={(facets.department ?? []).filter((f) => f.value)} value={filters.department} onChange={(v) => setUrl({ department: v, page: null })} />
          <Facet title="Source" items={facets.source ?? []} value={filters.source} onChange={(v) => setUrl({ source: v, page: null })} labelOf={sourceLabel} />
          <div className="space-y-2">
            <p className="text-xs font-medium text-fg-3">Project</p>
            <Select aria-label="Project" value={filters.project_id} onChange={(e) => setUrl({ project: e.target.value, page: null })}>
              <option value="">Any project</option>
              {projects.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <p className="pt-1 text-xs font-medium text-fg-3">Person</p>
            <Select aria-label="Person" value={filters.person_id} onChange={(e) => setUrl({ person: e.target.value, page: null })}>
              <option value="">Anyone</option>
              {people.data?.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <p className="pt-1 text-xs font-medium text-fg-3">Dated between</p>
            <div className="grid grid-cols-2 gap-2">
              <Input type="date" aria-label="From date" value={filters.date_from} max={filters.date_to || undefined} onChange={(e) => setUrl({ from: e.target.value, page: null })} className="px-2 text-xs [color-scheme:dark]" />
              <Input type="date" aria-label="To date" value={filters.date_to} min={filters.date_from || undefined} onChange={(e) => setUrl({ to: e.target.value, page: null })} className="px-2 text-xs [color-scheme:dark]" />
            </div>
          </div>
          {active > 0 && (
            <Button size="sm" variant="ghost" icon={<X className="h-3.5 w-3.5" />} onClick={clear}>
              Clear {active} {active === 1 ? 'filter' : 'filters'}
            </Button>
          )}
        </aside>

        <section aria-label="Results" className="min-w-0">
          {results.isPending && <LoadingRows rows={8} />}
          {results.isError && <ErrorState error={results.error} onRetry={() => void results.refetch()} />}
          {results.data && (
            <>
              <p className="tabular mb-2.5 text-[13px] text-fg-3" role="status" data-testid="explorer-total">
                {formatNumber(results.data.total)} {results.data.total === 1 ? 'record' : 'records'}
                {results.data.query ? ` matching "${results.data.query}"` : ''}
              </p>
              {results.data.total === 0 ? (
                <EmptyState
                  icon={<Compass className="h-5 w-5" />}
                  title="Nothing matches"
                  body="Try other words or remove a filter. Records your role may not view are never listed, so an empty result does not tell you whether something exists."
                  action={active > 0 ? <Button onClick={clear}>Clear filters</Button> : undefined}
                />
              ) : (
                <>
                  <Card>
                    <ul className="divide-y divide-line/70">
                      {results.data.items.map((item) => (
                        <ResultRow key={`${item.type}:${item.id}`} item={item} />
                      ))}
                    </ul>
                  </Card>
                  {results.data.total > PAGE_SIZE && <Pagination page={results.data.page} pageSize={results.data.page_size} total={results.data.total} onPage={(page) => setUrl({ page: String(page) }, { replace: false })} />}
                </>
              )}
            </>
          )}
        </section>
      </div>
    </Page>
  )
}
