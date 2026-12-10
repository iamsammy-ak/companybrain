import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { AlarmClockOff, FileText, FolderKanban, Gavel, Search, Users } from 'lucide-react'
import { api } from '../../api/client'
import type { MetaOptions, ProjectList, ProjectOut } from '../../api/types'
import { HealthBadge, StatusBadge } from '../../components/badges'
import { Badge, Card, Input, Select } from '../../components/ui/primitives'
import { EmptyState, ErrorState, LoadingCards, Page, PageHeader } from '../../components/ui/states'
import { formatDate, formatEur } from '../../lib/format'
import { useDebounced, useDocumentTitle, useUrlState } from '../../lib/hooks'

function ProjectCard({ project }: { project: ProjectOut }) {
  return (
    <Card as="li" className="transition-colors hover:border-line-strong">
      <Link to={`/projects/${project.id}`} className="flex h-full flex-col p-4" data-testid="project-card">
        <span className="flex flex-wrap items-center gap-1.5">
          <HealthBadge health={project.health} label={project.health_label} />
          <StatusBadge status={project.status} label={project.status_label} />
          <Badge>{project.department}</Badge>
        </span>
        <span className="mt-2.5 text-[15px] font-semibold leading-snug text-fg">{project.name}</span>
        <span className="mt-1.5 line-clamp-3 text-[13px] leading-relaxed text-fg-3">{project.summary}</span>
        <span className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
          <span className="text-fg-3">
            Lead <span className="text-fg-2">{project.lead?.name ?? 'None'}</span>
          </span>
          <span className="text-fg-3">
            Sponsor <span className="text-fg-2">{project.sponsor?.name ?? 'None'}</span>
          </span>
          <span className="text-fg-3">
            Budget <span className="tabular text-fg-2">{formatEur(project.budget_eur)}</span>
          </span>
          <span className="text-fg-3">
            Target <span className="tabular text-fg-2">{project.target_date ? formatDate(project.target_date) : 'None'}</span>
          </span>
        </span>
        <span className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-3 text-xs text-fg-3 [margin-top:0.875rem]">
          <span className="inline-flex items-center gap-1">
            <FileText className="h-3 w-3" aria-hidden />
            {project.counts.documents ?? 0}
          </span>
          <span className="inline-flex items-center gap-1">
            <Users className="h-3 w-3" aria-hidden />
            {project.counts.meetings ?? 0}
          </span>
          <span className="inline-flex items-center gap-1">
            <Gavel className="h-3 w-3" aria-hidden />
            {project.counts.decisions ?? 0}
          </span>
          <span className={project.stale ? 'ml-auto inline-flex items-center gap-1 font-medium text-warn' : 'ml-auto'}>
            {project.stale && <AlarmClockOff className="h-3 w-3" aria-hidden />}
            {project.last_update ? `Last update ${formatDate(project.last_update)}` : 'No update recorded'}
            {project.stale && typeof project.days_since_update === 'number' ? ` (${project.days_since_update} days ago)` : ''}
          </span>
        </span>
      </Link>
    </Card>
  )
}

export function ProjectsPage() {
  useDocumentTitle('Projects')
  const [params, setUrl] = useUrlState()
  const [text, setText] = useState(params.get('q') ?? '')
  const q = useDebounced(text.trim(), 250)
  useEffect(() => {
    if ((params.get('q') ?? '') !== q) setUrl({ q })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])
  const department = params.get('department') ?? ''
  const status = params.get('status') ?? ''
  const meta = useQuery({ queryKey: ['meta'], queryFn: () => api.get<MetaOptions>('/api/meta/options'), staleTime: 10 * 60_000 })
  const list = useQuery({
    queryKey: ['projects', { q: params.get('q') ?? '', department, status }],
    queryFn: () => api.get<ProjectList>('/api/projects', { q: params.get('q'), department, status }),
    placeholderData: keepPreviousData,
  })
  const all = useQuery({ queryKey: ['projects', 'all'], queryFn: () => api.get<ProjectList>('/api/projects'), staleTime: 5 * 60_000 })
  const statuses = [...new Map((all.data?.items ?? []).map((p) => [p.status, p.status_label])).entries()]
  const filtered = Boolean(params.get('q') || department || status)

  return (
    <Page>
      <PageHeader title="Projects" description="Each project with its lead, sponsor, state, and the documents, meetings and decisions linked to it in the knowledge base." />
      <div className="mb-5 flex flex-wrap gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <Input aria-label="Search projects" placeholder="Search projects" className="pl-9" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        <Select aria-label="Department" className="!w-auto min-w-[170px]" value={department} onChange={(e) => setUrl({ department: e.target.value })}>
          <option value="">All departments</option>
          {meta.data?.departments.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </Select>
        <Select aria-label="Status" className="!w-auto min-w-[150px]" value={status} onChange={(e) => setUrl({ status: e.target.value })}>
          <option value="">All statuses</option>
          {statuses.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </div>

      {list.isPending && <LoadingCards count={6} height="h-56" />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} />}
      {list.data &&
        (list.data.items.length === 0 ? (
          <EmptyState icon={<FolderKanban className="h-5 w-5" />} title={filtered ? 'No projects match' : 'No projects yet'} body={filtered ? 'Change the search or the filters.' : 'Projects arrive through a CSV import in Data Sources or from the records of the company.'} />
        ) : (
          <>
            <p className="tabular mb-2.5 text-[13px] text-fg-3" role="status" data-testid="projects-total">
              {list.data.total} {list.data.total === 1 ? 'project' : 'projects'}, {list.data.active} active
            </p>
            <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {list.data.items.map((p) => (
                <ProjectCard key={p.id} project={p} />
              ))}
            </ul>
          </>
        ))}
    </Page>
  )
}
