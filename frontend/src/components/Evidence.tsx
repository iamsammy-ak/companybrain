import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, FileText } from 'lucide-react'
import { highlightRuns, plainExcerpt } from '../lib/citations'
import { cn } from '../lib/format'
import { passageUrl } from '../lib/records'

interface EvidenceQuoteProps {
  /** The excerpt, exactly as the API returned it. */
  text: string
  documentId?: string | null
  documentTitle?: string | null
  start?: number | null
  end?: number | null
  /** A ready-made link from the API; wins over the one built from the offsets. */
  url?: string | null
  highlights?: number[][] | null
  meta?: ReactNode
  className?: string
  clamp?: boolean
}

/**
 * A source excerpt with a link that opens the document at that passage.
 * Used wherever the product shows evidence: insights, graph edges, decisions, meeting reports, expertise.
 */
export function EvidenceQuote({ text, documentId, documentTitle, start, end, url, highlights, meta, className, clamp }: EvidenceQuoteProps) {
  const href = url ?? (documentId ? passageUrl(documentId, start, end) : null)
  const runs = highlights && highlights.length > 0 ? highlightRuns(text, highlights) : null
  return (
    <figure className={cn('rounded-lg border border-line bg-sunken/50', className)} data-testid="evidence">
      <blockquote className={cn('border-l-2 border-blue/60 px-3 py-2 text-[13px] leading-relaxed text-fg-2 [overflow-wrap:anywhere]', clamp && 'line-clamp-4')}>
        {runs
          ? runs.map((run, i) =>
              run.hit ? (
                <mark key={i} className="passage">
                  {plainExcerpt(run.text)}
                </mark>
              ) : (
                <span key={i}>{plainExcerpt(run.text)}</span>
              ),
            )
          : plainExcerpt(text)}
      </blockquote>
      {(href || meta) && (
        <figcaption className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-line px-3 py-1.5 text-xs text-fg-3">
          {href ? (
            <Link to={href} className="inline-flex min-w-0 items-center gap-1.5 text-blue hover:underline">
              <FileText className="h-3.5 w-3.5 shrink-0" aria-hidden />
              <span className="truncate">{documentTitle || 'Open the source'}</span>
              <ArrowUpRight className="h-3 w-3 shrink-0" aria-hidden />
            </Link>
          ) : (
            <span />
          )}
          {meta && <span className="shrink-0">{meta}</span>}
        </figcaption>
      )}
    </figure>
  )
}
