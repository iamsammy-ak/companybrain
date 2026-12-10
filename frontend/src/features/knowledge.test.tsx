// Flow tests for Company Memory, the meeting report, Insights, People and Intelligence Home.
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { documents, employee, expertise, home, insight, insights, meeting, memories, memory, meta, people } from '../test/fixtures'
import { apiError, renderPage, stubFetch } from '../test/utils'
import { HomePage } from './home/HomePage'
import { InsightsPage } from './insights/InsightsPage'
import { MeetingPage } from './meetings/MeetingPage'
import { MemoryPage } from './memory/MemoryPage'
import { PeoplePage } from './people/PeoplePage'

afterEach(() => vi.unstubAllGlobals())

describe('Company Memory', () => {
  const base = {
    'GET /api/memories': memories,
    'GET /api/meta/options': meta,
    'GET /api/people': people,
    'GET /api/projects': { items: [], total: 0, active: 0 },
    'GET /api/documents': documents,
  }

  it('lists memories with their category, sources and confidence', async () => {
    stubFetch(base)
    renderPage(<MemoryPage />, { route: '/memory', path: '/memory/:memoryId?' })
    const card = await screen.findByTestId('memory-card')
    expect(card).toHaveTextContent('Why Helvetia was chosen over Baltic for sensor PCBs')
    expect(card).toHaveTextContent('Business decision')
    expect(card).toHaveTextContent('1 source')
    expect(card).toHaveTextContent('High confidence')
    expect(screen.getByTestId('memory-total')).toHaveTextContent('1 memory')
  })

  it('adds a memory and opens it', async () => {
    const created = memory({ id: 'mem_new', title: 'Scanner vendor fix dates slip', description: 'Ask for a committed date in writing.', category: 'lesson_learned', category_label: 'Lesson learned', origin: 'user', sources: [] })
    const api = stubFetch({
      ...base,
      'POST /api/memories': created,
      'GET /api/memories/mem_new': created,
      'GET /api/memories/mem_new/history': [{ id: 1, action: 'created', changed_by: { id: 'emp_marco_bellini', name: 'Marco Bellini' }, changed_at: '2026-11-26T18:00:00Z', before: null, after: { title: created.title } }],
    })
    renderPage(<MemoryPage />, { route: '/memory', path: '/memory/:memoryId?' })
    await screen.findByTestId('memory-card')

    await userEvent.click(screen.getByRole('button', { name: 'Add memory' }))
    const dialog = screen.getByRole('dialog', { name: 'Add a memory' })
    await userEvent.type(within(dialog).getByLabelText('Title'), 'Scanner vendor fix dates slip')
    await userEvent.type(within(dialog).getByLabelText('Description'), 'Ask for a committed date in writing.')
    await userEvent.selectOptions(within(dialog).getByLabelText('Category'), 'lesson_learned')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add memory' }))

    await waitFor(() => expect(api.made('POST /api/memories')).toHaveLength(1))
    expect(api.made('POST /api/memories')[0].body).toMatchObject({ title: 'Scanner vendor fix dates slip', description: 'Ask for a committed date in writing.', category: 'lesson_learned', confidence: 'medium', visibility: 'company', document_ids: [] })

    const detail = await screen.findByTestId('memory-detail')
    expect(within(detail).getByRole('heading', { name: 'Scanner vendor fix dates slip' })).toBeInTheDocument()
    expect(within(detail).getByText('No source document is linked. Treat this record as unverified.')).toBeInTheDocument()
    await waitFor(() => expect(within(detail).getByTestId('memory-history')).toHaveTextContent('Created by Marco Bellini'))
    expect(screen.getByTestId('location')).toHaveTextContent('/memory/mem_new')
  })

  it('archives a memory from its detail', async () => {
    const api = stubFetch({
      ...base,
      'GET /api/memories/mem_01': memory(),
      'GET /api/memories/mem_01/history': [],
      'POST /api/memories/mem_01/archive': memory({ archived: true }),
    })
    renderPage(<MemoryPage />, { route: '/memory/mem_01', path: '/memory/:memoryId?' })
    const detail = await screen.findByTestId('memory-detail')
    expect(within(detail).getByRole('link', { name: /Supplier Evaluation Report/ })).toHaveAttribute('href', '/documents/doc_supplier_evaluation_report_sensor_pcb')
    await userEvent.click(within(detail).getByRole('button', { name: 'Archive' }))
    await waitFor(() => expect(api.made('POST /api/memories/mem_01/archive')).toHaveLength(1))
    expect(await within(detail).findByRole('button', { name: 'Restore' })).toBeInTheDocument()
  })
})

