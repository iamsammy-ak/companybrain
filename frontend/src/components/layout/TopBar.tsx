import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, Building2, Check, ChevronsUpDown, LogOut, Plus, Search, UserRoundCog } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { DemoUser, NotificationList, SearchResults } from '../../api/types'
import { cn, readableDates, relativeTime } from '../../lib/format'
import { useDebounced } from '../../lib/hooks'
import { recordUrl } from '../../lib/records'
import { useSession } from '../../state/session'
import { Dialog, Menu, MenuItem, useToast } from '../ui/overlay'
import { Avatar, Badge, Button, Field, Input, Spinner } from '../ui/primitives'
import { FormError } from '../ui/states'

/* ------------------------------------------------------ Company selector */

export function CompanySelector() {
  const { me, switchCompany, createCompany } = useSession()
  const toast = useToast()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')

  const switchTo = useMutation({
    mutationFn: (id: string) => switchCompany(id),
    onSuccess: () => navigate('/'),
    onError: (e) => toast.error('Could not switch company', errorMessage(e)),
  })
  const create = useMutation({
    mutationFn: async (companyName: string) => {
      const company = await createCompany(companyName)
      await switchCompany(company.id)
      return company
    },
    onSuccess: (company) => {
      setCreating(false)
      setName('')
      toast.ok(`${company.name} created`, 'The workspace is empty. You are its Administrator.')
      navigate('/')
    },
  })

  return (
    <>
      <Menu
        label="Company"
        align="left"
        className="w-[min(320px,calc(100vw-1.5rem))]"
        trigger={(props) => (
          <button
            type="button"
            {...props}
            className="flex h-9 min-w-0 max-w-[40vw] shrink items-center gap-2 rounded-lg border border-line-strong bg-panel px-2.5 text-sm text-fg transition-colors hover:border-fg-3/50 sm:max-w-[240px]"
            aria-label={`Company: ${me.company.name}`}
          >
            <Building2 className="h-4 w-4 shrink-0 text-violet" aria-hidden />
            <span className="hidden min-w-0 truncate font-medium xs:block">{me.company.name}</span>
            <ChevronsUpDown className="h-3.5 w-3.5 shrink-0 text-fg-3" aria-hidden />
          </button>
        )}
      >
        {(close) => (
          <>
            <p className="px-2.5 pb-1 pt-1.5 text-xs text-fg-3">Companies</p>
            {me.companies.map((company) => {
              const active = company.id === me.company.id
              return (
                <MenuItem
                  key={company.id}
                  onClick={() => {
                    close()
                    if (!active) switchTo.mutate(company.id)
                  }}
                  icon={<span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-raised text-xs font-semibold text-fg-2">{company.name.slice(0, 2).toUpperCase()}</span>}
                  hint={active ? <Check className="h-4 w-4 text-violet" aria-label="Current company" /> : undefined}
                >
                  <span className="block truncate text-fg">{company.name}</span>
                  <span className="block truncate text-xs text-fg-3">{company.is_demo ? 'Fictional demo company' : 'Workspace'}</span>
                </MenuItem>
              )
            })}
            <div className="my-1.5 border-t border-line" />
            <MenuItem
              icon={<Plus className="h-4 w-4" aria-hidden />}
              onClick={() => {
                close()
                create.reset()
                setCreating(true)
              }}
            >
              New company
            </MenuItem>
          </>
        )}
      </Menu>

      {creating && (
        <Dialog
          title="New company"
          description="Creates an empty workspace with no documents or records. You become its Administrator and can switch back at any time."
          size="sm"
          onClose={() => setCreating(false)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <Button variant="primary" form="new-company" type="submit" loading={create.isPending} disabled={!name.trim()}>
                Create company
              </Button>
            </>
          }
        >
          <form
            id="new-company"
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault()
              if (name.trim()) create.mutate(name.trim())
            }}
          >
            <Field label="Company name">{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} data-autofocus autoComplete="off" />}</Field>
            <FormError error={create.error} />
          </form>
        </Dialog>
      )}
    </>
  )
}

