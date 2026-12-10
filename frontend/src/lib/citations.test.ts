import { describe, expect, it } from 'vitest'
import { citedNumbers, expandMarker, groupNumbers, highlightRuns, plainExcerpt, splitCitations, stripCitations } from './citations'

describe('citation markers', () => {
  it('expands lists and ranges', () => {
    expect(expandMarker('1')).toEqual([1])
    expect(expandMarker('1, 3')).toEqual([1, 3])
    expect(expandMarker('2-4')).toEqual([2, 3, 4])
    expect(expandMarker('4–2')).toEqual([2, 3, 4])
  })

  it('reads adjacent markers as one group without duplicates', () => {
    expect(groupNumbers('[1][2] [1]')).toEqual([1, 2])
  })

  it('splits text into text and cite segments', () => {
    expect(splitCitations('Up to 3 days. [2] Tuesday is the anchor day. [2][3]')).toEqual([
      { type: 'text', value: 'Up to 3 days. ' },
      { type: 'cite', nums: [2], raw: '[2]' },
      { type: 'text', value: ' Tuesday is the anchor day. ' },
      { type: 'cite', nums: [2, 3], raw: '[2][3]' },
    ])
  })

  it('leaves markers without a known citation as plain text', () => {
    const known = (n: number) => n === 1
    expect(splitCitations('Budget for [2026] is fixed. [1] See [9].', known)).toEqual([
      { type: 'text', value: 'Budget for [2026] is fixed. ' },
      { type: 'cite', nums: [1], raw: '[1]' },
      { type: 'text', value: ' See [9].' },
    ])
  })

  it('keeps the known numbers of a mixed group', () => {
    const segments = splitCitations('Fact. [1][7]', (n) => n === 1)
    expect(segments[1]).toEqual({ type: 'cite', nums: [1], raw: '[1][7]' })
  })

  it('lists cited numbers in order of first use', () => {
    expect(citedNumbers('A [2]. B [1][2]. C [3].')).toEqual([2, 1, 3])
  })

  it('strips markers for plain-text copies', () => {
    expect(stripCitations('The owner is Hannah Vogel. [1] Up to 3 days [2][3].')).toBe('The owner is Hannah Vogel. Up to 3 days.')
  })
})

describe('highlightRuns', () => {
  it('marks the quoted span inside an excerpt', () => {
    expect(highlightRuns('before QUOTE after', [[7, 12]])).toEqual([
      { text: 'before ', hit: false },
      { text: 'QUOTE', hit: true },
      { text: ' after', hit: false },
    ])
  })

  it('returns the whole text when there is nothing to highlight', () => {
    expect(highlightRuns('plain', [])).toEqual([{ text: 'plain', hit: false }])
    expect(highlightRuns('plain', null)).toEqual([{ text: 'plain', hit: false }])
  })

  it('clamps offsets that run past the text and merges overlaps', () => {
    expect(highlightRuns('abcdef', [[2, 4], [3, 99]])).toEqual([
      { text: 'ab', hit: false },
      { text: 'cd', hit: true },
      { text: 'ef', hit: true },
    ])
  })

  it('drops heading markers from an excerpt and nothing else', () => {
    expect(plainExcerpt('## Purpose This policy applies. ### Remote days Up to 3.')).toBe('Purpose This policy applies. Remote days Up to 3.')
    expect(plainExcerpt('Issue #12 costs EUR 4,000 (C# service).')).toBe('Issue #12 costs EUR 4,000 (C# service).')
  })
})
