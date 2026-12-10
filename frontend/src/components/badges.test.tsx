import { render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { SourceCard } from '../features/sources/SourceCard'
import { source } from '../test/fixtures'
import { SimulatedBadge, SourceStatusBadge } from './badges'

function look(status: string, label: string) {
  const { unmount } = render(<SourceStatusBadge status={status} label={label} />)
  const badge = screen.getByTestId('source-status')
  const result = { text: badge.textContent, kind: badge.getAttribute('data-status'), classes: badge.className, icon: badge.querySelector('svg')?.getAttribute('class') ?? '' }
  unmount()
  return result
}

describe('SourceStatusBadge', () => {
  it('shows the label the backend sends for each state', () => {
    expect(look('connected', 'Connected').text).toBe('Connected')
    expect(look('simulated', 'Simulated').text).toBe('Simulated')
    expect(look('not_connected', 'Not connected').text).toBe('Not connected')
    expect(look('built_in', 'Built in').text).toBe('Built in')
  })

  it('gives Connected, Simulated and Not connected three different looks', () => {
    const connected = look('connected', 'Connected')
    const simulated = look('simulated', 'Simulated')
    const off = look('not_connected', 'Not connected')

    expect(new Set([connected.kind, simulated.kind, off.kind]).size).toBe(3)
    expect(new Set([connected.classes, simulated.classes, off.classes]).size).toBe(3)
    // Different icons, so the states differ without colour.
    expect(new Set([connected.icon, simulated.icon, off.icon]).size).toBe(3)
    // Only the simulator uses a dashed outline; only a real connection gets the filled green look.
    expect(simulated.classes).toContain('border-dashed')
    expect(connected.classes).not.toContain('border-dashed')
    expect(off.classes).not.toContain('border-dashed')
    expect(connected.classes).toContain('bg-ok/20')
    expect(simulated.classes).not.toContain('bg-ok')
    expect(off.classes).not.toContain('bg-ok')
  })

  it('never renders an unknown state as connected', () => {
    const unknown = look('pending_review', 'Pending review')
    expect(unknown.kind).toBe('not_connected')
    expect(unknown.text).toBe('Pending review')
    expect(unknown.classes).not.toContain('bg-ok')
  })

  it('falls back to its own wording when no label is sent', () => {
    render(<SourceStatusBadge status="simulated" />)
    expect(screen.getByTestId('source-status')).toHaveTextContent('Simulated')
  })
})

describe('SimulatedBadge', () => {
  it('reads Simulated and explains itself', () => {
    render(<SimulatedBadge />)
    const badge = screen.getByTestId('simulated-badge')
    expect(badge).toHaveTextContent('Simulated')
    expect(badge).toHaveAttribute('title', expect.stringContaining('not from the real system'))
  })
})

describe('SourceCard', () => {
  it('frames a simulated source differently and says it is not a live connection', () => {
    render(
      <ul>
        <SourceCard source={source({ status: 'simulated', status_label: 'Simulated', simulated: true, simulated_documents: 2 })} onOpen={vi.fn()} />
      </ul>,
    )
    const card = screen.getByTestId('source-card')
    expect(card).toHaveAttribute('data-status', 'simulated')
    expect(card.className).toContain('border-dashed')
    expect(within(card).getByText('Demo simulator: sample content, not a live connection')).toBeInTheDocument()
    expect(within(card).getByTestId('source-status')).toHaveTextContent('Simulated')
    expect(within(card).queryByText('Connected')).not.toBeInTheDocument()
  })

  it('shows a stub as Not connected with what it needs', () => {
    render(
      <ul>
        <SourceCard source={source()} onOpen={vi.fn()} />
      </ul>,
    )
    const card = screen.getByTestId('source-card')
    expect(card).toHaveAttribute('data-status', 'not_connected')
    expect(within(card).getByTestId('source-status')).toHaveTextContent('Not connected')
    expect(within(card).getByText('Needs an OAuth app')).toBeInTheDocument()
    expect(within(card).queryByText(/Demo simulator/)).not.toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Connect' })).toBeInTheDocument()
  })

  it('uses a lettermark tile, not a logo image', () => {
    render(
      <ul>
        <SourceCard source={source()} onOpen={vi.fn()} />
      </ul>,
    )
    expect(screen.getByText('SP')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})
