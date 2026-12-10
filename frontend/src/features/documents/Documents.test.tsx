import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DocumentDetail, DocumentText } from '../../api/types'
import { documentRow, documents, duplicateJob, job, meta } from '../../test/fixtures'
import { apiError, renderPage, stubFetch } from '../../test/utils'
import { DocumentPage } from './DocumentPage'
import { DocumentsPage } from './DocumentsPage'
import { buildBlocks, lineRuns } from './DocumentViewer'

afterEach(() => vi.unstubAllGlobals())

const TEXT = '# Remote Working Policy v2\n\nEmployees may work remotely for up to 3 remote days per week.\n\n- Tuesday is the anchor day.'

function detail(overrides: Partial<DocumentDetail> = {}): DocumentDetail {
  return {
    ...documentRow(),
    access: { visibility: 'company', departments: [], users: [], roles: [], can_manage: true, method: 'uploader' },
    important_dates: [],
    people: [],
    organisations: [],
    unlinked_mentions: [],
    amounts: [],
    decision_sentences: [],
    methods: { summary: 'extractive', doc_type: 'rules', department: 'rules', keywords: 'tf-idf', entities: 'gazetteer + patterns', dates: 'rules', decisions: 'rules' },
    versions: [
      { id: 'doc_remote_working_policy_v2', title: 'Remote Working Policy v2', version: 2, is_current: true, created_at: '2026-07-25T13:38:00Z', status: 'ready', current: true },
      { id: 'doc_remote_working_policy_v1', title: 'Remote Working Policy v1', version: 1, is_current: false, created_at: '2025-07-25T13:38:00Z', status: 'ready', current: false },
    ],
    processing: job({ document_id: 'doc_remote_working_policy_v2' }),
    project: null,
    meeting: null,
    decisions: [],
    duplicate_of_title: null,
    ...overrides,
  }
}

