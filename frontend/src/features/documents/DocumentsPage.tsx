import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { FileText, Search, X } from 'lucide-react'
import { api } from '../../api/client'
import type { DocumentList, DocumentOut, MetaOptions } from '../../api/types'
import { DocStatusBadge, SimulatedBadge, SupersededBadge, VisibilityBadge } from '../../components/badges'
import { Badge, Button, Checkbox, Input, Select } from '../../components/ui/primitives'
import { EmptyState, ErrorState, LoadingRows, Page, PageHeader } from '../../components/ui/states'
import { DataTable, Pagination, type Column } from '../../components/ui/table'
import { formatBytes, formatDate, humanize } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'
import { useSession } from '../../state/session'
import { UploadPanel } from './UploadPanel'

const PAGE_SIZE = 20
const REFRESH = [['documents'], ['home'], ['notifications'], ['insights'], ['graph'], ['explorer'], ['meetings'], ['decisions']]

const SORTS = [
  { value: 'updated', label: 'Recently updated' },
  { value: 'created', label: 'Recently uploaded' },
  { value: 'date', label: 'Document date' },
  { value: 'title', label: 'Title' },
  { value: 'type', label: 'Type' },
  { value: 'department', label: 'Department' },
]

export function FileTypeTile({ ext }: { ext: string }) {
  const label = ext.replace('.', '').toUpperCase().slice(0, 4) || 'FILE'
  return (
    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-raised text-[10px] font-semibold tracking-wide text-fg-2" aria-hidden>
      {label}
    </span>
  )
}

const COLUMNS: Column<DocumentOut>[] = [
  {
    key: 'title',
    header: 'Document',
    csv: (d) => d.title,
    cell: (d) => (
      <div className="flex min-w-[220px] gap-3">
        <FileTypeTile ext={d.ext} />
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Link to={`/documents/${d.id}`} className="text-[13.5px] font-medium text-fg hover:text-violet hover:underline">
              {d.title}
            </Link>
            {d.version > 1 && <Badge>v{d.version}</Badge>}
            {!d.is_current && <SupersededBadge by={d.superseded_by_title} />}
            {d.simulated && <SimulatedBadge />}
          </div>
          {d.status === 'error' ? (
            <p className="mt-0.5 line-clamp-2 text-[13px] text-danger">{d.error || 'Processing failed.'}</p>
          ) : (
            <p className="mt-0.5 line-clamp-2 max-w-[62ch] text-[13px] leading-relaxed text-fg-3">{d.summary || 'No summary yet.'}</p>
          )}
          <p className="mt-1 text-xs text-fg-3 md:hidden">
            {[d.doc_type_label, d.department, d.owner?.name, formatDate(d.created_at)].filter(Boolean).join(' · ')}
          </p>
        </div>
      </div>
    ),
  },
  { key: 'type', header: 'Type', csv: (d) => d.doc_type_label, hideOnMobile: true, cell: (d) => <span className="whitespace-nowrap">{d.doc_type_label}</span> },
  { key: 'department', header: 'Department', csv: (d) => d.department, hideOnMobile: true, cell: (d) => d.department || <span className="text-fg-3">None</span> },
  {
    key: 'owner',
    header: 'Owner',
    csv: (d) => d.owner?.name,
    hideOnMobile: true,
    cell: (d) =>
      d.owner ? (
        <Link to={`/people/${d.owner.id}`} className="whitespace-nowrap hover:text-violet hover:underline">
          {d.owner.name}
        </Link>
      ) : (
        <span className="text-fg-3">None</span>
      ),
  },
  { key: 'uploaded', header: 'Uploaded', csv: (d) => d.created_at, hideOnMobile: true, cell: (d) => <span className="tabular whitespace-nowrap">{formatDate(d.created_at)}</span> },
  { key: 'access', header: 'Access', csv: (d) => d.visibility, hideOnMobile: true, cell: (d) => <VisibilityBadge visibility={d.visibility} /> },
  { key: 'status', header: 'Status', csv: (d) => d.status, cell: (d) => <DocStatusBadge status={d.status} /> },
  { key: 'summary_csv', header: 'Summary', csv: (d) => d.summary, exportOnly: true, cell: () => null },
  { key: 'size', header: 'Size', csv: (d) => d.size, align: 'right', hideOnMobile: true, cell: (d) => <span className="whitespace-nowrap">{formatBytes(d.size)}</span> },
]

