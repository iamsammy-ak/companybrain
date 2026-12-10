import { BookMarked, Cable, Compass, FileText, FolderKanban, Gavel, LayoutDashboard, Lightbulb, MessagesSquare, Settings2, Users, Waypoints, type LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  /** Paths that also count as this destination (detail routes living elsewhere). */
  also?: string[]
  adminOnly?: boolean
}

/** The twelve destinations, in the order of the product brief. */
export const NAV: NavItem[] = [
  { to: '/', label: 'Intelligence Home', icon: LayoutDashboard },
  { to: '/ask', label: 'Ask CompanyBrain', icon: MessagesSquare },
  { to: '/explorer', label: 'Knowledge Explorer', icon: Compass },
  { to: '/graph', label: 'Knowledge Graph', icon: Waypoints },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/memory', label: 'Company Memory', icon: BookMarked },
  { to: '/people', label: 'People & Teams', icon: Users },
  { to: '/projects', label: 'Projects', icon: FolderKanban },
  { to: '/decisions', label: 'Decisions & Meetings', icon: Gavel, also: ['/meetings'] },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/sources', label: 'Data Sources', icon: Cable },
  { to: '/admin', label: 'Administration', icon: Settings2, adminOnly: true },
]

export function isActive(item: NavItem, pathname: string): boolean {
  if (item.to === '/') return pathname === '/'
  const roots = [item.to, ...(item.also ?? [])]
  return roots.some((root) => pathname === root || pathname.startsWith(`${root}/`))
}
