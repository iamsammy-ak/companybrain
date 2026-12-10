import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { graph, graphNode, meta } from '../../test/fixtures'
import { apiError, renderPage, stubFetch } from '../../test/utils'
import { GraphPage } from './GraphPage'
import { ShapeSwatch, TYPE_STYLE, nodeRadius, shapePoints } from './graphStyle'

afterEach(() => vi.unstubAllGlobals())

function open(route = '/graph', extra: Record<string, unknown> = {}) {
  const api = stubFetch({
    'GET /api/graph': graph,
    'GET /api/meta/options': meta,
    'GET /api/graph/nodes/project:prj_alpha': graphNode,
    'GET /api/graph/search': [{ id: 'supplier:sup_helvetia', type: 'supplier', type_label: 'Supplier', label: 'Helvetia Components AG', ref_id: 'sup_helvetia' }],
    ...extra,
  })
  return { api, ...renderPage(<GraphPage />, { route }) }
}

describe('Knowledge Graph', () => {
  it('draws only what the API returns and states the counts', async () => {
    const { api } = open()
    expect(await screen.findByTestId('graph-canvas')).toHaveAttribute('aria-label', 'Knowledge graph with 4 records and 3 relationships')
    expect(screen.getByTestId('graph-stats')).toHaveTextContent('4 records · 3 relationships · 3 backed by a document excerpt')
    expect(api.made('GET /api/graph')[0].query.get('limit')).toBe('1000')
    expect(api.made('GET /api/graph')[0].query.get('types')).toBeNull()
  })

  it('has one filter chip per entity type, doubling as the legend, with counts', async () => {
    open()
    const filters = await screen.findByTestId('type-filters')
    const chips = await within(filters).findAllByRole('button', { pressed: true })
    expect(chips.map((c) => c.getAttribute('data-type'))).toEqual(['employee', 'project', 'supplier', 'document'])
    await waitFor(() => expect(within(filters).getByRole('button', { name: /Supplier/ })).toHaveTextContent('1'))
    // Each chip carries the shape of its type.
    expect(chips[0].querySelector('svg')?.getAttribute('data-shape')).toBe('circle')
    expect(chips[1].querySelector('svg')?.getAttribute('data-shape')).toBe('diamond')
  })

  it('asks the API for the remaining types when one is switched off', async () => {
    const { api } = open()
    const filters = await screen.findByTestId('type-filters')
    await userEvent.click(await within(filters).findByRole('button', { name: /Document/ }))
    await waitFor(() => expect(api.made('GET /api/graph').some((c) => c.query.get('types') === 'employee,project,supplier')).toBe(true))
    expect(within(filters).getByRole('button', { name: /Document/ })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByRole('button', { name: 'Show all types' })).toBeInTheDocument()
  })

  it('opens the detail panel of the selected node with related records and edge evidence', async () => {
    open('/graph?node=project:prj_alpha')
    const panel = await screen.findByTestId('graph-node-panel')
    expect(within(panel).getByRole('heading', { name: 'Project Alpha' })).toBeInTheDocument()
    expect(within(panel).getByRole('link', { name: /Open record/ })).toHaveAttribute('href', '/projects/prj_alpha')
    expect(within(panel).getByTestId('graph-node-stats')).toHaveTextContent('2 relationships visible to you, backed by 1 document excerpt')

    expect(within(panel).getByRole('region', { name: 'Documents' })).toBeInTheDocument()
    expect(within(panel).getByRole('region', { name: 'People' })).toBeInTheDocument()
    expect(within(panel).getByRole('region', { name: 'Suppliers' })).toBeInTheDocument()
    expect(within(panel).queryByRole('region', { name: 'Decisions' })).not.toBeInTheDocument()

    // An edge backed by a document shows its excerpt and links to the passage.
    await userEvent.click(within(panel).getByRole('button', { name: /1 excerpt/ }))
    const evidence = within(panel).getByTestId('evidence')
    expect(evidence).toHaveTextContent('Project Alpha delivers the next-generation sensor hub.')
    expect(within(evidence).getByRole('link')).toHaveAttribute('href', '/documents/doc_project_alpha_charter?start=40&end=94')
    // A directory relationship has no document behind it, and says so.
    expect(within(panel).getAllByText('Directory').length).toBeGreaterThan(0)
  })

  it('finds a node by name and selects it', async () => {
    open()
    await screen.findByTestId('graph-canvas')
    await userEvent.type(screen.getByRole('combobox', { name: 'Find a record in the graph' }), 'helv')
    await userEvent.click(await screen.findByRole('option', { name: /Helvetia Components AG/ }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('node=supplier%3Asup_helvetia'))
  })

  it('focuses on a neighbourhood with a depth control', async () => {
    const { api } = open('/graph?focus=project:prj_alpha')
    const bar = await screen.findByTestId('focus-bar')
    await waitFor(() => expect(within(bar).getByText('Project Alpha')).toBeInTheDocument())
    expect(api.made('GET /api/graph')[0].query.get('focus')).toBe('project:prj_alpha')
    expect(api.made('GET /api/graph')[0].query.get('depth')).toBe('1')
    await userEvent.click(within(bar).getByRole('button', { name: '2' }))
    await waitFor(() => expect(api.made('GET /api/graph').some((c) => c.query.get('depth') === '2')).toBe(true))
  })

  it('shows "not found or not available" for a node the caller may not see', async () => {
    open('/graph?node=document:doc_board_update_deck', { 'GET /api/graph/nodes/document:doc_board_update_deck': () => apiError(404, 'not_found', 'Not found.') })
    expect(await screen.findByRole('heading', { name: 'Not found or not available to you' })).toBeInTheDocument()
  })
})

describe('graph style', () => {
  it('gives every entity type its own colour and its own shape', () => {
    const styles = Object.values(TYPE_STYLE)
    expect(styles).toHaveLength(10)
    expect(new Set(styles.map((s) => s.color)).size).toBe(10)
    expect(new Set(styles.map((s) => s.shape)).size).toBe(10)
  })

  it('sizes nodes by degree within a readable range', () => {
    expect(nodeRadius(0)).toBe(5)
    expect(nodeRadius(4)).toBeGreaterThan(nodeRadius(1))
    expect(nodeRadius(400)).toBe(19)
  })

  it('draws polygons for every shape except the circle', () => {
    expect(shapePoints('circle', 10)).toBeNull()
    expect(shapePoints('diamond', 10)).toHaveLength(4)
    expect(shapePoints('star', 10)).toHaveLength(10)
    const { container } = render(<ShapeSwatch type="decision" />)
    expect(container.querySelector('polygon')).not.toBeNull()
  })
})
