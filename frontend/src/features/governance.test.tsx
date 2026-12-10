// Flow tests for Data Sources, Administration and the demo sign-in.
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ApiToken, ConnectResult, DemoUser, SyncResult } from '../api/types'
import { employee, engine, job, meta, modelSettings, source, sources, tokenCreated } from '../test/fixtures'
import { apiError, renderPage, stubFetch } from '../test/utils'
import { AdminPage } from './admin/AdminPage'
import { SignIn } from './auth/SignIn'
import { SourcesPage } from './sources/SourcesPage'

afterEach(() => vi.unstubAllGlobals())

describe('Data Sources', () => {
  it('shows every source in its true state, with the counts per state', async () => {
    stubFetch({ 'GET /api/data-sources': sources })
    renderPage(<SourcesPage />, { route: '/sources' })
    const cards = await screen.findAllByTestId('source-card')
    const states = Object.fromEntries(cards.map((c) => [c.getAttribute('data-source'), c.getAttribute('data-status')]))
    expect(states).toEqual({ sharepoint: 'not_connected', slack: 'simulated', rest_api: 'connected', csv: 'built_in' })
    for (const card of cards) {
      const status = card.getAttribute('data-status')
      expect(within(card).getByTestId('source-status')).toHaveAttribute('data-status', status)
    }
    expect(screen.getByTestId('count-connected')).toHaveTextContent('1')
    expect(screen.getByTestId('count-simulated')).toHaveTextContent('1')
    expect(screen.getByTestId('count-not_connected')).toHaveTextContent('1')
    // Only the simulated card carries the simulator banner.
    expect(screen.getAllByText('Demo simulator: sample content, not a live connection')).toHaveLength(1)
    expect(screen.getAllByText(sources.sync_note).length).toBeGreaterThan(0)
  })

  it('says honestly what a real connection needs and that the attempt did not connect', async () => {
    const stub = source()
    const refused: ConnectResult = { connected: false, status: 'not_connected', message: 'SharePoint cannot be connected in this version: no OAuth application is configured.', missing: stub.requirements, source: stub }
    const api = stubFetch({ 'GET /api/data-sources': sources, 'GET /api/data-sources/sharepoint': stub, 'GET /api/data-sources/sharepoint/runs': [], 'POST /api/data-sources/sharepoint/connect': refused })
    renderPage(<SourcesPage />, { route: '/sources' })
    const card = (await screen.findAllByTestId('source-card')).find((c) => c.getAttribute('data-source') === 'sharepoint') as HTMLElement
    await userEvent.click(within(card).getByRole('button', { name: 'Connect' }))

    const dialog = await screen.findByTestId('source-dialog')
    expect(within(within(dialog).getByTestId('requirements')).getAllByRole('listitem')).toHaveLength(2)
    expect(within(dialog).getByText(/Microsoft Graph delta queries/)).toBeInTheDocument()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Try to connect' }))
    const result = await within(dialog).findByTestId('connect-result')
    expect(api.made('POST /api/data-sources/sharepoint/connect')).toHaveLength(1)
    expect(result).toHaveAttribute('data-connected', 'false')
    expect(result).toHaveTextContent('Not connected')
    expect(result).toHaveTextContent('no OAuth application is configured')
    expect(within(dialog).getByTestId('source-status')).toHaveTextContent('Not connected')
  })

  it('starts the simulator, syncs sample content through the pipeline and keeps it labelled Simulated', async () => {
    const off = source()
    const on = source({ status: 'simulated', status_label: 'Simulated', simulated: true })
    const synced: SyncResult = {
      run: { id: 'run_1', source_key: 'sharepoint', simulated: true, status: 'done', items_found: 2, items_ingested: 2, message: 'Simulated sync: 2 sample items sent to the pipeline.', details: {}, started_at: '2026-11-26T18:00:00Z', finished_at: '2026-11-26T18:00:01Z' },
      documents: [
        { document_id: 'doc_s1', job_id: 'job_s1', title: 'Facilities Handbook' },
        { document_id: 'doc_s2', job_id: 'job_s2', title: 'Travel Guidelines' },
      ],
      source: { ...on, simulated_documents: 2, last_sync_at: '2026-11-26T18:00:01Z' },
    }
    let current = off
    const api = stubFetch({
      'GET /api/data-sources': sources,
      'GET /api/data-sources/sharepoint': () => current,
      'GET /api/data-sources/sharepoint/runs': [],
      'POST /api/data-sources/sharepoint/simulate': () => {
        current = on
        return on
      },
      'POST /api/data-sources/sharepoint/sync': () => {
        current = synced.source
        return synced
      },
      'GET /api/processing/jobs': [job({ document_id: 'doc_s1' }), job({ document_id: 'doc_s2' })],
    })
    renderPage(<SourcesPage />, { route: '/sources' })
    const card = (await screen.findAllByTestId('source-card')).find((c) => c.getAttribute('data-source') === 'sharepoint') as HTMLElement
    await userEvent.click(within(card).getByRole('button', { name: 'Connect' }))
    const dialog = await screen.findByTestId('source-dialog')

    await userEvent.click(within(dialog).getByRole('button', { name: 'Start the simulator' }))
    await waitFor(() => expect(dialog).toHaveAttribute('data-status', 'simulated'))
    expect(within(dialog).getAllByTestId('source-status')[0]).toHaveTextContent('Simulated')
    expect(within(dialog).queryByText('Connected')).not.toBeInTheDocument()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Sync sample content' }))
    const result = await within(dialog).findByTestId('sync-result')
    expect(api.made('POST /api/data-sources/sharepoint/sync')).toHaveLength(1)
    expect(result).toHaveTextContent('Simulated sync: 2 sample items sent to the pipeline.')
    expect(within(result).getByTestId('simulated-badge')).toBeInTheDocument()
    expect(await within(result).findAllByText('Indexed and searchable')).toHaveLength(2)
    expect(within(result).getAllByRole('link', { name: 'Open document' })[0]).toHaveAttribute('href', '/documents/doc_s1')
  })

  it('lets someone without the right read the details but not manage', async () => {
    const readOnly = { ...sources, items: sources.items.map((s) => ({ ...s, can_manage: false })) }
    stubFetch({ 'GET /api/data-sources': readOnly, 'GET /api/data-sources/sharepoint': readOnly.items[0], 'GET /api/data-sources/sharepoint/runs': [] })
    renderPage(<SourcesPage />, { route: '/sources', me: employee })
    const card = (await screen.findAllByTestId('source-card')).find((c) => c.getAttribute('data-source') === 'sharepoint') as HTMLElement
    expect(screen.queryByRole('button', { name: 'Import CSV' })).not.toBeInTheDocument()
    await userEvent.click(within(card).getByRole('button', { name: 'View details' }))
    const dialog = await screen.findByTestId('source-dialog')
    expect(within(dialog).getByRole('note')).toHaveTextContent('Only administrators and department heads')
    expect(within(dialog).queryByRole('button', { name: 'Try to connect' })).not.toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: 'Start the simulator' })).not.toBeInTheDocument()
  })
})