export function DocumentsPage() {
  useDocumentTitle('Documents')
  const { me } = useSession()
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)

  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q, page: null })
    // Only the debounced text drives the URL here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])

  const filters = {
    q: params.get('q') ?? '',
    doc_type: params.get('doc_type') ?? '',
    department: params.get('department') ?? '',
    status: params.get('status') ?? '',
    visibility: params.get('visibility') ?? '',
    source: params.get('source') ?? '',
    current_only: params.get('current') === '1',
    sort: params.get('sort') ?? 'updated',
    page: Math.max(1, Number(params.get('page') ?? '1') || 1),
  }
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const list = useQuery({
    queryKey: ['documents', filters],
    queryFn: () => api.get<DocumentList>('/api/documents', { ...filters, current_only: filters.current_only || undefined, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  const typeLabel = (value: string) => meta.data?.doc_types.find((t) => t.value === value)?.label ?? humanize(value)
  const visibilityLabel = (value: string) => meta.data?.visibilities.find((t) => t.value === value)?.label ?? humanize(value)
  const facets = list.data?.facets ?? {}
  const activeFilters = [filters.doc_type, filters.department, filters.status, filters.visibility, filters.source, filters.q].filter(Boolean).length + (filters.current_only ? 1 : 0)
  const set = (key: string) => (e: React.ChangeEvent<HTMLSelectElement>) => setUrl({ [key]: e.target.value, page: null })

  return (
    <Page>
      <PageHeader
        title="Documents"
        description="Every file goes through the same eleven-stage pipeline: extraction, classification, entity linking, chunking, indexing and the knowledge graph. You see the documents your role may open."
      />

      {me.permissions.can_upload && (
        <div className="mb-6">
          <UploadPanel endpoint="/api/documents/upload" title="Drop files here to add them to the knowledge base" hint="Several files at once are fine; each one reports its own progress." refresh={REFRESH} />
        </div>
      )}

      <div className="mb-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-[minmax(200px,1.5fr)_repeat(4,minmax(0,1fr))_minmax(200px,1.15fr)]">
        <div className="relative sm:col-span-2 lg:col-span-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Filter documents by title, file name, summary or keyword" placeholder="Filter by title, summary or keyword" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Document type" value={filters.doc_type} onChange={set('doc_type')}>
          <option value="">All types</option>
          {(facets.doc_type ?? []).map((f) => (
            <option key={f.value} value={f.value}>
              {typeLabel(f.value)} ({f.count})
            </option>
          ))}
        </Select>
        <Select aria-label="Department" value={filters.department} onChange={set('department')}>
          <option value="">All departments</option>
          {(facets.department ?? [])
            .filter((f) => f.value)
            .map((f) => (
              <option key={f.value} value={f.value}>
                {f.value} ({f.count})
              </option>
            ))}
        </Select>
        <Select aria-label="Processing status" value={filters.status} onChange={set('status')}>
          <option value="">All statuses</option>
          {(facets.status ?? []).map((f) => (
            <option key={f.value} value={f.value}>
              {humanize(f.value)} ({f.count})
            </option>
          ))}
          {!(facets.status ?? []).some((f) => f.value === 'duplicate') && <option value="duplicate">Duplicate</option>}
        </Select>
        <Select aria-label="Access level" value={filters.visibility} onChange={set('visibility')}>
          <option value="">All access levels</option>
          {(facets.visibility ?? []).map((f) => (
            <option key={f.value} value={f.value}>
              {visibilityLabel(f.value)} ({f.count})
            </option>
          ))}
        </Select>
        <Select aria-label="Sort" value={filters.sort} onChange={set('sort')}>
          {SORTS.map((s) => (
            <option key={s.value} value={s.value}>
              Sort: {s.label}
            </option>
          ))}
        </Select>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-x-5 gap-y-2">
        <Checkbox checked={filters.current_only} onChange={(v) => setUrl({ current: v ? '1' : null, page: null })}>
          Current versions only
        </Checkbox>
        <Checkbox checked={filters.source === 'simulated'} onChange={(v) => setUrl({ source: v ? 'simulated' : null, page: null })}>
          Simulated sample content only
        </Checkbox>
        {activeFilters > 0 && (
          <Button
            size="sm"
            variant="ghost"
            icon={<X className="h-3.5 w-3.5" />}
            onClick={() => {
              setText('')
              setUrl({ q: null, doc_type: null, department: null, status: null, visibility: null, source: null, current: null, page: null })
            }}
          >
            Clear filters
          </Button>
        )}
        {list.data && (
          <span className="tabular ml-auto text-[13px] text-fg-3" data-testid="documents-total">
            {list.data.total} {list.data.total === 1 ? 'document' : 'documents'}
          </span>
        )}
      </div>

      {list.isPending && <LoadingRows rows={8} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (list.data.total === 0 ? (
          <EmptyState
            icon={<FileText className="h-5 w-5" />}
            title={activeFilters > 0 ? 'No documents match these filters' : 'No documents yet'}
            body={activeFilters > 0 ? 'Change or clear the filters. Documents your role may not open are never listed.' : 'Upload a PDF, Word file, spreadsheet, presentation, CSV or text file to start building the knowledge base.'}
          />
        ) : (
          <>
            <DataTable columns={COLUMNS} rows={list.data.items} rowKey={(d) => d.id} caption="Documents" exportName="companybrain-documents" />
            {list.data.total > PAGE_SIZE && <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onPage={(page) => setUrl({ page: String(page) }, { replace: false })} />}
          </>
        ))}
    </Page>
  )
}