/* --------------------------------------------------------- Global search */

interface FlatHit {
  key: string
  title: string
  subtitle: string
  snippet: string
  url: string
  group: string
}

export function GlobalSearch() {
  const navigate = useNavigate()
  const location = useLocation()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [cursor, setCursor] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const listId = useId()
  const q = useDebounced(text.trim(), 200)

  const results = useQuery({
    queryKey: ['search', q],
    queryFn: ({ signal }) => api.get<SearchResults>('/api/search', { q, per_group: 4 }, signal),
    enabled: q.length >= 2,
    staleTime: 30_000,
  })

  const hits = useMemo<FlatHit[]>(() => {
    const out: FlatHit[] = []
    for (const group of results.data?.groups ?? []) {
      for (const item of group.items) {
        const url = item.url ?? recordUrl(item.type, item.id)
        if (url) out.push({ key: `${item.type}:${item.id}`, title: item.title, subtitle: item.subtitle, snippet: item.snippet, url, group: group.label })
      }
    }
    return out
  }, [results.data])

  useEffect(() => setCursor(-1), [q])
  useEffect(() => setOpen(false), [location.pathname, location.search])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)
      if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !typing)) {
        e.preventDefault()
        inputRef.current?.focus()
        inputRef.current?.select()
      }
    }
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onDown)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onDown)
    }
  }, [])

  const go = (url: string) => {
    setOpen(false)
    setText('')
    inputRef.current?.blur()
    navigate(url)
  }
  const seeAll = () => go(`/explorer?q=${encodeURIComponent(text.trim())}`)

  const showPanel = open && text.trim().length >= 2
  let lastGroup = ''

  return (
    <div ref={wrapRef} className="relative min-w-0 flex-1 md:mx-auto md:max-w-xl">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-3" aria-hidden />
      <input
        ref={inputRef}
        type="search"
        role="combobox"
        aria-expanded={showPanel}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-label="Search documents, people, projects and decisions"
        placeholder="Search company knowledge"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setCursor((c) => Math.min(hits.length - 1, c + 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setCursor((c) => Math.max(-1, c - 1))
          } else if (e.key === 'Enter' && text.trim()) {
            e.preventDefault()
            if (cursor >= 0 && hits[cursor]) go(hits[cursor].url)
            else seeAll()
          } else if (e.key === 'Escape') {
            setOpen(false)
            inputRef.current?.blur()
          }
        }}
        className="h-9 w-full rounded-lg border border-line-strong bg-panel pl-9 pr-3 text-sm text-fg transition-colors [appearance:textfield] hover:border-fg-3/50 focus:border-violet focus:outline-none focus:ring-2 focus:ring-violet/25 md:pr-14 [&::-webkit-search-cancel-button]:hidden"
      />
      <kbd className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 rounded border border-line-strong bg-raised px-1.5 py-0.5 font-sans text-2xs text-fg-3 md:block">Ctrl K</kbd>

      {showPanel && (
        <div id={listId} role="listbox" aria-label="Search results" className="fixed inset-x-2 top-[60px] z-40 max-h-[70vh] animate-pop-in sm:absolute sm:inset-x-0 sm:top-full sm:mt-2 sm:min-w-[280px] overflow-y-auto rounded-xl border border-line-strong bg-panel p-1.5 shadow-pop">
          {results.isFetching && hits.length === 0 && (
            <div className="flex items-center gap-2 px-3 py-4 text-[13px] text-fg-3">
              <Spinner /> Searching
            </div>
          )}
          {results.isError && <p className="px-3 py-4 text-[13px] text-danger">{errorMessage(results.error)}</p>}
          {results.isSuccess && hits.length === 0 && <p className="px-3 py-4 text-[13px] text-fg-3">Nothing you have access to matches "{q}".</p>}
          {hits.map((hit, index) => {
            const header = hit.group !== lastGroup ? hit.group : null
            lastGroup = hit.group
            return (
              <div key={hit.key}>
                {header && <p className="px-2.5 pb-1 pt-2 text-xs font-medium text-fg-3">{header}</p>}
                <button
                  type="button"
                  role="option"
                  aria-selected={index === cursor}
                  onMouseEnter={() => setCursor(index)}
                  onClick={() => go(hit.url)}
                  className={cn('block w-full rounded-lg px-2.5 py-2 text-left', index === cursor ? 'bg-raised' : 'hover:bg-raised/60')}
                >
                  <span className="flex flex-col gap-x-3 sm:flex-row sm:items-baseline sm:justify-between">
                    <span className="min-w-0 truncate text-sm font-medium text-fg">{hit.title}</span>
                    <span className="shrink-0 text-xs text-fg-3">{hit.subtitle ? readableDates(hit.subtitle) : null}</span>
                  </span>
                  {hit.snippet && <span className="mt-0.5 line-clamp-1 text-[13px] text-fg-3">{hit.snippet}</span>}
                </button>
              </div>
            )
          })}
          {hits.length > 0 && (
            <button type="button" onClick={seeAll} className="mt-1 flex w-full items-center justify-between rounded-lg border-t border-line px-2.5 py-2.5 text-left text-[13px] text-blue hover:bg-raised/60">
              See all {results.data?.total ?? hits.length} results in Knowledge Explorer
              <kbd className="rounded border border-line-strong bg-raised px-1.5 py-0.5 font-sans text-2xs text-fg-3">Enter</kbd>
            </button>
          )}
        </div>
      )}
    </div>
  )
}