describe('Administration', () => {
  const status = { status: 'ok', version: '0.1.0', engine, pipeline: { mode: 'background worker', queued: 0, running: 0, stages: 11 }, counts: { documents: 31 }, reference_date: '2026-11-26', today: '2026-11-26', demo_notice: 'NovaTech Solutions is fictional demo data.' }

  it('shows a new API token exactly once', async () => {
    let listed: ApiToken[] = []
    const api = stubFetch({
      'GET /api/admin/tokens': () => listed,
      'POST /api/admin/tokens': () => {
        const { token: _token, note: _note, ...row } = tokenCreated
        listed = [row]
        return tokenCreated
      },
    })
    renderPage(<AdminPage />, { route: '/admin?tab=tokens' })
    expect(await screen.findByText('No API tokens yet.')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Token name'), 'Operations platform')
    await userEvent.click(screen.getByRole('button', { name: 'Create' }))

    const shown = await screen.findByTestId('token-created')
    expect(api.made('POST /api/admin/tokens')[0].body).toEqual({ name: 'Operations platform' })
    expect(within(shown).getByTestId('token-value')).toHaveTextContent('cb_live_ab12-shown-once-example')
    expect(screen.getByRole('dialog', { name: 'Copy the token now' })).toHaveTextContent('only time the token is shown')

    await userEvent.click(screen.getByRole('button', { name: 'I have copied it' }))
    await waitFor(() => expect(screen.queryByTestId('token-created')).not.toBeInTheDocument())
    // The list shows the prefix only; the token itself is gone from the page.
    expect(await screen.findByText('cb_live_ab12…')).toBeInTheDocument()
    expect(screen.queryByText(/shown-once-example/)).not.toBeInTheDocument()
  })

  it('never displays a stored model key and sends a new one only once', async () => {
    const api = stubFetch({ 'GET /api/settings/model': modelSettings, 'PUT /api/settings/model': { ...modelSettings, connected: true, provider: 'openai', model: 'example-model', label: 'Model connected: OpenAI · example-model' } })
    renderPage(<AdminPage />, { route: '/admin?tab=model' })

    const input = (await screen.findByTestId('api-key-input')) as HTMLInputElement
    expect(input.type).toBe('password')
    expect(input.value).toBe('')
    expect(input).toHaveAttribute('placeholder', 'Paste your API key')
    expect(input).toHaveAttribute('autocomplete', 'off')
    expect(screen.getByTestId('key-status')).toHaveTextContent('A key is stored (ends in x9Qa), from the data folder. It is never shown.')
    expect(screen.getByTestId('model-label')).toHaveTextContent('Deterministic engine: no language model connected')

    await userEvent.type(screen.getByLabelText('Model name'), 'example-model')
    await userEvent.type(input, 'test-key-value')
    await userEvent.click(screen.getByRole('button', { name: 'Connect model' }))

    await waitFor(() => expect(api.made('PUT /api/settings/model')).toHaveLength(1))
    expect(api.made('PUT /api/settings/model')[0].body).toMatchObject({ provider: 'openai', model: 'example-model', api_key: 'test-key-value' })
    // The field is cleared as soon as the key is sent, and the page shows the backend's label.
    await waitFor(() => expect((screen.getByTestId('api-key-input') as HTMLInputElement).value).toBe(''))
    expect(await screen.findByTestId('model-label')).toHaveTextContent('Model connected: OpenAI · example-model')
    expect(screen.queryByDisplayValue('test-key-value')).not.toBeInTheDocument()
  })

  it('keeps the stored key when the field is left empty', async () => {
    const api = stubFetch({ 'GET /api/settings/model': modelSettings, 'PUT /api/settings/model': modelSettings })
    renderPage(<AdminPage />, { route: '/admin?tab=model' })
    await userEvent.type(await screen.findByLabelText('Model name'), 'example-model')
    await userEvent.click(screen.getByRole('button', { name: 'Connect model' }))
    await waitFor(() => expect(api.made('PUT /api/settings/model')).toHaveLength(1))
    expect((api.made('PUT /api/settings/model')[0].body as { api_key: unknown }).api_key).toBeNull()
  })

  it('names the retrieval and answer engines exactly as the backend states them', async () => {
    stubFetch({ 'GET /api/system/status': status })
    renderPage(<AdminPage />, { route: '/admin?tab=engine' })
    expect(await screen.findByTestId('retrieval-label')).toHaveTextContent('Keyword retrieval (BM25 + metadata + knowledge-graph expansion)')
    expect(screen.getByTestId('answer-label')).toHaveTextContent('Extractive answer: no language model connected')
    expect(screen.getByText('Not active')).toBeInTheDocument()
    expect(screen.getByText('pip install "companybrain[semantic]"')).toBeInTheDocument()
  })

  it('filters the audit log and exports with the same filters', async () => {
    const entry = { id: 7, company_id: 'novatech', at: '2026-11-26T18:15:06Z', actor_id: 'emp_tom_becker', actor_name: 'Tom Becker', actor_role: 'employee', via: 'session', action: 'document.view', target_type: 'document', target_id: 'doc_board_update_deck', outcome: 'denied', detail: { reason: 'not visible' } }
    const api = stubFetch({
      'GET /api/admin/audit': { items: [entry], total: 1, page: 1, page_size: 50, actions: ['ask.query', 'document.view'] },
      'GET /api/admin/users': { items: [], roles: meta.roles, departments: meta.departments },
    })
    renderPage(<AdminPage />, { route: '/admin?tab=audit' })
    expect(await screen.findByText('Tom Becker')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getByText('Denied')).toBeInTheDocument()
    expect(screen.getByTestId('audit-total')).toHaveTextContent('1 entry')

    await userEvent.selectOptions(screen.getByLabelText('Outcome'), 'denied')
    await waitFor(() => expect(api.made('GET /api/admin/audit').some((c) => c.query.get('outcome') === 'denied')).toBe(true))
    expect(screen.getByTestId('audit-export')).toHaveAttribute('href', '/api/admin/audit/export?outcome=denied')
  })

  it('tells a non-administrator that the page is not for them, without calling admin endpoints', async () => {
    const api = stubFetch({ 'GET /api/system/status': status })
    renderPage(<AdminPage />, { route: '/admin', me: employee })
    expect(await screen.findByTestId('admin-only')).toHaveTextContent('Administration is for administrators')
    expect(await screen.findByTestId('engine-status')).toBeInTheDocument()
    expect(api.calls.every((c) => !c.path.startsWith('/api/admin'))).toBe(true)
    expect(screen.queryByRole('tab', { name: 'Users and roles' })).not.toBeInTheDocument()
  })

  it('shows why a role change was refused', async () => {
    const user = { id: 'emp_marco_bellini', name: 'Marco Bellini', email: 'marco.bellini@novatech.example', title: 'IT Systems Administrator', department: 'Operations', role: 'administrator', role_label: 'Administrator', is_executive: false, can_sign_in: true, active: true, source: 'seed' }
    stubFetch({
      'GET /api/admin/users': { items: [user], roles: meta.roles, departments: meta.departments },
      'PATCH /api/admin/users/emp_marco_bellini': () => apiError(409, 'last_administrator', 'At least one administrator must remain.'),
    })
    renderPage(<AdminPage />, { route: '/admin' })
    await userEvent.selectOptions(await screen.findByLabelText('Role of Marco Bellini'), 'employee')
    expect(await screen.findByText('At least one administrator must remain.')).toBeInTheDocument()
    expect(screen.getByLabelText('Role of Marco Bellini')).toHaveValue('administrator')
  })
})

describe('Demo sign-in', () => {
  const users: DemoUser[] = [
    { id: 'emp_marco_bellini', name: 'Marco Bellini', email: 'marco.bellini@novatech.example', title: 'IT Systems Administrator', department: 'Operations', role: 'administrator', role_label: 'Administrator', is_executive: false, description: 'Sees and manages everything.' },
    { id: 'emp_tom_becker', name: 'Tom Becker', email: 'tom.becker@novatech.example', title: 'Software Engineer', department: 'Engineering', role: 'employee', role_label: 'Employee', is_executive: false, description: 'Sees company-wide documents.' },
  ]

  it('lists the demo users and signs in as the one picked', async () => {
    stubFetch({ 'GET /api/auth/users': users })
    const onSignIn = vi.fn(async () => {})
    renderPage(<SignIn onSignIn={onSignIn} />)
    expect(await screen.findByRole('heading', { level: 1, name: "Your Organization's Intelligence, Connected." })).toBeInTheDocument()
    expect(screen.getByText(/Demo sign-in has no passwords/)).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: /Tom Becker/ }))
    expect(onSignIn).toHaveBeenCalledWith('emp_tom_becker')
  })

  it('shows the reason when sign-in fails', async () => {
    stubFetch({ 'GET /api/auth/users': users })
    const onSignIn = vi.fn(async () => {
      throw new Error('This user cannot sign in.')
    })
    renderPage(<SignIn onSignIn={onSignIn} />)
    await userEvent.click(await screen.findByRole('button', { name: /Marco Bellini/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This user cannot sign in.')
  })
})
