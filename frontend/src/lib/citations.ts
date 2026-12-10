// Parsing of [n] citation markers in answer text.
//
// The backend writes [1][2]; a connected model may write other forms, so these are accepted too:
//   [1]   [1][3]   [1, 2]   [1-3]   [1–3]
// Adjacent markers separated only by spaces or tabs form one group.

export type Segment = { type: 'text'; value: string } | { type: 'cite'; nums: number[]; raw: string }

const ONE = String.raw`\[\s*\d+(?:\s*(?:,|-|–)\s*\d+)*\s*\]`
const GROUP = new RegExp(`${ONE}(?:[ \\t]*${ONE})*`, 'g')
const SINGLE = new RegExp(ONE, 'g')
const MAX_RANGE = 30

/** Expand the inside of one marker ("1, 3-5") into numbers. */
export function expandMarker(inner: string): number[] {
  const out: number[] = []
  for (const part of inner.split(',')) {
    const range = part.split(/-|–/).map((x) => Number.parseInt(x.trim(), 10))
    if (range.length === 2 && Number.isFinite(range[0]) && Number.isFinite(range[1])) {
      const [a, b] = range[0] <= range[1] ? [range[0], range[1]] : [range[1], range[0]]
      if (b - a > MAX_RANGE) out.push(a, b)
      else for (let n = a; n <= b; n++) out.push(n)
    } else if (range.length === 1 && Number.isFinite(range[0])) {
      out.push(range[0])
    }
  }
  return out
}

/** Numbers referenced by one marker group, de-duplicated in order of appearance. */
export function groupNumbers(raw: string): number[] {
  const nums: number[] = []
  for (const m of raw.matchAll(SINGLE)) {
    const inner = m[0].slice(1, -1)
    for (const n of expandMarker(inner)) if (n > 0 && !nums.includes(n)) nums.push(n)
  }
  return nums
}

/**
 * Split text into plain-text and citation segments.
 * When `known` is given, numbers outside it are dropped; a group with no known numbers stays text,
 * so "[2026]" or an unknown "[9]" is never turned into a chip that leads nowhere.
 */
export function splitCitations(text: string, known?: (n: number) => boolean): Segment[] {
  const out: Segment[] = []
  let last = 0
  for (const m of text.matchAll(GROUP)) {
    const idx = m.index ?? 0
    const nums = groupNumbers(m[0]).filter((n) => (known ? known(n) : true))
    if (nums.length === 0) continue
    if (idx > last) pushText(out, text.slice(last, idx))
    out.push({ type: 'cite', nums, raw: m[0] })
    last = idx + m[0].length
  }
  if (last < text.length) pushText(out, text.slice(last))
  return out
}

function pushText(out: Segment[], value: string) {
  const prev = out[out.length - 1]
  if (prev && prev.type === 'text') prev.value += value
  else out.push({ type: 'text', value })
}

/**
 * Excerpts are raw document text: drop the heading markers ("## Purpose") for display.
 * Applied to each run after the highlight offsets were used, so the highlight is unaffected.
 */
export function plainExcerpt(text: string): string {
  return text.replace(/(^|\s)#{1,6}\s+/g, '$1')
}

/** Remove all markers, for copying an answer as plain text. */
export function stripCitations(text: string): string {
  return text
    .replace(GROUP, '')
    .replace(/[ \t]+([.,;:!?])/g, '$1')
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/[ \t]+$/gm, '')
}

/** Numbers cited anywhere in the text, in first-appearance order. */
export function citedNumbers(text: string): number[] {
  const nums: number[] = []
  for (const seg of splitCitations(text)) if (seg.type === 'cite') for (const n of seg.nums) if (!nums.includes(n)) nums.push(n)
  return nums
}

/**
 * Split an excerpt into plain and highlighted runs from `[start, end]` offsets.
 * Offsets outside the text or overlapping each other are clamped rather than trusted.
 */
export function highlightRuns(text: string, ranges: number[][] | null | undefined): { text: string; hit: boolean }[] {
  const clean = (ranges ?? [])
    .filter((r) => Array.isArray(r) && r.length >= 2 && Number.isFinite(r[0]) && Number.isFinite(r[1]))
    .map(([a, b]) => [Math.max(0, Math.min(a, text.length)), Math.max(0, Math.min(b, text.length))] as [number, number])
    .filter(([a, b]) => b > a)
    .sort((x, y) => x[0] - y[0])
  const out: { text: string; hit: boolean }[] = []
  let pos = 0
  for (const [a, b] of clean) {
    const start = Math.max(a, pos)
    if (b <= start) continue
    if (start > pos) out.push({ text: text.slice(pos, start), hit: false })
    out.push({ text: text.slice(start, b), hit: true })
    pos = b
  }
  if (pos < text.length) out.push({ text: text.slice(pos), hit: false })
  return out
}