/* --------------------------------------------------------- Notifications */

export function NotificationsMenu() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const list = useQuery({
    queryKey: ['notifications'],
    queryFn: () => api.get<NotificationList>('/api/notifications', { limit: 30 }),
    refetchInterval: 30_000,
    staleTime: 10_000,
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const readOne = useMutation({ mutationFn: (id: string) => api.post(`/api/notifications/${id}/read`), onSuccess: refresh })
  const readAll = useMutation({ mutationFn: () => api.post('/api/notifications/read-all'), onSuccess: refresh })
  const unread = list.data?.unread ?? 0

  return (
    <Menu
      label="Notifications"
      className="w-[min(380px,calc(100vw-1.5rem))] !p-0"
      trigger={(props) => (
        <button
          type="button"
          {...props}
          aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
          className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-fg-2 transition-colors hover:bg-raised hover:text-fg"
        >
          <Bell className="h-[18px] w-[18px]" aria-hidden />
          {unread > 0 && (
            <span className="tabular absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-violet-solid px-1 text-[10px] font-semibold leading-none text-white" data-testid="unread-count">
              {unread > 99 ? '99+' : unread}
            </span>
          )}
        </button>
      )}
    >
      {(close) => (
        <div>
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
            <p className="text-sm font-semibold text-fg">Notifications</p>
            <Button size="sm" variant="ghost" disabled={unread === 0} loading={readAll.isPending} onClick={() => readAll.mutate()}>
              Mark all read
            </Button>
          </div>
          <div className="max-h-[60vh] overflow-y-auto p-1.5">
            {list.isPending && (
              <div className="flex items-center gap-2 px-3 py-6 text-[13px] text-fg-3">
                <Spinner /> Loading
              </div>
            )}
            {list.isError && <p className="px-3 py-6 text-[13px] text-danger">{errorMessage(list.error)}</p>}
            {list.data && list.data.items.length === 0 && <p className="px-3 py-8 text-center text-[13px] text-fg-3">No notifications yet. Finished uploads and new insights appear here.</p>}
            {list.data?.items.map((n) => (
              <button
                key={n.id}
                type="button"
                role="menuitem"
                onClick={() => {
                  if (!n.read) readOne.mutate(n.id)
                  close()
                  if (n.link) navigate(n.link)
                }}
                className="flex w-full gap-3 rounded-lg px-2.5 py-2.5 text-left hover:bg-raised"
              >
                <span className={cn('mt-1.5 h-2 w-2 shrink-0 rounded-full', n.read ? 'bg-transparent' : 'bg-violet')} aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className={cn('block text-[13px] leading-snug', n.read ? 'text-fg-2' : 'font-medium text-fg')}>{n.title}</span>
                  {n.body && <span className="mt-0.5 line-clamp-2 block text-xs leading-relaxed text-fg-3">{n.body}</span>}
                  <span className="mt-1 block text-2xs text-fg-3">{relativeTime(n.created_at)}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </Menu>
  )
}

/* ------------------------------------------------------------- User menu */

export function UserMenu() {
  const { me, signIn, signOut } = useSession()
  const toast = useToast()
  const users = useQuery({ queryKey: ['auth', 'users'], queryFn: () => api.get<DemoUser[]>('/api/auth/users'), staleTime: 5 * 60_000 })
  const switchUser = useMutation({
    mutationFn: (user: DemoUser) => signIn(user.id),
    onSuccess: (_, user) => toast.info(`Signed in as ${user.name}`, `${user.role_label}, ${user.department}. The app now shows only what this role may see.`),
    onError: (e) => toast.error('Could not switch user', errorMessage(e)),
  })
  const leave = useMutation({ mutationFn: signOut, onError: (e) => toast.error('Could not sign out', errorMessage(e)) })

  return (
    <Menu
      label="Account"
      className="w-[min(340px,calc(100vw-1.5rem))]"
      trigger={(props) => (
        <button type="button" {...props} className="flex h-9 shrink-0 items-center gap-2 rounded-lg pl-1 pr-1 text-left transition-colors hover:bg-raised sm:pr-2" aria-label={`Account: ${me.user.name}, ${me.user.role_label}`}>
          <Avatar name={me.user.name} size={28} />
          <span className="hidden min-w-0 leading-tight md:block">
            <span className="block max-w-[150px] truncate text-[13px] font-medium text-fg">{me.user.name}</span>
            <span className="block max-w-[150px] truncate text-2xs text-fg-3">{me.user.role_label}</span>
          </span>
        </button>
      )}
    >
      {(close) => (
        <>
          <div className="flex items-start gap-3 px-2.5 py-2.5">
            <Avatar name={me.user.name} size={36} />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-fg">{me.user.name}</p>
              <p className="truncate text-xs text-fg-3">{me.user.title}</p>
              <p className="truncate text-xs text-fg-3">{me.user.email}</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                <Badge tone="violet">{me.user.role_label}</Badge>
                <Badge>{me.user.department}</Badge>
                {me.user.is_executive && <Badge tone="blue">Executive</Badge>}
              </div>
            </div>
          </div>
          <div className="my-1.5 border-t border-line" />
          <p className="flex items-center gap-1.5 px-2.5 pb-1 pt-1 text-xs font-medium text-fg-3">
            <UserRoundCog className="h-3.5 w-3.5" aria-hidden />
            Switch user
          </p>
          {users.isPending && (
            <div className="flex items-center gap-2 px-3 py-3 text-[13px] text-fg-3">
              <Spinner /> Loading demo users
            </div>
          )}
          {users.isError && <p className="px-3 py-3 text-[13px] text-danger">{errorMessage(users.error)}</p>}
          {users.data?.map((user) => {
            const current = user.id === me.user.id
            return (
              <MenuItem
                key={user.id}
                disabled={switchUser.isPending}
                onClick={() => {
                  close()
                  if (!current) switchUser.mutate(user)
                }}
                icon={<Avatar name={user.name} size={26} />}
                hint={current ? <Check className="h-4 w-4 text-violet" aria-label="Signed in" /> : undefined}
              >
                <span className="block truncate text-fg">{user.name}</span>
                <span className="block truncate text-xs text-fg-3">
                  {user.role_label}, {user.department}
                </span>
              </MenuItem>
            )
          })}
          <div className="my-1.5 border-t border-line" />
          <MenuItem
            icon={<LogOut className="h-4 w-4" aria-hidden />}
            onClick={() => {
              close()
              leave.mutate()
            }}
          >
            Sign out
          </MenuItem>
        </>
      )}
    </Menu>
  )
}
