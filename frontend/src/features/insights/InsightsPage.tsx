import { useEffect, useRef } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BellOff, Database, Lightbulb, RefreshCw, RotateCcw, Search } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { InsightEvidence, InsightList, InsightOut, InsightRecordRef } from '../../api/types'
import { SeverityBadge, StatusBadge } from '../../components/badges'
import { EvidenceQuote } from '../../components/Evidence'
import { useToast } from '../../components/ui/overlay'
import { Badge, Button, Card, FilterChip, Tabs } from '../../components/ui/primitives'
import { EmptyState, ErrorState, LoadingCards, Page, PageHeader } from '../../components/ui/states'
import { cn, formatDate, humanize, relativeTime } from '../../lib/format'
import { useDocumentTitle, useUrlState } from '../../lib/hooks'
import { recordUrl } from '../../lib/records'

type StatusTab = 'open' | 'investigating' | 'dismissed'

function Evidence({ item }: { item: InsightEvidence }) {
  const label = [item.label, item.date ? formatDate(item.date) : null].filter(Boolean).join(' · ')
  if (item.kind === 'document' && item.document_id) {
    return <EvidenceQuote text={item.excerpt ?? ''} documentId={item.document_id} documentTitle={item.document_title} start={item.start} end={item.end} meta={label} />
  }
  const url = item.url ?? recordUrl(item.record_type, item.record_id)
  return (
    <div className="rounded-lg border border-line bg-sunken/50 px-3 py-2" data-testid="evidence">
      <p className="flex items-start gap-2 text-[13px] leading-relaxed text-fg-2">
        <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-fg-3" aria-hidden />
        <span className="[overflow-wrap:anywhere]">{item.excerpt ?? item.title ?? ''}</span>
      </p>
      <p className="mt-1 flex flex-wrap items-center justify-between gap-2 text-xs text-fg-3">
        {url ? (
          <Link to={url} className="text-blue hover:underline">
            Open the {humanize(item.record_type ?? 'record').toLowerCase()} record
          </Link>
        ) : (
          <span>{humanize(item.record_type ?? 'record')} record</span>
        )}
        <span>{label}</span>
      </p>
    </div>
  )
}

