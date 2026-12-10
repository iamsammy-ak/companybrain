import { memo, useEffect, useMemo, useRef } from 'react'
import type { DocumentText } from '../../api/types'
import { cn, humanize } from '../../lib/format'

export interface TextMark {
  start: number
  end: number
  kind: 'passage' | 'hit'
  /** Position in the hit list, for "current match" styling. */
  index?: number
}

interface Line {
  start: number
  text: string
}
interface Block {
  page: number | null
  lines: Line[]
}

/** Split the extracted text into pages (when the format has them) and lines, keeping character offsets. */
export function buildBlocks(doc: Pick<DocumentText, 'text' | 'pages'>): Block[] {
  const ranges = doc.pages.length > 0 ? doc.pages.map((p) => ({ page: p.page as number | null, start: p.start, end: p.end })) : [{ page: null, start: 0, end: doc.text.length }]
  return ranges.map((range) => {
    const lines: Line[] = []
    let pos = range.start
    for (const text of doc.text.slice(range.start, range.end).split('\n')) {
      lines.push({ start: pos, text })
      pos += text.length + 1
    }
    return { page: range.page, lines }
  })
}

interface Run {
  text: string
  mark: TextMark | null
}

/** Cut one line into plain and marked runs. Marks are absolute offsets into the whole text. */
export function lineRuns(line: Line, marks: TextMark[]): Run[] {
  const lineEnd = line.start + line.text.length
  const inside = marks.filter((m) => m.end > line.start && m.start < lineEnd).sort((a, b) => a.start - b.start || (a.kind === 'passage' ? -1 : 1))
  if (inside.length === 0) return [{ text: line.text, mark: null }]
  // A search hit inside the cited passage wins for its own characters.
  const cuts = new Set<number>([0, line.text.length])
  for (const m of inside) {
    cuts.add(Math.max(0, m.start - line.start))
    cuts.add(Math.min(line.text.length, m.end - line.start))
  }
  const points = [...cuts].sort((a, b) => a - b)
  const runs: Run[] = []
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i]
    const b = points[i + 1]
    if (b <= a) continue
    const abs = line.start + a
    const covering = inside.filter((m) => m.start <= abs && m.end > abs)
    const mark = covering.find((m) => m.kind === 'hit') ?? covering[0] ?? null
    runs.push({ text: line.text.slice(a, b), mark })
  }
  return runs
}

function trimPrefix(runs: Run[], length: number): Run[] {
  let left = length
  const out: Run[] = []
  for (const run of runs) {
    if (left >= run.text.length) {
      left -= run.text.length
      continue
    }
    out.push(left > 0 ? { ...run, text: run.text.slice(left) } : run)
    left = 0
  }
  return out
}

function Runs({ runs, currentHit }: { runs: Run[]; currentHit: number }) {
  return (
    <>
      {runs.map((run, i) =>
        run.mark ? (
          <mark
            key={i}
            className={run.mark.kind === 'passage' ? 'passage' : cn('hit', run.mark.index === currentHit && 'current')}
            data-mark={run.mark.kind}
            data-hit-index={run.mark.kind === 'hit' ? run.mark.index : undefined}
          >
            {run.text}
          </mark>
        ) : (
          <span key={i}>{run.text}</span>
        ),
      )}
    </>
  )
}

interface ViewerProps {
  doc: DocumentText
  passage: [number, number] | null
  hits: { start: number; end: number }[]
  currentHit: number
}

/**
 * The extracted text of a document with page breaks, the cited passage highlighted and search matches marked.
 * Offsets are the ones the API uses (`GET /api/documents/{id}/text`), so a citation lands on its exact characters.
 */
function DocumentViewerImpl({ doc, passage, hits, currentHit }: ViewerProps) {
  const root = useRef<HTMLDivElement>(null)
  const blocks = useMemo(() => buildBlocks(doc), [doc])
  const marks = useMemo<TextMark[]>(() => {
    const out: TextMark[] = hits.map((h, index) => ({ start: h.start, end: h.end, kind: 'hit', index }))
    if (passage) out.push({ start: passage[0], end: passage[1], kind: 'passage' })
    return out
  }, [hits, passage])

  const passageKey = passage ? `${passage[0]}-${passage[1]}` : ''
  useEffect(() => {
    if (!passageKey) return
    const el = root.current?.querySelector('mark[data-mark="passage"]')
    el?.scrollIntoView({ block: 'center', behavior: 'auto' })
  }, [passageKey, doc.document_id])

  useEffect(() => {
    if (currentHit < 0) return
    const el = root.current?.querySelector(`mark[data-hit-index="${currentHit}"]`)
    el?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [currentHit, hits])

  if (!doc.text.trim()) return <p className="py-8 text-center text-sm text-fg-3">No text was extracted from this file.</p>

  return (
    <div ref={root} className="doc-text" data-testid="document-text">
      {blocks.map((block, bi) => (
        <section key={bi} aria-label={block.page !== null ? `${humanize(doc.page_unit)} ${block.page}` : undefined}>
          {block.page !== null && (
            <div className={cn('flex items-center gap-3 text-xs text-fg-3', bi === 0 ? 'mb-4' : 'my-6')} data-testid="page-break">
              <span className="h-px flex-1 bg-line" aria-hidden />
              <span className="tabular rounded-md border border-line bg-raised px-2 py-0.5">
                {humanize(doc.page_unit)} {block.page} of {blocks.length}
              </span>
              <span className="h-px flex-1 bg-line" aria-hidden />
            </div>
          )}
          {block.lines.map((line) => {
            if (line.text.trim() === '') return <div key={line.start} className="h-3" aria-hidden />
            const runs = lineRuns(line, marks)
            const heading = /^(#{1,6})\s+/.exec(line.text)
            if (heading) {
              return (
                <p key={line.start} role="heading" aria-level={Math.min(6, heading[1].length + 2)} className={cn('mb-1 mt-3 font-semibold text-fg', heading[1].length === 1 ? 'text-[16px]' : 'text-[14.5px]')}>
                  <Runs runs={trimPrefix(runs, heading[0].length)} currentHit={currentHit} />
                </p>
              )
            }
            const bullet = /^[-*]\s+/.exec(line.text)
            if (bullet) {
              return (
                <p key={line.start} className="relative pl-4">
                  <span className="absolute left-0.5 top-[0.8em] h-1 w-1 rounded-full bg-fg-3" aria-hidden />
                  <Runs runs={trimPrefix(runs, bullet[0].length)} currentHit={currentHit} />
                </p>
              )
            }
            return (
              <p key={line.start}>
                <Runs runs={runs} currentHit={currentHit} />
              </p>
            )
          })}
        </section>
      ))}
    </div>
  )
}

export const DocumentViewer = memo(DocumentViewerImpl)
