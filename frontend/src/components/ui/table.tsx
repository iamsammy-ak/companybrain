import { useMemo, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown, Download } from 'lucide-react'
import { cn, downloadText, formatNumber, toCsv } from '../../lib/format'
import { Button, IconButton } from './primitives'

export interface Column<T> {
  key: string
  header: string
  cell: (row: T) => ReactNode
  /** Enables sorting on this column (client-side tables only). */
  sort?: (row: T) => string | number | null | undefined
  /** Value written to the CSV export; columns without it are left out. */
  csv?: (row: T) => string | number | null | undefined
  align?: 'left' | 'right'
  className?: string
  /** Hide below the `md` breakpoint to keep narrow screens readable. */
  hideOnMobile?: boolean
  width?: string
  /** Written to the CSV export but not shown as a table column. */
  exportOnly?: boolean
}

interface DataTableProps<T> {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string | number
  caption: string
  /** Client-side page size. Omit to show every row. */
  pageSize?: number
  exportName?: string
  empty?: ReactNode
  onRowClick?: (row: T) => void
  initialSort?: { key: string; dir: 'asc' | 'desc' }
  dense?: boolean
  toolbar?: ReactNode
}

export function DataTable<T>({ columns: allColumns, rows, rowKey, caption, pageSize, exportName, empty, onRowClick, initialSort, dense, toolbar }: DataTableProps<T>) {
  const [sort, setSort] = useState<{ key: string; dir: 'asc' | 'desc' } | null>(initialSort ?? null)
  const [page, setPage] = useState(1)
  const columns = useMemo(() => allColumns.filter((c) => !c.exportOnly), [allColumns])

  const sorted = useMemo(() => {
    if (!sort) return rows
    const column = columns.find((c) => c.key === sort.key)
    if (!column?.sort) return rows
    const get = column.sort
    const factor = sort.dir === 'asc' ? 1 : -1
    return [...rows].sort((a, b) => {
      const x = get(a)
      const y = get(b)
      if (x === y) return 0
      if (x === null || x === undefined || x === '') return 1
      if (y === null || y === undefined || y === '') return -1
      if (typeof x === 'number' && typeof y === 'number') return (x - y) * factor
      return String(x).localeCompare(String(y), 'en', { numeric: true, sensitivity: 'base' }) * factor
    })
  }, [rows, sort, columns])

  const pages = pageSize ? Math.max(1, Math.ceil(sorted.length / pageSize)) : 1
  const current = Math.min(page, pages)
  const visible = pageSize ? sorted.slice((current - 1) * pageSize, current * pageSize) : sorted

  const toggleSort = (key: string) => {
    setPage(1)
    setSort((s) => (s?.key === key ? (s.dir === 'asc' ? { key, dir: 'desc' } : null) : { key, dir: 'asc' }))
  }

  const exportCsv = () => {
    const cols = allColumns.filter((c) => c.csv)
    downloadText(`${exportName}.csv`, toCsv(cols.map((c) => c.header), sorted.map((row) => cols.map((c) => c.csv?.(row)))))
  }

  return (
    <div className="min-w-0">
      {(toolbar || exportName) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">{toolbar}</div>
          {exportName && (
            <Button size="sm" icon={<Download className="h-3.5 w-3.5" />} onClick={exportCsv} disabled={rows.length === 0}>
              Export CSV
            </Button>
          )}
        </div>
      )}
      <div className="overflow-x-auto rounded-xl border border-line bg-panel">
        <table className="w-full border-collapse text-left text-[13px]">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-line text-xs text-fg-3">
              {columns.map((c) => {
                const active = sort?.key === c.key
                return (
                  <th
                    key={c.key}
                    scope="col"
                    style={c.width ? { width: c.width } : undefined}
                    aria-sort={active ? (sort?.dir === 'asc' ? 'ascending' : 'descending') : undefined}
                    className={cn('whitespace-nowrap px-3 py-2.5 font-medium', c.align === 'right' && 'text-right', c.hideOnMobile && 'hidden md:table-cell')}
                  >
                    {c.sort ? (
                      <button type="button" onClick={() => toggleSort(c.key)} className={cn('inline-flex items-center gap-1 rounded hover:text-fg', active && 'text-fg')}>
                        {c.header}
                        {active ? sort?.dir === 'asc' ? <ArrowUp className="h-3 w-3" aria-hidden /> : <ArrowDown className="h-3 w-3" aria-hidden /> : <ChevronsUpDown className="h-3 w-3 opacity-50" aria-hidden />}
                      </button>
                    ) : (
                      c.header
                    )}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr
                key={rowKey(row)}
                onClick={onRowClick ? (e) => !(e.target as HTMLElement).closest('a,button,input,select') && onRowClick(row) : undefined}
                className={cn('border-b border-line/70 last:border-0', onRowClick && 'cursor-pointer hover:bg-raised/60')}
              >
                {columns.map((c) => (
                  <td key={c.key} className={cn('px-3 align-top text-fg-2', dense ? 'py-2' : 'py-3', c.align === 'right' && 'tabular text-right', c.hideOnMobile && 'hidden md:table-cell', c.className)}>
                    {c.cell(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {visible.length === 0 && <div className="px-4 py-10 text-center text-[13px] text-fg-3">{empty ?? 'Nothing to show.'}</div>}
      </div>
      {pageSize && sorted.length > pageSize && <Pagination page={current} pageSize={pageSize} total={sorted.length} onPage={setPage} />}
    </div>
  )
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  return (
    <nav className="mt-3 flex items-center justify-between gap-3 text-[13px] text-fg-3" aria-label="Pagination">
      <span className="tabular">
        {formatNumber(from)}–{formatNumber(to)} of {formatNumber(total)}
      </span>
      <div className="flex items-center gap-1">
        <IconButton label="Previous page" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft className="h-4 w-4" />
        </IconButton>
        <span className="tabular px-1">
          Page {page} of {pages}
        </span>
        <IconButton label="Next page" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          <ChevronRight className="h-4 w-4" />
        </IconButton>
      </div>
    </nav>
  )
}
