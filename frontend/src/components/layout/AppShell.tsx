import { useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Cpu, Lock, Menu as MenuIcon, X } from 'lucide-react'
import { api } from '../../api/client'
import type { InsightList } from '../../api/types'
import { cn } from '../../lib/format'
import { useSession } from '../../state/session'
import { Wordmark } from '../Wordmark'
import { IconButton } from '../ui/primitives'
import { NAV, isActive } from './nav'
import { CompanySelector, GlobalSearch, NotificationsMenu, UserMenu } from './TopBar'

function EngineCard() {
  const { me } = useSession()
  const engine = me.engine
  return (
    <div className="rounded-xl border border-line bg-sunken/60 p-3" data-testid="engine-card">
      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-fg-2">
        <Cpu className="h-3.5 w-3.5 text-violet" aria-hidden />
        Engine
      </div>
      <p className="text-xs leading-relaxed text-fg-3">{engine.model.label}</p>
      <p className="mt-1 text-xs leading-relaxed text-fg-3">{engine.retrieval_label}</p>
    </div>
  )
}

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const { me } = useSession()
  const { pathname } = useLocation()
  const insights = useQuery({ queryKey: ['insights', 'badge'], queryFn: () => api.get<InsightList>('/api/insights'), staleTime: 60_000 })
  const openInsights = insights.data?.counts?.open

  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 py-2">
      <ul className="space-y-0.5">
        {NAV.map((item) => {
          const active = isActive(item, pathname)
          const locked = item.adminOnly && !me.permissions.is_admin
          const Icon = item.icon
          return (
            <li key={item.to}>
              <NavLink
                to={item.to}
                onClick={onNavigate}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'group relative flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13.5px] font-medium transition-colors',
                  active ? 'bg-raised text-fg' : 'text-fg-2 hover:bg-raised/60 hover:text-fg',
                )}
              >
                {active && <span className="brand-gradient absolute -left-3 top-2 h-5 w-[3px] rounded-r-full" aria-hidden />}
                <Icon className={cn('h-4 w-4 shrink-0', active ? 'text-violet' : 'text-fg-3 group-hover:text-fg-2')} aria-hidden />
                <span className="min-w-0 flex-1 truncate">{item.label}</span>
                {item.to === '/insights' && typeof openInsights === 'number' && openInsights > 0 && (
                  <span className="tabular rounded-md bg-violet/15 px-1.5 py-0.5 text-2xs font-semibold text-violet" aria-label={`${openInsights} open insights`}>
                    {openInsights}
                  </span>
                )}
                {locked && <Lock className="h-3 w-3 text-fg-3" aria-label="Administrators only" />}
              </NavLink>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

function Sidebar({ onNavigate, onClose }: { onNavigate?: () => void; onClose?: () => void }) {
  return (
    <div className="flex h-full flex-col bg-panel">
      <div className="flex h-14 shrink-0 items-center justify-between px-4">
        <Link to="/" onClick={onNavigate} className="rounded-lg" aria-label="CompanyBrain home">
          <Wordmark size={28} />
        </Link>
        {onClose && (
          <IconButton label="Close menu" size="sm" onClick={onClose}>
            <X className="h-4 w-4" />
          </IconButton>
        )}
      </div>
      <SidebarNav onNavigate={onNavigate} />
      <div className="shrink-0 p-3">
        <EngineCard />
      </div>
    </div>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const [drawer, setDrawer] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => setDrawer(false), [pathname])
  useEffect(() => {
    if (!drawer) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setDrawer(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [drawer])

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[80] focus:rounded-lg focus:bg-violet-solid focus:px-3 focus:py-2 focus:text-sm focus:text-white">
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 border-r border-line lg:block">
        <Sidebar />
      </aside>

      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-sunken/75 backdrop-blur-[2px]" onClick={() => setDrawer(false)} aria-hidden />
          <div role="dialog" aria-modal="true" aria-label="Navigation" className="absolute inset-y-0 left-0 w-[280px] max-w-[86vw] animate-slide-in-left border-r border-line-strong shadow-pop">
            <Sidebar onNavigate={() => setDrawer(false)} onClose={() => setDrawer(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-line bg-bg/85 px-3 backdrop-blur-md sm:gap-3 sm:px-4 lg:px-6">
          <IconButton label="Open menu" className="lg:hidden" onClick={() => setDrawer(true)} aria-expanded={drawer}>
            <MenuIcon className="h-5 w-5" />
          </IconButton>
          <CompanySelector />
          <GlobalSearch />
          <NotificationsMenu />
          <UserMenu />
        </header>
        <main id="main" className="min-w-0 flex-1" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  )
}
