import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, ArrowUpRight, ChevronDown, Crosshair, Maximize, Minus, Plus, Search, Waypoints, X } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { GraphNeighbour, GraphNodeDetail, GraphOut, GraphSearchHit, MetaOptions } from '../../api/types'
import { EvidenceQuote } from '../../components/Evidence'
import { Badge, Button, IconButton, Skeleton, Spinner, buttonClass } from '../../components/ui/primitives'
import { EmptyState, ErrorState } from '../../components/ui/states'
import { cn, formatDate, formatNumber, formatPercent, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useMediaQuery, useUrlState } from '../../lib/hooks'
import { GraphCanvas, type GraphCanvasHandle } from './GraphCanvas'
import { ShapeSwatch, TYPE_STYLE } from './graphStyle'

const TYPE_ORDER = Object.keys(TYPE_STYLE)
const RELATED_GROUPS: { key: keyof GraphNodeDetail['related']; label: string }[] = [
  { key: 'documents', label: 'Documents' },
  { key: 'people', label: 'People' },
  { key: 'projects', label: 'Projects' },
  { key: 'decisions', label: 'Decisions' },
  { key: 'meetings', label: 'Meetings' },
  { key: 'suppliers', label: 'Suppliers' },
  { key: 'customers', label: 'Customers' },
  { key: 'contracts', label: 'Contracts' },
  { key: 'departments', label: 'Departments' },
  { key: 'processes', label: 'Business processes' },
]

/* ------------------------------------------------------------ Node search */

