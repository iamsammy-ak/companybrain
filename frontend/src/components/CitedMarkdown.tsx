import { createContext, memo, useContext, useMemo, type ComponentPropsWithoutRef } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Citation } from '../api/types'
import { cn } from '../lib/format'
import { remarkCitations } from '../lib/remarkCitations'

export interface CiteHandlers {
  /** Open the cited source (the document at its highlighted passage, or the record). */
  onOpen: (citation: Citation) => void
  /** Hover or focus: lets the sources rail point at the matching entry. `null` clears it. */
  onHover?: (n: number | null) => void
  active?: number | null
}

interface CiteState extends CiteHandlers {
  byNumber: Map<number, Citation>
}

// The chips read their handlers from context, so hovering one (which changes `active`) re-renders
// the chips in place instead of rebuilding the Markdown tree under the pointer.
const CiteContext = createContext<CiteState | null>(null)

function describe(c: Citation): string {
  const where = [c.doc_type_label, c.department, c.section && c.section !== c.title ? c.section : null].filter(Boolean).join(', ')
  return `Source ${c.n}: ${c.title}${where ? ` (${where})` : ''}. Open the cited passage.`
}

/** A numbered citation chip. Click opens the source; hover highlights it in the sources rail. */
export function CitationChip({ citation, onOpen, onHover, active }: { citation: Citation } & CiteHandlers) {
  return (
    <button
      type="button"
      data-cite-n={citation.n}
      aria-label={describe(citation)}
      title={`${citation.title}${citation.superseded ? ' (superseded version)' : ''}`}
      onClick={() => onOpen(citation)}
      onMouseEnter={() => onHover?.(citation.n)}
      onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(citation.n)}
      onBlur={() => onHover?.(null)}
      className={cn(
        'tabular mx-[2px] inline-flex h-[19px] min-w-[19px] -translate-y-[1px] items-center justify-center rounded-md border px-1 align-middle text-[11px] font-semibold leading-none transition-colors',
        active === citation.n
          ? 'border-violet bg-violet-solid text-white'
          : 'border-violet/35 bg-violet/15 text-violet hover:border-violet hover:bg-violet-solid hover:text-white focus-visible:bg-violet-solid focus-visible:text-white',
      )}
    >
      {citation.n}
    </button>
  )
}

function CiteGroup({ nums }: { nums: number[] }) {
  const state = useContext(CiteContext)
  if (!state) return null
  const items = nums.map((n) => state.byNumber.get(n)).filter((c): c is Citation => Boolean(c))
  if (items.length === 0) return null
  return (
    <span className="whitespace-nowrap" data-testid="cite-group">
      {items.map((c) => (
        <CitationChip key={c.n} citation={c} onOpen={state.onOpen} onHover={state.onHover} active={state.active} />
      ))}
    </span>
  )
}

const COMPONENTS: Components = {
  span({ node: _node, ...props }) {
    const raw = (props as Record<string, unknown>)['data-cite'] ?? (props as Record<string, unknown>).dataCite
    if (typeof raw === 'string') {
      const nums = raw.split(',').map(Number).filter(Number.isFinite)
      return <CiteGroup nums={nums} />
    }
    return <span {...props} />
  },
  a({ node: _node, ...props }) {
    return <a {...props} target="_blank" rel="noopener noreferrer" />
  },
}

const AnswerMarkdown = memo(function AnswerMarkdown({ content, known }: { content: string; known: (n: number) => boolean }) {
  const remarkPlugins = useMemo(() => [remarkGfm, [remarkCitations, { known }]] as NonNullable<ComponentPropsWithoutRef<typeof ReactMarkdown>['remarkPlugins']>, [known])
  return (
    <ReactMarkdown remarkPlugins={remarkPlugins} components={COMPONENTS}>
      {content}
    </ReactMarkdown>
  )
})

interface CitedMarkdownProps extends CiteHandlers {
  content: string
  citations: Citation[]
  className?: string
}

/**
 * Renders an answer as Markdown and turns every `[n]` that matches a citation into a chip.
 * Markers without a matching citation stay as plain text: the UI never invents a source.
 */
export function CitedMarkdown({ content, citations, className, onOpen, onHover, active }: CitedMarkdownProps) {
  const byNumber = useMemo(() => new Map(citations.map((c) => [c.n, c])), [citations])
  const known = useMemo(() => (n: number) => byNumber.has(n), [byNumber])
  const state = useMemo<CiteState>(() => ({ byNumber, onOpen, onHover, active }), [byNumber, onOpen, onHover, active])
  return (
    <div className={cn('prose-answer', className)}>
      <CiteContext.Provider value={state}>
        <AnswerMarkdown content={content} known={known} />
      </CiteContext.Provider>
    </div>
  )
}