describe('Meeting report', () => {
  it('shows participants, topics, decisions, action items and risks, each linked to its sentence', async () => {
    stubFetch({ 'GET /api/meetings/mtg_monthly_finance_review': meeting })
    renderPage(<MeetingPage />, { route: '/meetings/mtg_monthly_finance_review', path: '/meetings/:meetingId' })

    expect(await screen.findByRole('heading', { level: 1, name: 'Monthly Finance Review - October 2026' })).toBeInTheDocument()
    expect(screen.getByTestId('meeting-summary')).toHaveTextContent('EUR 184,000')
    expect(screen.getByText(/Summary method: extractive/)).toBeInTheDocument()

    const participants = screen.getByTestId('meeting-participants')
    expect(within(participants).getByRole('link', { name: 'Sofia Ricci' })).toHaveAttribute('href', '/people/emp_sofia_ricci')
    expect(within(participants).getByText('Greta Holm')).toBeInTheDocument()
    expect(within(participants).getByText('Not in the directory')).toBeInTheDocument()

    const decisions = screen.getByTestId('meeting-decisions')
    expect(within(decisions).getByRole('link', { name: 'Payment plan for Alpine Retail Group instead of a credit hold' })).toHaveAttribute('href', '/decisions/dec_monthly_finance_review_1')
    expect(within(within(decisions).getByTestId('evidence')).getByRole('link')).toHaveAttribute('href', '/documents/doc_monthly_finance_review?start=1046&end=1248')
    expect(within(decisions).getByText('Extracted by rules: explicit Decision lines')).toBeInTheDocument()

    const actions = screen.getByTestId('meeting-actions')
    expect(within(actions).getByText('Overdue')).toBeInTheDocument()
    expect(within(actions).getByText('Due 23 Nov 2026')).toBeInTheDocument()
    expect(within(actions).getByRole('link', { name: /Source sentence/ })).toHaveAttribute('href', '/documents/doc_monthly_finance_review?start=1258&end=1368')

    expect(within(screen.getByTestId('meeting-topics')).getByRole('link', { name: /Alpine Retail Group overdue receivables/ })).toHaveAttribute('href', '/documents/doc_monthly_finance_review?start=285&end=324')
    expect(within(screen.getByTestId('meeting-risks')).getByTestId('evidence')).toHaveTextContent('credit line')
    expect(screen.getByRole('link', { name: /Open transcript/ })).toHaveAttribute('href', '/documents/doc_monthly_finance_review')
  })

  it('answers a hidden meeting with the not-available state', async () => {
    stubFetch({ 'GET /api/meetings/mtg_secret': () => apiError(404, 'not_found', 'Meeting not found.') })
    renderPage(<MeetingPage />, { route: '/meetings/mtg_secret', path: '/meetings/:meetingId' })
    expect(await screen.findByRole('heading', { name: 'Not found or not available to you' })).toBeInTheDocument()
  })
})

describe('Insights', () => {
  it('shows each insight with its evidence excerpts', async () => {
    stubFetch({ 'GET /api/insights': insights })
    renderPage(<InsightsPage />, { route: '/insights', path: '/insights/:insightId?' })
    const cards = await screen.findAllByTestId('insight-card')
    expect(cards).toHaveLength(2)
    const evidence = within(cards[0]).getAllByTestId('evidence')
    expect(evidence).toHaveLength(2)
    expect(evidence[0]).toHaveTextContent('Payment terms: Net 30')
    expect(within(evidence[0]).getByRole('link')).toHaveAttribute('href', '/documents/doc_supplier_onboarding_sheet?start=167&end=375')
    expect(evidence[1]).toHaveTextContent('Payment terms: Net 45')
    // Evidence that is a record, not a passage, links to the record.
    expect(within(cards[1]).getByRole('link', { name: 'Open the project record' })).toHaveAttribute('href', '/projects/prj_warehouse_pilot')
  })

  it('dismisses an insight', async () => {
    const api = stubFetch({ 'GET /api/insights': insights, 'POST /api/insights/ins_1/dismiss': insight({ status: 'dismissed' }) })
    renderPage(<InsightsPage />, { route: '/insights', path: '/insights/:insightId?' })
    const cards = await screen.findAllByTestId('insight-card')
    await userEvent.click(within(cards[0]).getByRole('button', { name: 'Dismiss' }))
    await waitFor(() => expect(api.made('POST /api/insights/ins_1/dismiss')).toHaveLength(1))
    expect(await screen.findByText('Insight dismissed')).toBeInTheDocument()
    // The list is fetched again so the dismissed insight leaves it.
    await waitFor(() => expect(api.made('GET /api/insights').length).toBeGreaterThan(1))
  })

  it('investigates by opening Ask with the question of the insight', async () => {
    const api = stubFetch({ 'GET /api/insights': insights, 'POST /api/insights/ins_1/investigate': insight({ status: 'investigating' }) })
    renderPage(<InsightsPage />, { route: '/insights', path: '/insights/:insightId?' })
    const cards = await screen.findAllByTestId('insight-card')
    await userEvent.click(within(cards[0]).getByRole('button', { name: 'Investigate' }))
    await waitFor(() => expect(api.made('POST /api/insights/ins_1/investigate')).toHaveLength(1))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/ask?q=What%20are%20the%20payment%20terms%20for%20Helvetia%20Components%20AG%3F'))
  })
})