function NodeSearch({ onPick }: { onPick: (hit: GraphSearchHit) => void }) {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [cursor, setCursor] = useState(0)
  const wrap = useRef<HTMLDivElement>(null)
  const q = useDebounced(text.trim(), 180)
  const hits = useQuery({
    queryKey: ['graph-search', q],
    queryFn: ({ signal }) => api.get<GraphSearchHit[]>('/api/graph/search', { q, limit: 12 }, signal),
    enabled: q.length >= 2,
    staleTime: 30_000,
  })
  useEffect(() => setCursor(0), [q])
  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [])

  const pick = (hit: GraphSearchHit) => {
    setOpen(false)
    setText('')
    onPick(hit)
  }
  const show = open && q.length >= 2

  return (
    <div ref={wrap} className="relative w-full sm:w-[300px]">
      <Search className="pointer-events-none absolute left-3 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
      <input
        type="search"
        role="combobox"
        aria-expanded={show}
        aria-controls="graph-search-list"
        aria-label="Find a record in the graph"
        placeholder="Find a person, project, supplier, document"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          const list = hits.data ?? []
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setCursor((c) => Math.min(list.length - 1, c + 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setCursor((c) => Math.max(0, c - 1))
          } else if (e.key === 'Enter' && list[cursor]) {
            e.preventDefault()
            pick(list[cursor])
          } else if (e.key === 'Escape') {
            setOpen(false)
          }
        }}
        className="h-9 w-full rounded-lg border border-line-strong bg-panel/95 pl-9 pr-3 text-sm text-fg backdrop-blur hover:border-fg-3/50 focus:border-violet focus:outline-none focus:ring-2 focus:ring-violet/25 [&::-webkit-search-cancel-button]:hidden"
      />
      {show && (
        <div id="graph-search-list" role="listbox" className="absolute left-0 right-0 top-full z-30 mt-1.5 max-h-[320px] overflow-y-auto rounded-xl border border-line-strong bg-panel p-1.5 shadow-pop">
          {hits.isFetching && !hits.data && (
            <p className="flex items-center gap-2 px-2.5 py-3 text-[13px] text-fg-3">
              <Spinner /> Searching
            </p>
          )}
          {hits.isError && <p className="px-2.5 py-3 text-[13px] text-danger">{errorMessage(hits.error)}</p>}
          {hits.data && hits.data.length === 0 && <p className="px-2.5 py-3 text-[13px] text-fg-3">No record you can see is named like "{q}".</p>}
          {hits.data?.map((hit, index) => (
            <button
              key={hit.id}
              type="button"
              role="option"
              aria-selected={index === cursor}
              onMouseEnter={() => setCursor(index)}
              onClick={() => pick(hit)}
              className={cn('flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left', index === cursor ? 'bg-raised' : 'hover:bg-raised/60')}
            >
              <ShapeSwatch type={hit.type} size={16} className="shrink-0" />
              <span className="min-w-0 flex-1 truncate text-[13.5px] text-fg">{hit.label}</span>
              <span className="shrink-0 text-xs text-fg-3">{hit.type_label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/* ----------------------------------------------------------- Detail panel */

function fieldValue(key: string, value: unknown): React.ReactNode {
  if (value === null || value === undefined || value === '') return null
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number') return key.includes('share') ? formatPercent(value) : formatNumber(value)
  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}/.test(value)) return formatDate(value)
    if (['status', 'health', 'doc_type', 'contract_type'].includes(key)) return humanize(value)
    return value
  }
  if (Array.isArray(value)) {
    const items = value.filter((v) => typeof v === 'string') as string[]
    if (items.length === 0) return null
    return (
      <span className="flex flex-wrap gap-1">
        {items.map((v) => (
          <Badge key={v}>{v}</Badge>
        ))}
      </span>
    )
  }
  if (typeof value === 'object') {
    const person = value as { id?: unknown; name?: unknown; title?: unknown }
    if (typeof person.id === 'string' && typeof person.name === 'string') {
      return (
        <Link to={`/people/${person.id}`} className="text-fg hover:text-violet hover:underline">
          {person.name}
          {typeof person.title === 'string' && person.title ? <span className="text-fg-3"> · {person.title}</span> : null}
        </Link>
      )
    }
  }
  return null
}

const HIDDEN_FIELDS = new Set(['url', 'document_id', 'doc_type', 'superseded'])

function NodePanel({ nodeId, onSelect, onFocus, onClose, focused }: { nodeId: string; onSelect: (id: string) => void; onFocus: (id: string) => void; onClose: () => void; focused: boolean }) {
  const detail = useQuery({ queryKey: ['graph-node', nodeId], queryFn: () => api.get<GraphNodeDetail>(`/api/graph/nodes/${nodeId}`) })
  const [openEdge, setOpenEdge] = useState<string | null>(null)
  useEffect(() => setOpenEdge(null), [nodeId])

  const edgesByOther = useMemo(() => {
    const map = new Map<string, GraphNodeDetail['edges']>()
    for (const edge of detail.data?.edges ?? []) {
      const list = map.get(edge.other.id) ?? []
      list.push(edge)
      map.set(edge.other.id, list)
    }
    return map
  }, [detail.data])

  if (detail.isPending) {
    return (
      <div className="space-y-3 p-4" role="status" aria-label="Loading record">
        <Skeleton className="h-6 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
        <Skeleton className="h-24" />
        <Skeleton className="h-40" />
      </div>
    )
  }
  if (detail.isError) {
    return (
      <div className="p-4">
        <div className="mb-2 flex justify-end">
          <IconButton label="Close panel" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        </div>
        <ErrorState error={detail.error} what="This record" compact onRetry={() => void detail.refetch()} />
      </div>
    )
  }

  const { node, record, related, edges } = detail.data
  const url = typeof record.url === 'string' ? record.url : null
  const description = [record.summary, record.description, record.responsibilities, record.notes].find((v) => typeof v === 'string' && v) as string | undefined
  const rationale = typeof record.rationale === 'string' ? record.rationale : null
  const fields = Object.entries(record).filter(([key]) => !HIDDEN_FIELDS.has(key) && !['summary', 'description', 'responsibilities', 'notes', 'rationale'].includes(key))
  const evidenceTotal = edges.reduce((sum, e) => sum + e.evidence.length, 0)

  const neighbour = (n: GraphNeighbour) => {
    const list = edgesByOther.get(n.id) ?? []
    const excerpts = list.flatMap((e) => e.evidence.map((ev) => ({ ...ev, relation: e.label })))
    const labels = [...new Set(list.map((e) => e.label))]
    const key = `${n.id}`
    const open = openEdge === key
    return (
      <li key={`${n.id}:${n.relation}:${n.direction}`} className="rounded-lg border border-line bg-raised/30" data-testid="graph-neighbour">
        <div className="flex items-start gap-2 p-2.5">
          <ShapeSwatch type={n.type} size={16} className="mt-0.5 shrink-0" />
          <div className="min-w-0 flex-1">
            <button type="button" onClick={() => onSelect(n.id)} className="block max-w-full text-left text-[13px] font-medium leading-snug text-fg hover:text-violet hover:underline">
              {n.label}
            </button>
            <p className="mt-0.5 flex flex-wrap items-center gap-1 text-xs text-fg-3">
              {n.direction === 'in' ? <ArrowLeft className="h-3 w-3" aria-label="incoming" /> : <ArrowRight className="h-3 w-3" aria-label="outgoing" />}
              {(labels.length > 0 ? labels : [n.relation]).join(', ')}
            </p>
          </div>
          {excerpts.length > 0 ? (
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpenEdge(open ? null : key)}
              className="inline-flex h-6 shrink-0 items-center gap-1 rounded-md border border-line-strong px-1.5 text-xs text-fg-2 hover:border-violet/50 hover:text-fg"
            >
              {excerpts.length} {excerpts.length === 1 ? 'excerpt' : 'excerpts'}
              <ChevronDown className={cn('h-3 w-3 transition-transform', open && 'rotate-180')} aria-hidden />
            </button>
          ) : (
            <span className="shrink-0 text-xs text-fg-3" title="This relationship comes from the directory, not from a document">
              Directory
            </span>
          )}
        </div>
        {open && (
          <div className="space-y-2 border-t border-line p-2.5">
            {excerpts.map((ev, i) => (
              <EvidenceQuote key={i} text={ev.quote} documentId={ev.document_id} documentTitle={ev.document_title} url={ev.url} meta={ev.relation} />
            ))}
          </div>
        )}
      </li>
    )
  }

  return (
    <div data-testid="graph-node-panel">
      <div className="sticky top-0 z-10 border-b border-line bg-panel/95 p-4 backdrop-blur">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-raised">
            <ShapeSwatch type={node.type} size={20} />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-[15px] font-semibold leading-snug text-fg [overflow-wrap:anywhere]">{node.label}</h2>
            <p className="mt-0.5 text-xs text-fg-3">{[node.type_label, node.subtitle && /^\d{4}-\d{2}-\d{2}$/.test(node.subtitle) ? formatDate(node.subtitle) : node.subtitle, node.department].filter(Boolean).join(' · ')}</p>
          </div>
          <IconButton label="Close panel" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {url && (
            <Link to={url} className={buttonClass('primary', 'sm')}>
              Open record
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          )}
          {!focused && (
            <Button size="sm" icon={<Crosshair className="h-3.5 w-3.5" />} onClick={() => onFocus(node.id)}>
              Focus on its neighbourhood
            </Button>
          )}
        </div>
      </div>

      <div className="space-y-5 p-4">
        {description && <p className="text-[13.5px] leading-relaxed text-fg-2">{description}</p>}
        {rationale && (
          <div>
            <h3 className="mb-1 text-xs font-medium text-fg-3">Why</h3>
            <p className="text-[13px] leading-relaxed text-fg-2">{rationale}</p>
          </div>
        )}
        {fields.length > 0 && (
          <dl className="grid grid-cols-[minmax(96px,auto)_1fr] gap-x-4 gap-y-2 text-[13px]">
            {fields.map(([key, value]) => {
              const rendered = fieldValue(key, value)
              if (rendered === null) return null
              return (
                <div key={key} className="contents">
                  <dt className="text-fg-3">{humanize(key)}</dt>
                  <dd className="min-w-0 text-fg-2 [overflow-wrap:anywhere]">{rendered}</dd>
                </div>
              )
            })}
          </dl>
        )}

        <p className="rounded-lg border border-line bg-sunken/50 px-3 py-2 text-xs leading-relaxed text-fg-3" data-testid="graph-node-stats">
          {formatNumber(edges.length)} {edges.length === 1 ? 'relationship' : 'relationships'} visible to you, backed by {formatNumber(evidenceTotal)} document {evidenceTotal === 1 ? 'excerpt' : 'excerpts'}.
        </p>

        {RELATED_GROUPS.map((group) => {
          const items = related[group.key]
          if (!items || items.length === 0) return null
          // One row per neighbour, even when several relations link the two records.
          const unique = items.filter((item, index) => items.findIndex((other) => other.id === item.id) === index)
          return (
            <section key={group.key} aria-label={group.label}>
              <h3 className="mb-2 flex items-baseline gap-2 text-[13px] font-semibold text-fg">
                {group.label}
                <span className="tabular text-xs font-normal text-fg-3">{unique.length}</span>
              </h3>
              <ul className="space-y-1.5">{unique.map(neighbour)}</ul>
            </section>
          )
        })}
        {edges.length === 0 && <p className="text-[13px] text-fg-3">No relationships of this record are visible to you.</p>}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

export function GraphPage() {
  useDocumentTitle('Knowledge Graph')
  const [params, setUrl] = useUrlState()
  const canvas = useRef<GraphCanvasHandle>(null)
  const desktop = useMediaQuery('(min-width: 1024px)')
  const focus = params.get('focus')
  const depth = Math.max(1, Math.min(3, Number(params.get('depth') ?? '1') || 1))
  const hidden = useMemo(() => new Set((params.get('hide') ?? '').split(',').filter(Boolean)), [params])
  const selected = params.get('node') ?? focus
  const [legendOpen, setLegendOpen] = useState(false)

  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const types = useMemo(() => {
    const known = meta.data?.entity_types ?? []
    return [...known].sort((a, b) => TYPE_ORDER.indexOf(a.value) - TYPE_ORDER.indexOf(b.value))
  }, [meta.data])
  const visibleTypes = types.filter((t) => !hidden.has(t.value)).map((t) => t.value)
  const typesParam = hidden.size > 0 && types.length > 0 ? visibleTypes.join(',') : undefined
  const noneVisible = types.length > 0 && visibleTypes.length === 0

  // The unfiltered neighbourhood gives the per-type counts on the chips; the canvas draws the filtered one.
  const base = useQuery({
    queryKey: ['graph', { focus, depth }],
    queryFn: () => api.get<GraphOut>('/api/graph', { focus, depth: focus ? depth : undefined, limit: 1000 }),
    placeholderData: keepPreviousData,
  })
  const filtered = useQuery({
    queryKey: ['graph', { focus, depth, types: typesParam }],
    queryFn: () => api.get<GraphOut>('/api/graph', { focus, depth: focus ? depth : undefined, types: typesParam, limit: 1000 }),
    enabled: Boolean(typesParam),
    placeholderData: keepPreviousData,
  })
  const graph = noneVisible ? undefined : typesParam ? filtered.data : base.data
  const loading = typesParam ? filtered.isPending : base.isPending
  const failure = typesParam ? filtered.error : base.error
  const counts = useMemo(() => new Map((base.data?.stats.by_type ?? []).map((t) => [t.type, t.count])), [base.data])

  const nodes = graph?.nodes
  const edges = graph?.edges
  const emptyNodes = useMemo(() => [], [])
  const inGraph = useCallback((id: string) => Boolean(nodes?.some((n) => n.id === id)), [nodes])

  const focusOn = useCallback((id: string) => setUrl({ focus: id, node: null, depth: null }, { replace: false }), [setUrl])
  const selectAndCenter = useCallback(
    (id: string) => {
      setUrl({ node: id === focus ? null : id }, { replace: true })
      window.setTimeout(() => canvas.current?.centerOn(id), 60)
    },
    [setUrl, focus],
  )

  const onPick = (hit: GraphSearchHit) => {
    if (inGraph(hit.id)) selectAndCenter(hit.id)
    else {
      // Not in the current view (filtered out, or outside the focused neighbourhood): show it with its neighbours.
      const nextHidden = [...hidden].filter((t) => t !== hit.type)
      setUrl({ focus: hit.id, node: null, depth: null, hide: nextHidden.join(',') || null }, { replace: false })
    }
  }

  const toggleType = (type: string) => {
    const next = new Set(hidden)
    if (next.has(type)) next.delete(type)
    else next.add(type)
    setUrl({ hide: [...next].join(',') || null })
  }

  // `node=` (empty) means "nothing selected" while a focus is active.
  const explicitNone = params.has('node') && params.get('node') === ''
  const selectedId = explicitNone ? null : selected
  const focusNode = focus ? (base.data?.nodes.find((n) => n.id === focus) ?? null) : null
  const stats = graph?.stats
  const panelOpen = Boolean(selectedId)

  const panel = selectedId ? <NodePanel nodeId={selectedId} onSelect={selectAndCenter} onFocus={focusOn} onClose={() => (focus ? setUrl({ node: '' }) : setUrl({ node: null }))} focused={focus === selectedId} /> : null

  return (
    <div className="flex h-[calc(100vh-56px)] min-h-[520px] flex-col">
      <div className="z-20 shrink-0 border-b border-line bg-bg px-3 py-2.5 sm:px-4">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="flex items-center gap-2 text-[15px] font-semibold text-fg">
            <Waypoints className="h-4 w-4 text-violet" aria-hidden />
            Knowledge Graph
          </h1>
          <NodeSearch onPick={onPick} />
          {focus && (
            <div className="flex flex-wrap items-center gap-2" data-testid="focus-bar">
              <span className="inline-flex h-8 max-w-[260px] items-center gap-1.5 rounded-lg border border-violet/40 bg-violet/10 pl-2.5 pr-1 text-[13px] text-fg">
                <Crosshair className="h-3.5 w-3.5 shrink-0 text-violet" aria-hidden />
                <span className="truncate">{focusNode?.label ?? focus}</span>
                <button type="button" aria-label="Show the whole graph" title="Show the whole graph" onClick={() => setUrl({ focus: null, node: selectedId, depth: null }, { replace: false })} className="flex h-6 w-6 items-center justify-center rounded-md text-fg-2 hover:bg-violet/20 hover:text-fg">
                  <X className="h-3.5 w-3.5" aria-hidden />
                </button>
              </span>
              <div className="flex items-center rounded-lg border border-line-strong bg-sunken p-0.5" role="group" aria-label="Depth around the focused record">
                <span className="px-2 text-xs text-fg-3">Depth</span>
                {[1, 2, 3].map((d) => (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={depth === d}
                    onClick={() => setUrl({ depth: d === 1 ? null : String(d) })}
                    className={cn('tabular h-7 w-7 rounded-md text-xs font-semibold transition-colors', depth === d ? 'bg-raised text-fg' : 'text-fg-3 hover:text-fg')}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>
          )}
          <p className="tabular ml-auto text-xs text-fg-3" data-testid="graph-stats" role="status">
            {stats ? (
              <>
                {formatNumber(stats.nodes)} records · {formatNumber(stats.edges)} relationships · {formatNumber(stats.evidence_backed_edges)} backed by a document excerpt
              </>
            ) : loading ? (
              'Loading the graph'
            ) : (
              ''
            )}
          </p>
        </div>

        <div className="mt-2.5 flex items-center gap-2">
          <button
            type="button"
            className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border border-line-strong bg-panel px-3 text-[13px] font-medium text-fg-2 sm:hidden"
            aria-expanded={legendOpen}
            onClick={() => setLegendOpen((v) => !v)}
          >
            Types{hidden.size > 0 ? ` (${visibleTypes.length} of ${types.length})` : ''}
            <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', legendOpen && 'rotate-180')} aria-hidden />
          </button>
          <div className={cn('flex-wrap items-center gap-1.5 sm:flex', legendOpen ? 'flex' : 'hidden')} role="group" aria-label="Entity types shown" data-testid="type-filters">
            {types.map((t) => {
              const on = !hidden.has(t.value)
              return (
                <button
                  key={t.value}
                  type="button"
                  aria-pressed={on}
                  data-type={t.value}
                  onClick={() => toggleType(t.value)}
                  className={cn(
                    'inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium transition-colors',
                    on ? 'border-line-strong bg-panel text-fg hover:border-fg-3/60' : 'border-dashed border-line-strong bg-transparent text-fg-3 line-through decoration-fg-3/60 hover:text-fg-2',
                  )}
                >
                  <ShapeSwatch type={t.value} size={14} className={on ? '' : 'opacity-40'} />
                  {t.label}
                  <span className="tabular text-fg-3 no-underline">{counts.get(t.value) ?? 0}</span>
                </button>
              )
            })}
            {hidden.size > 0 && (
              <Button size="sm" variant="ghost" onClick={() => setUrl({ hide: null })}>
                Show all types
              </Button>
            )}
          </div>
        </div>
      </div>

      <div className="relative flex min-h-0 flex-1">
        <div
          className="relative min-w-0 flex-1"
          style={{ background: 'radial-gradient(900px 600px at 50% 40%, rgb(var(--raised) / 0.55), transparent 70%), radial-gradient(rgb(var(--line) / 0.55) 1px, transparent 1px) 0 0 / 28px 28px' }}
        >
          {loading && !graph && !noneVisible && (
            <div className="absolute inset-0 flex items-center justify-center" role="status" aria-label="Loading the graph">
              <Spinner className="h-5 w-5" />
            </div>
          )}
          {Boolean(failure) && !graph && (
            <div className="absolute inset-0 flex items-center justify-center p-6">
              <div className="w-full max-w-md">
                <ErrorState error={failure} what={focus ? 'The focused record' : 'The graph'} backTo={focus ? '/graph' : undefined} backLabel="Show the whole graph" onRetry={() => void base.refetch()} />
              </div>
            </div>
          )}
          {noneVisible && (
            <div className="absolute inset-0 flex items-center justify-center p-6">
              <EmptyState icon={<Waypoints className="h-5 w-5" />} title="Every entity type is hidden" body="Turn at least one type back on to draw the graph." action={<Button onClick={() => setUrl({ hide: null })}>Show all types</Button>} />
            </div>
          )}
          {graph && graph.nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center p-6">
              <EmptyState icon={<Waypoints className="h-5 w-5" />} title="No records to draw" body="The graph is built from documents, people, projects, meetings and decisions you may view. Upload documents or change the filters." />
            </div>
          )}
          {graph && graph.nodes.length > 0 && (
            <GraphCanvas
              ref={canvas}
              nodes={nodes ?? emptyNodes}
              edges={edges ?? emptyNodes}
              selectedId={selectedId}
              matches={graph.matches}
              onSelect={(id) => (id ? setUrl({ node: id === focus ? null : id }) : focus ? setUrl({ node: '' }) : setUrl({ node: null }))}
              onFocusNode={focusOn}
              label={`Knowledge graph with ${graph.stats.nodes} records and ${graph.stats.edges} relationships`}
            />
          )}

          {graph && graph.nodes.length > 0 && (
            <>
              <div className="absolute bottom-3 left-3 flex flex-col gap-1 rounded-xl border border-line-strong bg-panel/95 p-1 shadow-pop backdrop-blur">
                <IconButton label="Zoom in" size="sm" onClick={() => canvas.current?.zoomBy(1.35)}>
                  <Plus className="h-4 w-4" />
                </IconButton>
                <IconButton label="Zoom out" size="sm" onClick={() => canvas.current?.zoomBy(1 / 1.35)}>
                  <Minus className="h-4 w-4" />
                </IconButton>
                <IconButton label="Fit the graph to the view" size="sm" onClick={() => canvas.current?.fit()}>
                  <Maximize className="h-4 w-4" />
                </IconButton>
              </div>
              <div className="pointer-events-none absolute bottom-3 left-14 right-3 hidden flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-3 md:flex">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-px w-6 bg-fg-3/70" aria-hidden /> backed by a document excerpt
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-6 border-t border-dashed border-fg-3/70" aria-hidden /> from the directory
                </span>
                <span>Size shows the number of connections</span>
                {graph.truncated && <span className="text-warn">Showing the best-connected records only; narrow the filters to see the rest.</span>}
              </div>
            </>
          )}
          {(typesParam ? filtered.isFetching : base.isFetching) && graph && (
            <div className="absolute right-3 top-3 flex items-center gap-2 rounded-lg border border-line-strong bg-panel/95 px-2.5 py-1.5 text-xs text-fg-3" role="status">
              <Spinner /> Updating
            </div>
          )}
        </div>

        {panelOpen && desktop && (
          <aside className="w-[400px] shrink-0 overflow-y-auto border-l border-line bg-panel" aria-label="Selected record">
            {panel}
          </aside>
        )}
        {panelOpen && !desktop && (
          <aside className="absolute inset-x-0 bottom-0 z-20 max-h-[62%] animate-rise-in overflow-y-auto rounded-t-2xl border-t border-line-strong bg-panel shadow-pop" aria-label="Selected record">
            {panel}
          </aside>
        )}
      </div>
    </div>
  )
}
