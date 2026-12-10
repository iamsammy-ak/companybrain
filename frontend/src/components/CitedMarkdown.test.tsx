import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { answer, citation } from '../test/fixtures'
import { CitedMarkdown } from './CitedMarkdown'

describe('CitedMarkdown', () => {
  it('renders Markdown and turns every [n] into a numbered chip', () => {
    render(<CitedMarkdown content={answer.answer} citations={answer.citations} onOpen={() => {}} />)
    expect(screen.getByText('Remote Working Policy v2').tagName).toBe('STRONG')
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    // [1], [2], then [2][3] in the last bullet.
    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['1', '2', '2', '3'])
    expect(screen.queryByText(/\[\d\]/)).not.toBeInTheDocument()
  })

  it('groups adjacent markers so they do not wrap apart', () => {
    render(<CitedMarkdown content="Tuesday is the anchor day. [2][3]" citations={answer.citations} onOpen={() => {}} />)
    const group = screen.getByTestId('cite-group')
    expect(within(group).getAllByRole('button')).toHaveLength(2)
  })

  it('opens the cited source with the full citation', async () => {
    const onOpen = vi.fn()
    render(<CitedMarkdown content="Up to 3 remote days per week. [2]" citations={answer.citations} onOpen={onOpen} />)
    await userEvent.click(screen.getByRole('button', { name: /Source 2: Remote Working Policy v2/ }))
    expect(onOpen).toHaveBeenCalledTimes(1)
    expect(onOpen.mock.calls[0][0].url).toBe('/documents/doc_remote_working_policy_v2?start=314&end=402')
  })

  it('never invents a source: a marker with no citation stays text', () => {
    render(<CitedMarkdown content="A claim. [7] The year [2026]." citations={[citation(1)]} onOpen={() => {}} />)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByText(/A claim\. \[7\] The year \[2026\]\./)).toBeInTheDocument()
  })

  it('reports the hovered citation so the sources rail can point at it', async () => {
    const onHover = vi.fn()
    render(<CitedMarkdown content="Fact. [1]" citations={[citation(1)]} onOpen={() => {}} onHover={onHover} />)
    const chip = screen.getByRole('button')
    await userEvent.hover(chip)
    expect(onHover).toHaveBeenLastCalledWith(1)
    await userEvent.unhover(chip)
    expect(onHover).toHaveBeenLastCalledWith(null)
  })

  it('says in the chip title when the cited version is superseded', () => {
    render(<CitedMarkdown content="Old rule. [3]" citations={answer.citations} onOpen={() => {}} />)
    expect(screen.getByRole('button')).toHaveAttribute('title', 'Remote Working Policy v1 (superseded version)')
  })
})