describe('Documents list and upload', () => {
  it('lists documents with their type, owner, status and a Simulated badge where it applies', async () => {
    stubFetch({ 'GET /api/documents': documents, 'GET /api/meta/options': meta })
    renderPage(<DocumentsPage />, { route: '/documents' })

    expect(await screen.findByRole('link', { name: 'Remote Working Policy v2' })).toHaveAttribute('href', '/documents/doc_remote_working_policy_v2')
    expect(screen.getByTestId('documents-total')).toHaveTextContent('2 documents')
    const rows = screen.getAllByRole('row')
    const simulatedRow = rows.find((r) => within(r).queryByText('Facilities Handbook'))
    expect(simulatedRow && within(simulatedRow).getByTestId('simulated-badge')).toBeInTheDocument()
    const realRow = rows.find((r) => within(r).queryByText('Remote Working Policy v2'))
    expect(realRow && within(realRow).queryByTestId('simulated-badge')).not.toBeInTheDocument()
    expect(realRow && within(realRow).getByText('Ready')).toBeInTheDocument()
  })

  it('uploads files and follows each one through the pipeline to its outcome', async () => {
    let polls = 0
    const api = stubFetch({
      'GET /api/documents': documents,
      'GET /api/meta/options': meta,
      'POST /api/documents/upload': {
        results: [
          { filename: 'expense-policy-v2.docx', accepted: true, document_id: 'doc_a', job_id: 'job_a', status: 'queued', error: null, duplicate_of: null },
          { filename: 'copy.docx', accepted: true, document_id: 'doc_b', job_id: 'job_b', status: 'queued', error: null, duplicate_of: null },
        ],
        accepted: 2,
        rejected: 0,
      },
      'GET /api/processing/jobs': () => {
        polls += 1
        if (polls === 1) return [job({ document_id: 'doc_a', done: 4, current: 'running' }), job({ document_id: 'doc_b', done: 0, title: 'Copy', filename: 'copy.docx' })]
        return [job({ document_id: 'doc_a', version: 2 }), { ...duplicateJob(), document_id: 'doc_b', title: 'Copy', filename: 'copy.docx' }]
      },
    })
    renderPage(<DocumentsPage />, { route: '/documents' })
    await screen.findByText(/Accepted: PDF/)

    const user = userEvent.setup({ applyAccept: false })
    await user.upload(screen.getByTestId('file-input'), [new File(['a'], 'expense-policy-v2.docx'), new File(['b'], 'copy.docx'), new File(['c'], 'virus.exe')])

    // The unsupported file is refused before anything is sent.
    expect(await screen.findByText(/Not uploaded: \.exe is not supported/)).toBeInTheDocument()
    await waitFor(() => expect(api.made('POST /api/documents/upload')).toHaveLength(1))
    const form = api.made('POST /api/documents/upload')[0].body as FormData
    expect(form.getAll('files').map((f) => (f as File).name)).toEqual(['expense-policy-v2.docx', 'copy.docx'])

    // First poll: one file is mid-pipeline.
    expect(await screen.findByText('Stage 5 of 11: Classification')).toBeInTheDocument()

    // Final state: a new version and a duplicate, each said plainly.
    expect(await screen.findByText(/Indexed as version 2; the earlier version is now marked superseded/, {}, { timeout: 4000 })).toBeInTheDocument()
    expect(screen.getByText(/Duplicate of "Expense Policy v2": the identical file is already in the knowledge base/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open document' })).toHaveAttribute('href', '/documents/doc_a')
    expect(screen.getByRole('link', { name: 'Open the existing document' })).toHaveAttribute('href', '/documents/doc_existing')
    expect(screen.getByTestId('upload-summary')).toHaveTextContent('3 of 3 files finished')
    expect(api.made('GET /api/processing/jobs')[0].query.get('document_ids')).toBe('doc_a,doc_b')

    const items = screen.getAllByTestId('upload-item')
    expect(items.map((i) => i.getAttribute('data-state')).sort()).toEqual(['done', 'duplicate', 'rejected'])
  })

  it('shows a server-side rejection for the file it belongs to', async () => {
    stubFetch({
      'GET /api/documents': documents,
      'GET /api/meta/options': meta,
      'POST /api/documents/upload': { results: [{ filename: 'empty.txt', accepted: false, document_id: null, job_id: null, status: 'rejected', error: 'The file is empty.', duplicate_of: null }], accepted: 0, rejected: 1 },
    })
    renderPage(<DocumentsPage />, { route: '/documents' })
    await screen.findByText(/Accepted: PDF/)
    await userEvent.setup({ applyAccept: false }).upload(screen.getByTestId('file-input'), new File([''], 'empty.txt'))
    expect(await screen.findByText('Not uploaded: The file is empty.')).toBeInTheDocument()
  })
})

describe('Document viewer', () => {
  it('opens at the highlighted passage and shows the intelligence with its method', async () => {
    const text: DocumentText = { document_id: 'doc_remote_working_policy_v2', title: 'Remote Working Policy v2', text: TEXT, pages: [], page_unit: 'page', chunks: [] }
    stubFetch({
      'GET /api/documents/doc_remote_working_policy_v2': detail(),
      'GET /api/documents/doc_remote_working_policy_v2/text': text,
    })
    const start = TEXT.indexOf('Employees')
    const end = TEXT.indexOf('.', start) + 1
    renderPage(<DocumentPage />, { route: `/documents/doc_remote_working_policy_v2?start=${start}&end=${end}`, path: '/documents/:documentId' })

    expect(await screen.findByRole('heading', { level: 1, name: 'Remote Working Policy v2' })).toBeInTheDocument()
    const viewer = await screen.findByTestId('document-text')
    const marks = viewer.querySelectorAll('mark[data-mark="passage"]')
    expect(marks).toHaveLength(1)
    expect(marks[0].textContent).toBe('Employees may work remotely for up to 3 remote days per week.')
    expect(screen.getByTestId('passage-note')).toHaveTextContent(`characters ${start} to ${end}`)
    // The heading marker is formatting, not content.
    expect(within(viewer).getByRole('heading', { name: 'Remote Working Policy v2' })).toBeInTheDocument()

    expect(screen.getByTestId('summary-method')).toHaveTextContent('Extractive: sentences taken from the document, no language model')
    const versions = within(screen.getByTestId('versions')).getAllByRole('link')
    expect(versions).toHaveLength(2)
    expect(within(versions[0]).getByText('Current')).toBeInTheDocument()
    expect(within(versions[1]).getByText('Superseded')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Download original/ })).toHaveAttribute('href', '/api/documents/doc_remote_working_policy_v2/file')
  })

  it('shows the same "not found or not available" state for a hidden document', async () => {
    stubFetch({ 'GET /api/documents/doc_payroll_summary_and_salary_review': () => apiError(404, 'not_found', 'Document not found.') })
    renderPage(<DocumentPage />, { route: '/documents/doc_payroll_summary_and_salary_review', path: '/documents/:documentId' })
    expect(await screen.findByRole('heading', { name: 'Not found or not available to you' })).toBeInTheDocument()
    expect(screen.queryByText(/Payroll Summary/i)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to Documents' })).toHaveAttribute('href', '/documents')
  })

  it('hides management actions from someone who cannot manage the document', async () => {
    stubFetch({
      'GET /api/documents/doc_remote_working_policy_v2': detail({ access: { visibility: 'company', departments: [], users: [], roles: [], can_manage: false, method: 'uploader' } }),
      'GET /api/documents/doc_remote_working_policy_v2/text': { document_id: 'doc_remote_working_policy_v2', title: 'x', text: TEXT, pages: [], page_unit: 'page', chunks: [] },
    })
    renderPage(<DocumentPage />, { route: '/documents/doc_remote_working_policy_v2', path: '/documents/:documentId' })
    await screen.findByTestId('document-text')
    expect(screen.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reprocess' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Change access' })).not.toBeInTheDocument()
  })
})

describe('text offsets', () => {
  it('splits pages and lines while keeping absolute offsets', () => {
    const blocks = buildBlocks({ text: 'ab\ncd\n\nef', pages: [{ page: 1, start: 0, end: 5 }, { page: 2, start: 7, end: 9 }] })
    expect(blocks.map((b) => b.page)).toEqual([1, 2])
    expect(blocks[0].lines).toEqual([{ start: 0, text: 'ab' }, { start: 3, text: 'cd' }])
    expect(blocks[1].lines).toEqual([{ start: 7, text: 'ef' }])
  })

  it('cuts a line at mark boundaries, with a search hit winning inside the passage', () => {
    const runs = lineRuns({ start: 10, text: 'hello brave world' }, [
      { start: 10, end: 27, kind: 'passage' },
      { start: 16, end: 21, kind: 'hit', index: 0 },
    ])
    expect(runs.map((r) => [r.text, r.mark?.kind ?? null])).toEqual([
      ['hello ', 'passage'],
      ['brave', 'hit'],
      [' world', 'passage'],
    ])
  })

  it('ignores marks on other lines', () => {
    expect(lineRuns({ start: 0, text: 'abc' }, [{ start: 50, end: 60, kind: 'passage' }])).toEqual([{ text: 'abc', mark: null }])
  })
})