describe('People and expertise', () => {
  it('finds people by documented expertise and shows the evidence', async () => {
    const api = stubFetch({ 'GET /api/people': people, 'GET /api/people/expertise': expertise })
    renderPage(<PeoplePage />, { route: '/people' })
    await screen.findByTestId('people-total')
    await userEvent.type(screen.getByLabelText('Describe the experience you are looking for'), 'SAP procurement implementation')
    await userEvent.click(screen.getByRole('button', { name: 'Find people' }))

    const result = await screen.findByTestId('expertise-person')
    expect(api.made('GET /api/people/expertise')[0].query.get('q')).toBe('SAP procurement implementation')
    expect(within(result).getByText('Stefan Novak')).toBeInTheDocument()
    expect(within(result).getByText('1 piece of evidence')).toBeInTheDocument()
    const evidence = within(result).getByTestId('expertise-evidence')
    expect(within(evidence).getByText('Project lead')).toBeInTheDocument()
    expect(within(evidence).getByRole('link', { name: 'SAP Procurement Implementation' })).toHaveAttribute('href', '/projects/prj_sap_procurement')
    expect(within(within(evidence).getByTestId('evidence')).getByRole('link')).toHaveAttribute('href', '/documents/doc_sap_procurement_lessons_learned?start=306&end=335')
    expect(screen.getByTestId('expertise-method')).toHaveTextContent('Documented evidence only')
  })

  it('lists the directory with a link to each profile', async () => {
    stubFetch({ 'GET /api/people': people })
    renderPage(<PeoplePage />, { route: '/people' })
    expect(await screen.findByRole('link', { name: 'Luca Ferraro' })).toHaveAttribute('href', '/people/emp_luca_ferraro')
    expect(screen.getByTestId('people-total')).toHaveTextContent('2 people')
  })
})

describe('Intelligence Home', () => {
  it('shows the six counters from the API and keeps simulated sources apart', async () => {
    stubFetch({ 'GET /api/home': home })
    renderPage(<HomePage />, { me: employee })
    expect(await screen.findByTestId('counter-indexed_documents')).toHaveTextContent('40')
    expect(screen.getByTestId('counter-connected_data_sources')).toHaveTextContent('1')
    expect(screen.getByTestId('simulated-count')).toHaveTextContent('2 simulated, not counted here')
    expect(screen.getByTestId('counter-knowledge_records')).toHaveTextContent('83')
    expect(screen.getByTestId('counter-active_projects')).toHaveTextContent('9')
    expect(screen.getByTestId('counter-recent_decisions')).toHaveTextContent('6')
    expect(screen.getByTestId('counter-recent_knowledge_updates')).toHaveTextContent('5')
  })

  it('labels "What changed" as computed and switches the period', async () => {
    stubFetch({ 'GET /api/home': home })
    renderPage(<HomePage />)
    expect(await screen.findByTestId('what-changed-engine')).toHaveTextContent('Computed from records: no language model connected')
    expect(screen.getByTestId('change-line')).toHaveTextContent('2 new documents indexed (1 spreadsheet, 1 plan).')
    await userEvent.click(screen.getByRole('button', { name: 'Last 30 days' }))
    expect(screen.getByTestId('change-line')).toHaveTextContent('12 new documents indexed.')
  })

  it('badges simulated activity in the feed', async () => {
    stubFetch({ 'GET /api/home': home })
    renderPage(<HomePage />)
    const items = await screen.findAllByTestId('activity-item')
    expect(within(items[0]).getByTestId('simulated-badge')).toBeInTheDocument()
    expect(within(items[1]).queryByTestId('simulated-badge')).not.toBeInTheDocument()
  })

  it('shows an error state with a retry when the home data cannot be loaded', async () => {
    stubFetch({ 'GET /api/home': () => apiError(500, 'server_error', 'The database is locked.') })
    renderPage(<HomePage />)
    expect(await screen.findByText('The database is locked.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
