import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { abstained, answer, employee } from '../../test/fixtures'
import { apiError, renderPage, stubFetch } from '../../test/utils'
import { AskPage } from './AskPage'

const SUGGESTIONS = { questions: ['What is our current remote working policy?', 'Find our latest supplier agreement.'] }

function open(routes: Record<string, unknown>, route = '/ask') {
  const api = stubFetch({ 'GET /api/ask/suggestions': SUGGESTIONS, 'GET /api/conversations': [], ...routes })
  const view = renderPage(<AskPage />, { route, path: '/ask/:conversationId?', me: employee })
  return { api, ...view }
}

afterEach(() => vi.unstubAllGlobals())

describe('Ask CompanyBrain', () => {
  it('asks a suggested question and shows the cited answer with its sources and trace', async () => {
    const { api } = open({ 'POST /api/ask': answer })
    await userEvent.click(await screen.findByRole('button', { name: 'What is our current remote working policy?' }))

    const article = await screen.findByTestId('answer')
    expect(api.made('POST /api/ask')[0].body).toEqual({ question: 'What is our current remote working policy?', conversation_id: null })

    // The engine label is the backend's sentence, word for word.
    expect(within(article).getByTestId('engine-label')).toHaveTextContent('Extractive answer: no language model connected')
    expect(within(article).getByTestId('engine-label')).toHaveTextContent('Keyword retrieval (BM25 + metadata + knowledge-graph expansion)')
    expect(within(article).getByText('High confidence')).toBeInTheDocument()

    // Inline chips, in the order the answer uses them.
    const chips = within(article).getAllByRole('button', { name: /^Source \d/ })
    expect(chips.map((c) => c.textContent)).toEqual(['1', '2', '2', '3'])

    // Sources rail: one card per citation, with type, department, owner, date and the superseded flag.
    const rail = within(article).getByTestId('sources-rail')
    const cards = within(rail).getAllByTestId('source-card')
    expect(cards).toHaveLength(3)
    expect(within(cards[1]).getByText('Remote Working Policy v2')).toBeInTheDocument()
    expect(within(cards[1]).getByText('Policy')).toBeInTheDocument()
    expect(within(cards[1]).getByText('HR')).toBeInTheDocument()
    expect(within(cards[1]).getByText(/Hannah Vogel · 25 Jul 2026 · Version 2/)).toBeInTheDocument()
    expect(within(cards[1]).getByText('Employees may work remotely for up to 3 remote days per week, agreed with their manager.').tagName).toBe('MARK')
    expect(within(cards[2]).getByText('Superseded')).toBeInTheDocument()
    expect(within(cards[2]).getByText('A newer version exists: Remote Working Policy v2')).toBeInTheDocument()
    expect(within(cards[0]).queryByText('Superseded')).not.toBeInTheDocument()

    // How this was answered: the four steps with the counts from the trace.
    const how = within(article).getByTestId('how-answered')
    expect(within(within(how).getByTestId('trace-step-retrieval')).getByText('32')).toBeInTheDocument()
    expect(within(within(how).getByTestId('trace-step-permission')).getByText('31')).toBeInTheDocument()
    expect(within(within(how).getByTestId('trace-step-permission')).getByText('Searched only the 31 documents Tom Becker may open')).toBeInTheDocument()
    expect(within(within(how).getByTestId('trace-step-answer')).getByText('3')).toBeInTheDocument()

    // Related entity chips link to their records.
    expect(within(within(article).getByTestId('related')).getByRole('link', { name: 'Hannah Vogel' })).toHaveAttribute('href', '/people/emp_hannah_vogel')

    // The conversation gets its own address.
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/ask/cnv_1'))
  })

  it('opens the document at the cited passage when a citation is clicked', async () => {
    open({ 'POST /api/ask': answer })
    await userEvent.click(await screen.findByRole('button', { name: 'What is our current remote working policy?' }))
    await screen.findByTestId('answer')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/ask/cnv_1'))
    const article = screen.getByTestId('answer')
    await userEvent.click(within(article).getAllByRole('button', { name: /^Source 2/ })[0])
    expect(screen.getByTestId('location')).toHaveTextContent('/documents/doc_remote_working_policy_v2?start=314&end=402')
  })

  it('shows the plain abstention message and no sources when nothing is found', async () => {
    open({ 'POST /api/ask': abstained })
    await userEvent.type(await screen.findByLabelText('Ask a question about the company'), 'What is the proposed salary review budget?{Enter}')

    const box = await screen.findByTestId('abstained')
    expect(box).toHaveTextContent("I couldn't find this in the company knowledge you have access to.")
    const article = screen.getByTestId('answer')
    expect(within(article).queryByTestId('sources-rail')).not.toBeInTheDocument()
    expect(within(article).queryByRole('button', { name: /^Source \d/ })).not.toBeInTheDocument()
    expect(within(article).getByText('No evidence')).toBeInTheDocument()
    expect(within(article).getByTestId('engine-label')).toHaveTextContent('Extractive answer: no language model connected')
  })

  it('shows an in-between tier exactly as the engine labels it: its note, its confidence and its citations', async () => {
    const lead = "I couldn't find a direct statement of this; these are the closest passages you have access to:"
    const tiered = {
      ...answer,
      question: 'How long is the notice period for hosting?',
      tier: 'closest_passages',
      answer: lead + ' [1]\n- "Either party may terminate with ninety days notice." [1]',
      confidence: { score: 0.3, label: 'low', basis: 'No sentence states the answer directly. The quoted passages are the closest ones.' },
      citations: answer.citations.slice(0, 1),
      trace: { ...answer.trace, answer: { ...answer.trace.answer, strategy: 'closest_passages', notes: ['Closest passages, not a direct answer.'] } },
    }
    open({ 'POST /api/ask': tiered })
    await userEvent.type(await screen.findByLabelText('Ask a question about the company'), 'How long is the notice period for hosting?{Enter}')

    const article = await screen.findByTestId('answer')
    expect(within(article).getByTestId('answer-tier')).toHaveTextContent('Closest passages')
    const reading = within(article).getByTestId('related-reading')
    expect(within(reading).getByTestId('answer-notes')).toHaveTextContent('Closest passages, not a direct answer.')
    expect(reading).toHaveTextContent(lead)
    expect(within(article).queryByTestId('abstained')).not.toBeInTheDocument()
    expect(article).toHaveTextContent(lead)
    expect(within(article).getByText('Low confidence')).toBeInTheDocument()
    expect(within(article).getAllByRole('button', { name: /^Source 1/ }).length).toBeGreaterThan(0)
    expect(article).toHaveTextContent('No sentence states the answer directly.')
  })

  it('names a tier it has never seen the way the API names it, and does not present it as the answer', async () => {
    const other = { ...answer, tier: 'partial_evidence', confidence: { ...answer.confidence, label: 'low', score: 0.2 } }
    open({ 'POST /api/ask': other })
    await userEvent.type(await screen.findByLabelText('Ask a question about the company'), 'What is our current remote working policy?{Enter}')
    const article = await screen.findByTestId('answer')
    expect(within(article).getByTestId('answer-tier')).toHaveTextContent('Partial evidence')
    expect(within(article).getByTestId('related-reading')).toBeInTheDocument()
    expect(within(article).queryByTestId('abstained')).not.toBeInTheDocument()
  })

  it('lists in the trace the words that no document the person may open contains', async () => {
    const refused = { ...abstained, trace: { ...abstained.trace, retrieval: { ...abstained.trace.retrieval, matched_terms: ['leav'], missing_terms: ['bike', 'cyclist'], unknown_terms: ['cyclist', 'bike'] } } }
    open({ 'POST /api/ask': refused })
    await userEvent.type(await screen.findByLabelText('Ask a question about the company'), 'Where can cyclists leave their bikes?{Enter}')
    const article = await screen.findByTestId('answer')
    await userEvent.click(within(article).getByRole('button', { name: 'Show the retrieval trace' }))
    const row = within(article).getByText('In no document').closest('div') as HTMLElement
    expect(row).toHaveTextContent('cyclist')
    expect(row).toHaveTextContent('bike')
    expect(row).toHaveTextContent('No passage you may open contains these words in any form.')
  })

  it('shows no note strip when the engine sends none', async () => {
    open({ 'POST /api/ask': answer })
    await userEvent.type(await screen.findByLabelText('Ask a question about the company'), 'What is our current remote working policy?{Enter}')
    const article = await screen.findByTestId('answer')
    expect(within(article).queryByTestId('answer-notes')).not.toBeInTheDocument()
    expect(within(article).queryByTestId('answer-tier')).not.toBeInTheDocument()
    expect(within(article).queryByTestId('related-reading')).not.toBeInTheDocument()
  })

  it('runs a question handed over in the address (Investigate on an insight)', async () => {
    const { api } = open({ 'POST /api/ask': answer }, '/ask?q=What%20are%20the%20payment%20terms%3F')
    await screen.findByTestId('answer')
    expect(api.made('POST /api/ask')).toHaveLength(1)
    expect(api.made('POST /api/ask')[0].body).toMatchObject({ question: 'What are the payment terms?' })
  })

  it('says so when the question cannot be answered because of an error', async () => {
    open({ 'POST /api/ask': () => apiError(500, 'server_error', 'The index is being rebuilt.') })
    await userEvent.click(await screen.findByRole('button', { name: 'Find our latest supplier agreement.' }))
    expect(await screen.findByText('The question could not be answered')).toBeInTheDocument()
    expect(screen.getByText('The index is being rebuilt.')).toBeInTheDocument()
    expect(screen.queryByTestId('answer')).not.toBeInTheDocument()
  })

  it('shows who the search runs as before anything is asked', async () => {
    open({})
    expect(await screen.findByTestId('engine-note')).toHaveTextContent('Searching as Tom Becker (Employee)')
    expect(screen.getByTestId('engine-note')).toHaveTextContent('Extractive answer: no language model connected')
  })
})