function InsightCard({ insight, focused }: { insight: InsightOut; focused?: boolean }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const ref = useRef<HTMLDivElement>(null)
  const evidence = insight.evidence as InsightEvidence[]
  const refs = insight.record_refs as unknown as InsightRecordRef[]

  useEffect(() => {
    if (focused) ref.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [focused])

  const refresh = () => {
    for (const key of ['insights', 'insight', 'home', 'notifications']) void queryClient.invalidateQueries({ queryKey: [key] })
  }
  const act = useMutation({
    mutationFn: (action: 'dismiss' | 'investigate' | 'reopen') => api.post<InsightOut>(`/api/insights/${insight.id}/${action}`),
    onSuccess: (_, action) => {
      refresh()
      if (action === 'dismiss') toast.ok('Insight dismissed', 'It stays dismissed while its evidence is unchanged.')
      if (action === 'reopen') toast.ok('Insight reopened')
      if (action === 'investigate') navigate(`/ask?q=${encodeURIComponent(insight.question)}`)
    },
    onError: (e) => toast.error('Could not update the insight', errorMessage(e)),
  })

  return (
    <Card as="li" className={cn('scroll-mt-20 p-4 sm:p-5', focused && 'border-violet/60 shadow-glow')}>
      <div ref={ref} data-testid="insight-card" data-insight-id={insight.id} data-status={insight.status}>
        <div className="flex flex-wrap items-center gap-1.5">
          <SeverityBadge severity={insight.severity} />
          <Badge>{insight.type_label}</Badge>
          {insight.status !== 'open' && <StatusBadge status={insight.status} />}
          <span className="ml-auto text-xs text-fg-3">Detected {relativeTime(insight.created_at)}</span>
        </div>
        <h2 className="mt-2.5 text-[15.5px] font-semibold leading-snug text-fg">{insight.title}</h2>
        <p className="mt-1.5 max-w-[80ch] text-[13.5px] leading-relaxed text-fg-2">{insight.explanation}</p>

        {refs.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {refs.map((r) => {
              const url = recordUrl(r.type, r.id)
              const text = r.name ?? r.title ?? r.id
              const cls = 'inline-flex max-w-full items-center gap-1.5 rounded-md border border-line-strong bg-raised/60 px-2 py-1 text-xs text-fg-2'
              return url ? (
                <Link key={`${r.type}:${r.id}`} to={url} className={cn(cls, 'hover:border-violet/50 hover:text-fg')} title={humanize(r.type)}>
                  <span className="text-fg-3">{humanize(r.type)}</span>
                  <span className="truncate">{text}</span>
                </Link>
              ) : (
                <span key={`${r.type}:${r.id}`} className={cls}>
                  <span className="text-fg-3">{humanize(r.type)}</span>
                  <span className="truncate">{text}</span>
                </span>
              )
            })}
          </div>
        )}

        <div className="mt-4">
          <h3 className="mb-2 text-xs font-medium text-fg-3">
            Evidence ({evidence.length} {evidence.length === 1 ? 'record' : 'records'})
          </h3>
          {evidence.length === 0 ? (
            <p className="text-[13px] text-fg-3">No evidence you may view is attached.</p>
          ) : (
            <ul className="grid gap-2 lg:grid-cols-2">
              {evidence.map((item, i) => (
                <li key={i}>
                  <Evidence item={item} />
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3.5">
          <Button variant="primary" size="sm" icon={<Search className="h-3.5 w-3.5" />} loading={act.isPending && act.variables === 'investigate'} onClick={() => act.mutate('investigate')}>
            Investigate
          </Button>
          {insight.status === 'dismissed' ? (
            <Button size="sm" icon={<RotateCcw className="h-3.5 w-3.5" />} loading={act.isPending && act.variables === 'reopen'} onClick={() => act.mutate('reopen')}>
              Reopen
            </Button>
          ) : (
            <Button size="sm" icon={<BellOff className="h-3.5 w-3.5" />} loading={act.isPending && act.variables === 'dismiss'} onClick={() => act.mutate('dismiss')}>
              Dismiss
            </Button>
          )}
          <span className="min-w-0 text-xs text-fg-3">Investigate asks: "{insight.question}"</span>
        </div>
      </div>
    </Card>
  )
}

export function InsightsPage() {
  useDocumentTitle('Insights')
  const { insightId } = useParams()
  const queryClient = useQueryClient()
  const toast = useToast()
  const [params, setUrl] = useUrlState()
  const status = (['open', 'investigating', 'dismissed'].includes(params.get('status') ?? '') ? params.get('status') : 'open') as StatusTab
  const type = params.get('type') ?? ''

  const list = useQuery({
    queryKey: ['insights', { status, type }],
    queryFn: () => api.get<InsightList>('/api/insights', { status, type, include_dismissed: status === 'dismissed' ? true : undefined }),
  })
  const focused = useQuery({ queryKey: ['insight', insightId], queryFn: () => api.get<InsightOut>(`/api/insights/${insightId}`), enabled: Boolean(insightId) })
  const run = useMutation({
    mutationFn: () => api.post<{ created: number; updated: number; removed: number; total: number }>('/api/insights/refresh'),
    onSuccess: (result) => {
      for (const key of ['insights', 'home', 'notifications']) void queryClient.invalidateQueries({ queryKey: [key] })
      toast.ok('Detectors finished', `${result.created} new, ${result.updated} updated, ${result.removed} no longer apply. ${result.total} in total.`)
    },
    onError: (e) => toast.error('Could not run the detectors', errorMessage(e)),
  })

  const counts = list.data?.counts ?? {}
  const others = (list.data?.items ?? []).filter((i) => i.id !== insightId)

  return (
    <Page>
      <PageHeader
        title="Insights"
        description="Detectors run over the actual records: conflicting terms, stale projects, superseded documents still cited, the same issue in several departments, decisions without an owner, expiring contracts and overdue actions. Every insight lists the records it is based on."
        actions={
          <Button icon={<RefreshCw className={cn('h-4 w-4', run.isPending && 'animate-spin')} />} disabled={run.isPending} onClick={() => run.mutate()}>
            Run detectors now
          </Button>
        }
      />

      {insightId && (
        <div className="mb-6">
          {focused.isPending && <LoadingCards count={1} className="!grid-cols-1" height="h-48" />}
          {focused.isError && <ErrorState error={focused.error} what="This insight" backTo="/insights" backLabel="All insights" compact />}
          {focused.data && (
            <>
              <ul>
                <InsightCard insight={focused.data} focused />
              </ul>
              <Link to="/insights" className="mt-3 inline-block text-[13px] text-blue hover:underline">
                Show all insights
              </Link>
            </>
          )}
        </div>
      )}

      <Tabs
        label="Insight status"
        value={status}
        onChange={(next) => setUrl({ status: next === 'open' ? null : next })}
        className="mb-4"
        items={[
          { value: 'open', label: 'Open', count: counts.open },
          { value: 'investigating', label: 'Investigating', count: counts.investigating },
          { value: 'dismissed', label: 'Dismissed', count: counts.dismissed },
        ]}
      />

      {list.data && list.data.types.length > 0 && (
        <div className="mb-5 flex flex-wrap items-center gap-1.5" role="group" aria-label="Insight type">
          <FilterChip active={!type} onClick={() => setUrl({ type: null })}>
            All types
          </FilterChip>
          {list.data.types.map((t) => (
            <FilterChip key={t.type} active={type === t.type} count={t.count} onClick={() => setUrl({ type: type === t.type ? null : t.type })}>
              {t.label}
            </FilterChip>
          ))}
        </div>
      )}

      {list.isPending && <LoadingCards count={3} className="!grid-cols-1" height="h-52" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (others.length === 0 ? (
          <EmptyState
            icon={<Lightbulb className="h-5 w-5" />}
            title={status === 'open' ? (insightId ? 'No other open insights' : 'No open insights') : status === 'dismissed' ? 'Nothing dismissed' : 'Nothing under investigation'}
            body={status === 'open' ? 'The detectors found nothing in the records you can see. They run again after every upload, or when you run them now.' : 'Insights you dismiss or investigate are listed here.'}
          />
        ) : (
          <ul className="space-y-3" data-testid="insight-list">
            {others.map((insight) => (
              <InsightCard key={insight.id} insight={insight} />
            ))}
          </ul>
        ))}
    </Page>
  )
}
