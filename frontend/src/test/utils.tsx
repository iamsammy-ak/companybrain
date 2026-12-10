import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { vi } from 'vitest'
import type { Me } from '../api/types'
import { ToastProvider } from '../components/ui/overlay'
import { StaticSession } from '../state/session'
import { me as defaultMe } from './fixtures'

export interface Call {
  method: string
  path: string
  query: URLSearchParams
  body: unknown
}

type Handler = unknown | ((call: Call) => unknown)

/** A JSON error in the backend's shape, for route tables. */
export function apiError(status: number, code: string, message: string): Response {
  return new Response(JSON.stringify({ error: { code, message } }), { status, headers: { 'content-type': 'application/json' } })
}

/**
 * Replace `fetch` with a table of "METHOD /path" handlers. A handler is a JSON value, a Response, or a
 * function of the call. Anything not in the table answers 404 in the backend's error shape.
 */
export function stubFetch(routes: Record<string, Handler>) {
  const calls: Call[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === 'string' ? input : input.toString(), 'http://127.0.0.1')
    const method = (init?.method ?? 'GET').toUpperCase()
    let body: unknown = init?.body
    if (typeof body === 'string') {
      try {
        body = JSON.parse(body)
      } catch {
        // keep the raw text
      }
    }
    const call: Call = { method, path: url.pathname, query: url.searchParams, body }
    calls.push(call)
    const key = `${method} ${url.pathname}`
    if (!(key in routes)) return apiError(404, 'not_found', `No stub for ${key}`)
    const handler = routes[key]
    const result = typeof handler === 'function' ? (handler as (c: Call) => unknown)(call) : handler
    if (result instanceof Response) return result
    return new Response(JSON.stringify(result), { status: 200, headers: { 'content-type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    calls,
    /** Calls made to one "METHOD /path". */
    made: (key: string) => calls.filter((c) => `${c.method} ${c.path}` === key),
  }
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>
}

interface RenderOptions {
  route?: string
  /** Route pattern the element is mounted at (defaults to a catch-all). */
  path?: string
  me?: Me
}

/** Render a page inside the providers it needs: query client, router, toasts and a fixed session. */
export function renderPage(element: ReactElement, { route = '/', path = '*', me = defaultMe }: RenderOptions = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } })
  const session = {
    me,
    signIn: vi.fn(async () => {}),
    signOut: vi.fn(async () => {}),
    switchCompany: vi.fn(async () => {}),
    createCompany: vi.fn(async (name: string) => ({ id: 'cmp_new', name, description: '', is_demo: false, role: 'administrator', active: false })),
    refreshMe: vi.fn(async () => {}),
  }
  const view = render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <StaticSession value={session}>
          <MemoryRouter initialEntries={[route]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <Routes>
              <Route path={path} element={element} />
              {path !== '*' && <Route path="*" element={<p>Other page</p>} />}
            </Routes>
            <LocationProbe />
          </MemoryRouter>
        </StaticSession>
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { ...view, session, queryClient }
}
