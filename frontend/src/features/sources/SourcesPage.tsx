import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileUp, Globe } from 'lucide-react'
import { api } from '../../api/client'
import type { DataSource, DataSourceList } from '../../api/types'
import { SourceStatusBadge } from '../../components/badges'
import { Button, Card } from '../../components/ui/primitives'
import { ErrorState, LoadingCards, Page, PageHeader } from '../../components/ui/states'
import { useDocumentTitle } from '../../lib/hooks'
import { useSession } from '../../state/session'
import { SourceCard } from './SourceCard'
import { CsvImportDialog, RestPullDialog, SourceDialog } from './SourceDialogs'

// What each state means, shown once above the cards. The counts beside them come from the API.
const STATES: { status: string; meaning: string }[] = [
  { status: 'connected', meaning: 'A real check against the real system succeeded.' },
  { status: 'built_in', meaning: 'Works in this version without an external system.' },
  { status: 'simulated', meaning: 'Demo simulator with bundled sample content. Not a connection.' },
  { status: 'not_connected', meaning: 'No connection exists.' },
]

export function SourcesPage() {
  useDocumentTitle('Data Sources')
  const { me } = useSession()
  const [open, setOpen] = useState<string | null>(null)
  const [tool, setTool] = useState<'csv' | 'rest' | null>(null)
  const list = useQuery({ queryKey: ['data-sources'], queryFn: () => api.get<DataSourceList>('/api/data-sources') })

  const onOpen = (source: DataSource) => {
    if (source.key === 'csv' && source.can_manage) setTool('csv')
    else setOpen(source.key)
  }
  const canImport = me.permissions.can_import_records
  const labelOf = (status: string) => list.data?.items.find((s) => s.status === status)?.status_label

  return (
    <Page>
      <PageHeader
        title="Data Sources"
        description="Where company knowledge comes from. File upload, CSV import and REST pull work for real in this version. The other connectors show what a real connection needs and offer a clearly labelled demo simulator."
        actions={
          canImport ? (
            <>
              <Button icon={<FileUp className="h-4 w-4" />} onClick={() => setTool('csv')}>
                Import CSV
              </Button>
              <Button icon={<Globe className="h-4 w-4" />} onClick={() => setTool('rest')}>
                Pull from a URL
              </Button>
            </>
          ) : undefined
        }
      />

      {list.isPending && <LoadingCards count={9} height="h-60" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data && (
        <>
          <Card className="mb-6 p-4" as="section">
            <h2 className="sr-only">Connection states</h2>
            <ul className="grid gap-x-6 gap-y-3 sm:grid-cols-2 xl:grid-cols-4" data-testid="state-legend">
              {STATES.map((state) => (
                <li key={state.status} className="flex items-start gap-3">
                  <span className="tabular w-7 shrink-0 pt-0.5 text-right text-lg font-semibold leading-none text-fg" data-testid={`count-${state.status}`}>
                    {list.data.counts[state.status] ?? 0}
                  </span>
                  <span className="min-w-0">
                    <SourceStatusBadge status={state.status} label={labelOf(state.status)} size="sm" />
                    <span className="mt-1 block text-xs leading-relaxed text-fg-3">{state.meaning}</span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-3 border-t border-line pt-3 text-xs text-fg-3">{list.data.sync_note}</p>
          </Card>

          <div className="space-y-8">
            {list.data.categories.map((category) => {
              const items = list.data.items.filter((s) => s.category === category.key)
              if (items.length === 0) return null
              return (
                <section key={category.key} aria-label={category.label}>
                  <h2 className="mb-3 flex items-baseline gap-2 text-sm font-semibold text-fg">
                    {category.label}
                    <span className="tabular text-xs font-normal text-fg-3">{items.length}</span>
                  </h2>
                  <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    {items.map((source) => (
                      <SourceCard key={source.key} source={source} onOpen={onOpen} />
                    ))}
                  </ul>
                </section>
              )
            })}
          </div>
        </>
      )}

      {open && list.data && <SourceDialog sourceKey={open} frequencies={list.data.frequencies} onClose={() => setOpen(null)} />}
      {tool === 'csv' && <CsvImportDialog onClose={() => setTool(null)} />}
      {tool === 'rest' && <RestPullDialog onClose={() => setTool(null)} />}
    </Page>
  )
}
