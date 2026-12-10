import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { NAV } from './components/layout/nav'
import { employee, home, insights, me } from './test/fixtures'
import { apiError, stubFetch } from './test/utils'

afterEach(() => vi.unstubAllGlobals())

const USERS = [
  { id: 'emp_marco_bellini', name: 'Marco Bellini', email: 'marco.bellini@novatech.example', title: 'IT Systems Administrator', department: 'Operations', role: 'administrator', role_label: 'Administrator', is_executive: false, description: '' },
  { id: 'emp_tom_becker', name: 'Tom Becker', email: 'tom.becker@novatech.example', title: 'Software Engineer', department: 'Engineering', role: 'employee', role_label: 'Employee', is_executive: false, description: '' },
]

const shell = {
  'GET /api/home': home,
  'GET /api/insights': insights,
  'GET /api/notifications': { items: [{ id: 'ntf_1', kind: 'insight_new', title: 'New insight: contract expires in 40 days', body: 'The contract ends on 5 January 2027.', link: '/insights/ins_1', created_at: '2026-11-26T18:12:33Z', read: false }], unread: 1 },
  'GET /api/auth/users': USERS,
}

function start(routes: Record<string, unknown>, route = '/') {
  const api = stubFetch(routes)
  render(
    <MemoryRouter initialEntries={[route]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <App />
    </MemoryRouter>,
  )
  return api
}

describe('App shell', () => {
  it('shows the demo sign-in when there is no session, then the app after signing in', async () => {
    let signedIn = false
    const api = start({
      ...shell,
      'GET /api/auth/me': () => (signedIn ? employee : apiError(401, 'unauthenticated', 'Sign in first.')),
      'POST /api/auth/login': () => {
        signedIn = true
        return employee
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Tom Becker/ }))
    expect(api.made('POST /api/auth/login')[0].body).toEqual({ user_id: 'emp_tom_becker' })
    expect(await screen.findByRole('navigation', { name: 'Main' })).toBeInTheDocument()
    expect(await screen.findByTestId('counter-indexed_documents')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Account: Tom Becker, Employee' })).toBeInTheDocument()
  })

  it('has the twelve destinations in the order of the brief', async () => {
    start({ ...shell, 'GET /api/auth/me': me })
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    const labels = within(nav)
      .getAllByRole('link')
      .map((a) => a.textContent?.replace(/\d+$/, '').trim())
    expect(labels).toEqual(['Intelligence Home', 'Ask CompanyBrain', 'Knowledge Explorer', 'Knowledge Graph', 'Documents', 'Company Memory', 'People & Teams', 'Projects', 'Decisions & Meetings', 'Insights', 'Data Sources', 'Administration'])
    expect(NAV).toHaveLength(12)
    // The engine card repeats the backend's own labels.
    expect(screen.getByTestId('engine-card')).toHaveTextContent('Deterministic engine: no language model connected')
    expect(screen.getByTestId('engine-card')).toHaveTextContent('Keyword retrieval (BM25 + metadata + knowledge-graph expansion)')
  })

  it('shows unread notifications and the company selector with "New company"', async () => {
    start({ ...shell, 'GET /api/auth/me': me })
    expect(await screen.findByTestId('unread-count')).toHaveTextContent('1')
    await userEvent.click(screen.getByRole('button', { name: 'Company: NovaTech Solutions' }))
    expect(screen.getByRole('menuitem', { name: 'New company' })).toBeInTheDocument()
    expect(screen.getByText('Fictional demo company')).toBeInTheDocument()
  })

  it('switches user from the account menu', async () => {
    let current = me
    const api = start({
      ...shell,
      'GET /api/auth/me': () => current,
      'POST /api/auth/login': () => {
        current = employee
        return employee
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Account: Marco Bellini, Administrator' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: /Tom Becker/ }))
    await waitFor(() => expect(api.made('POST /api/auth/login')).toHaveLength(1))
    expect(await screen.findByRole('button', { name: 'Account: Tom Becker, Employee' })).toBeInTheDocument()
    expect(await screen.findByText(/The app now shows only what this role may see/)).toBeInTheDocument()
  })

  it('returns to sign-in when the session expires', async () => {
    start({ ...shell, 'GET /api/auth/me': me, 'GET /api/home': () => apiError(401, 'unauthenticated', 'Sign in first.') })
    expect(await screen.findByRole('heading', { name: 'Sign in to the demo' })).toBeInTheDocument()
  })

  it('answers an unknown address with a not-found page inside the shell', async () => {
    start({ ...shell, 'GET /api/auth/me': me }, '/no-such-page')
    expect(await screen.findByRole('heading', { name: 'Not found or not available to you' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument()
  })
})
