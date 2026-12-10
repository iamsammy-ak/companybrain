import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUpRight, Building2, Check, ChevronDown, Copy, Cpu, FileSearch, FileText, FolderKanban, Gavel, Info, ListChecks, SearchX, ShieldCheck, Sparkles, UserRound, Users, type LucideIcon } from 'lucide-react'
import type { Answer, Citation, TraceAnswer, TracePermission, TraceRetrieval, TraceUnderstanding } from '../../api/types'
import { ConfidenceBadge, SimulatedBadge, SupersededBadge } from '../../components/badges'
import { CitedMarkdown } from '../../components/CitedMarkdown'
import { Badge, Button, EntityChip } from '../../components/ui/primitives'
import { highlightRuns, plainExcerpt, stripCitations } from '../../lib/citations'
import { cn, formatDate, formatDuration, formatNumber, formatPercent, humanize } from '../../lib/format'
import { graphUrl, recordUrl } from '../../lib/records'

export function citationHref(c: Citation): string | null {
  if (c.kind === 'document' && c.url) return c.url
  if (c.record) return recordUrl(c.record.type, c.record.id)
  return c.url ?? (c.document_id ? `/documents/${c.document_id}` : null)
}

/* ---------------------------------------------------------------- Sources */

function SourceCard({ citation, active, onHover, onOpen }: { citation: Citation; active: boolean; onHover: (n: number | null) => void; onOpen: (c: Citation) => void }) {
  const runs = highlightRuns(citation.excerpt, citation.highlights)
  const href = citationHref(citation)
  const where = [citation.page !== null && citation.page !== undefined ? `${humanize(citation.page_unit ?? 'page')} ${citation.page}` : null, citation.section && citation.section !== citation.title ? citation.section : null].filter(Boolean).join(' · ')
  const isRecord = citation.kind === 'record'
  return (
    <li>
      <button
        type="button"
        data-testid="source-card"
        data-source-n={citation.n}
        disabled={!href}
        onClick={() => onOpen(citation)}
        onMouseEnter={() => onHover(citation.n)}
        onMouseLeave={() => onHover(null)}
        onFocus={() => onHover(citation.n)}
        onBlur={() => onHover(null)}
        className={cn(
          'group block w-full rounded-xl border bg-panel p-3 text-left transition-colors',
          active ? 'border-violet/70 bg-violet/[0.07]' : 'border-line hover:border-line-strong hover:bg-raised/50',
        )}
      >
        <span className="flex items-start gap-2.5">
          <span className={cn('tabular mt-0.5 flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md px-1 text-[11px] font-semibold', active ? 'bg-violet-solid text-white' : 'bg-violet/15 text-violet')}>{citation.n}</span>
          <span className="min-w-0 flex-1">
            <span className="flex items-start justify-between gap-2">
              <span className="text-[13px] font-medium leading-snug text-fg [overflow-wrap:anywhere]">{citation.title}</span>
              <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-fg-3 group-hover:text-violet" aria-hidden />
            </span>
            <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <Badge tone={isRecord ? 'blue' : 'neutral'}>{citation.doc_type_label || (isRecord ? 'Record' : 'Document')}</Badge>
              {citation.department && <Badge>{citation.department}</Badge>}
              {citation.superseded && <SupersededBadge by={citation.superseded_by?.title} />}
              {citation.simulated && <SimulatedBadge />}
            </span>
            <span className="mt-1.5 block text-xs text-fg-3">
              {[citation.owner?.name, citation.date ? formatDate(citation.date) : null, citation.version && citation.version > 1 ? `Version ${citation.version}` : null].filter(Boolean).join(' · ')}
            </span>
            {where && <span className="mt-0.5 block truncate text-xs text-fg-3">{where}</span>}
          </span>
        </span>
        {citation.excerpt && (
          <span className="mt-2.5 line-clamp-5 block border-l-2 border-blue/50 pl-2.5 text-[12.5px] leading-relaxed text-fg-3 [overflow-wrap:anywhere]">
            {runs.map((run, i) =>
              run.hit ? (
                <mark key={i} className="passage">
                  {plainExcerpt(run.text)}
                </mark>
              ) : (
                <span key={i}>{plainExcerpt(run.text)}</span>
              ),
            )}
          </span>
        )}
        {citation.superseded && citation.superseded_by && <span className="mt-2 block text-xs text-warn">A newer version exists: {citation.superseded_by.title}</span>}
      </button>
    </li>
  )
}

export function SourcesRail({ citations, active, onHover, onOpen }: { citations: Citation[]; active: number | null; onHover: (n: number | null) => void; onOpen: (c: Citation) => void }) {
  const documents = new Set(citations.map((c) => c.document_id ?? `${c.record?.type}:${c.record?.id}`)).size
  return (
    <section aria-label="Sources" data-testid="sources-rail">
      <div className="mb-2.5 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-fg">Sources</h3>
        <span className="tabular text-xs text-fg-3">
          {citations.length} cited {citations.length === 1 ? 'passage' : 'passages'} from {documents} {documents === 1 ? 'source' : 'sources'}
        </span>
      </div>
      <ol className="space-y-2">
        {citations.map((c) => (
          <SourceCard key={c.n} citation={c} active={active === c.n} onHover={onHover} onOpen={onOpen} />
        ))}
      </ol>
    </section>
  )
}

/* --------------------------------------------------- How this was answered */

const STEP_ICON: Record<string, LucideIcon> = { understanding: Sparkles, retrieval: FileSearch, permission: ShieldCheck, answer: ListChecks }
const STEP_UNIT: Record<string, [string, string]> = {
  understanding: ['entity recognised', 'entities recognised'],
  retrieval: ['candidate passage', 'candidate passages'],
  permission: ['document you may open', 'documents you may open'],
  answer: ['citation checked', 'citations checked'],
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[108px_minmax(0,1fr)] gap-3 py-1.5 text-[13px]">
      <dt className="text-fg-3">{label}</dt>
      <dd className="min-w-0 text-fg-2 [overflow-wrap:anywhere]">{children}</dd>
    </div>
  )
}

function Terms({ items, tone }: { items: string[] | undefined; tone?: 'ok' | 'warn' }) {
  if (!items || items.length === 0) return <span className="text-fg-3">None</span>
  return (
    <span className="flex flex-wrap gap-1">
      {items.map((t) => (
        <span key={t} className={cn('rounded border px-1.5 py-0.5 font-mono text-xs', tone === 'warn' ? 'border-warn/30 text-warn' : tone === 'ok' ? 'border-ok/25 text-ok' : 'border-line-strong text-fg-2')}>
          {t}
        </span>
      ))}
    </span>
  )
}

export function HowAnswered({ answer }: { answer: Answer }) {
  const [open, setOpen] = useState(false)
  const trace = answer.trace
  const understanding = trace.understanding as TraceUnderstanding
  const retrieval = trace.retrieval as TraceRetrieval
  const permission = trace.permission as TracePermission
  const composed = trace.answer as TraceAnswer

  return (
    <section className="cq rounded-xl border border-line bg-panel" data-testid="how-answered" aria-label="How this was answered">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 pt-3.5">
        <h3 className="text-sm font-semibold text-fg">How this was answered</h3>
        <span className="tabular text-xs text-fg-3">{formatDuration(trace.timing_ms)}</span>
      </div>
      <ol className="steps-grid gap-x-4 px-4 pb-1 pt-3">
        {trace.steps.map((step, index) => {
          const Icon = STEP_ICON[step.key] ?? Cpu
          const unit = STEP_UNIT[step.key]
          return (
            <li key={step.key} data-testid={`trace-step-${step.key}`} className="relative min-w-0 pb-3.5">
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-raised text-violet">
                  <Icon className="h-3.5 w-3.5" aria-hidden />
                </span>
                <span className="h-px flex-1 bg-gradient-to-r from-line-strong to-transparent" aria-hidden />
              </div>
              <p className="mt-2 text-xs text-fg-3">
                Step {index + 1} · {step.title}
              </p>
              <p className="mt-0.5 text-[13px] text-fg">
                <span className="tabular text-lg font-semibold">{formatNumber(step.count)}</span>{' '}
                <span className="text-fg-2">{unit ? unit[step.count === 1 ? 0 : 1] : ''}</span>
              </p>
              <p className="mt-1 text-xs leading-relaxed text-fg-3">{step.detail}</p>
            </li>
          )
        })}
      </ol>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 rounded-b-xl border-t border-line px-4 py-2.5 text-left text-[13px] text-fg-2 hover:bg-raised/50 hover:text-fg"
      >
        {open ? 'Hide the retrieval trace' : 'Show the retrieval trace'}
        <ChevronDown className={cn('h-4 w-4 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div className="trace-grid gap-x-8 gap-y-5 border-t border-line px-4 py-4">
          <div>
            <h4 className="mb-1 text-xs font-semibold text-fg">Understanding</h4>
            <dl className="divide-y divide-line/60">
              <Row label="Question type">{understanding.question_type_label ?? humanize(answer.question_type)}</Row>
              <Row label="Entities">
                {understanding.entities && understanding.entities.length > 0 ? understanding.entities.map((e) => `${e.name} (${humanize(e.type).toLowerCase()})`).join(', ') : <span className="text-fg-3">None recognised</span>}
              </Row>
              {understanding.departments && understanding.departments.length > 0 && <Row label="Departments">{understanding.departments.join(', ')}</Row>}
              {understanding.time?.label && (
                <Row label="Time">
                  {understanding.time.label}
                  {understanding.time.start && understanding.time.end ? ` (${formatDate(understanding.time.start)} to ${formatDate(understanding.time.end)})` : ''}
                </Row>
              )}
              <Row label="Search terms">
                <Terms items={understanding.keywords} />
              </Row>
              {understanding.used_previous_turn && <Row label="Follow-up">Resolved with the previous question in this conversation</Row>}
              {understanding.wants_latest && <Row label="Version">Prefers the current version; superseded versions are demoted</Row>}
            </dl>
          </div>
          <div>
            <h4 className="mb-1 text-xs font-semibold text-fg">Permission filter</h4>
            <dl className="divide-y divide-line/60">
              <Row label="Searched as">
                {permission.user} ({permission.role_label}
                {permission.department ? `, ${permission.department}` : ''})
              </Row>
              <Row label="Searchable">
                {formatNumber(permission.searchable_documents)} documents, {formatNumber(retrieval.searchable_passages)} passages
              </Row>
            </dl>
            {permission.note && <p className="mt-2 text-xs leading-relaxed text-fg-3">{permission.note}</p>}
          </div>
          <div>
            <h4 className="mb-1 text-xs font-semibold text-fg">Retrieval</h4>
            <dl className="divide-y divide-line/60">
              <Row label="Engine">{answer.engine.retrieval_label}</Row>
              <Row label="Candidates">
                {formatNumber(retrieval.candidates)} passages scored, {formatNumber(retrieval.passages_kept)} kept from {formatNumber(retrieval.documents_kept)} documents
              </Row>
              {typeof retrieval.evidence_coverage === 'number' && <Row label="Term coverage">{formatPercent(retrieval.evidence_coverage)}</Row>}
              <Row label="Matched">
                <Terms items={retrieval.matched_terms} tone="ok" />
              </Row>
              {retrieval.missing_terms && retrieval.missing_terms.length > 0 && (
                <Row label="Not found">
                  <Terms items={retrieval.missing_terms} tone="warn" />
                </Row>
              )}
              {retrieval.unknown_terms && retrieval.unknown_terms.length > 0 && (
                <Row label="In no document">
                  <Terms items={retrieval.unknown_terms} tone="warn" />
                  <span className="mt-1 block text-xs text-fg-3">No passage you may open contains these words in any form.</span>
                </Row>
              )}
              {retrieval.boosts && retrieval.boosts.length > 0 && <Row label="Ranking boosts">{retrieval.boosts.join('; ')}</Row>}
            </dl>
          </div>
          <div>
            <h4 className="mb-1 text-xs font-semibold text-fg">Answer</h4>
            <dl className="divide-y divide-line/60">
              <Row label="Engine">{answer.engine.answer_label}</Row>
              <Row label="Strategy">{composed.strategy ? humanize(composed.strategy.replace(':', ': ')) : ''}</Row>
              <Row label="Sentences">
                {formatNumber(composed.sentences)} written, {formatNumber(composed.cited_sentences)} cited, {formatNumber(composed.dropped_sentences)} dropped by the citation check
              </Row>
              {composed.abstain_reason && <Row label="Not answered">{composed.abstain_reason}</Row>}
              {composed.model_note && <Row label="Model">{composed.model_note}</Row>}
              {composed.notes && composed.notes.length > 0 && <Row label="Notes">{composed.notes.join(" ")}</Row>}
              <Row label="Confidence">
                {humanize(answer.confidence.label)} ({answer.confidence.score.toFixed(2)}). {answer.confidence.basis}
              </Row>
            </dl>
          </div>
          {retrieval.top_passages && retrieval.top_passages.length > 0 && (
            <div className="col-span-full min-w-0">
              <h4 className="mb-2 text-xs font-semibold text-fg">Top passages after ranking</h4>
              <div className="overflow-x-auto rounded-lg border border-line">
                <table className="w-full min-w-[400px] text-left text-xs">
                  <thead className="text-fg-3">
                    <tr className="border-b border-line">
                      <th className="px-3 py-2 font-medium">Document</th>
                      <th className="px-3 py-2 font-medium">Why it ranked</th>
                      <th className="px-3 py-2 text-right font-medium">Score</th>
                      <th className="whitespace-nowrap px-3 py-2 font-medium">Used</th>
                    </tr>
                  </thead>
                  <tbody>
                    {retrieval.top_passages.map((p, i) => (
                      <tr key={`${p.document_id}-${i}`} className="border-b border-line/60 last:border-0">
                        <td className="px-3 py-2 text-fg-2">
                          {p.title}
                          {p.superseded && <span className="ml-1.5 text-warn">(superseded)</span>}
                          {p.section && p.section !== p.title && <span className="block text-fg-3">{p.section}</span>}
                        </td>
                        <td className="px-3 py-2 text-fg-3">{p.reasons && p.reasons.length > 0 ? p.reasons.join('; ') : 'Text match'}</td>
                        <td className="tabular px-3 py-2 text-right text-fg-2">{p.score.toFixed(2)}</td>
                        <td className="whitespace-nowrap px-3 py-2">{p.cited ? <Badge tone="violet">Cited</Badge> : <span className="text-fg-3">Not cited</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

/* ----------------------------------------------------------------- Related */

function RelatedChips({ answer }: { answer: Answer }) {
  const r = answer.related
  const total = r.people.length + r.projects.length + r.decisions.length + r.meetings.length + r.organisations.length + r.documents.length
  if (total === 0) return null
  return (
    <section aria-label="Related" data-testid="related">
      <h3 className="mb-2 text-xs font-medium text-fg-3">Related</h3>
      <div className="flex flex-wrap gap-1.5">
        {r.people.map((p) => (
          <EntityChip key={p.id} to={`/people/${p.id}`} icon={<UserRound className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={[p.title, p.department].filter(Boolean).join(', ')}>
            {p.name}
          </EntityChip>
        ))}
        {r.projects.map((p) => (
          <EntityChip key={p.id} to={`/projects/${p.id}`} icon={<FolderKanban className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
            {p.name}
          </EntityChip>
        ))}
        {r.decisions.map((d) => (
          <EntityChip key={d.id} to={`/decisions/${d.id}`} icon={<Gavel className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={d.date ? formatDate(d.date) : undefined}>
            {d.title}
          </EntityChip>
        ))}
        {r.meetings.map((m) => (
          <EntityChip key={m.id} to={`/meetings/${m.id}`} icon={<Users className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={m.date ? formatDate(m.date) : undefined}>
            {m.title}
          </EntityChip>
        ))}
        {r.organisations.map((o) => (
          <EntityChip key={o.id} to={graphUrl(o.type, o.id)} icon={<Building2 className="h-3.5 w-3.5 text-fg-3" aria-hidden />} title={humanize(o.type)}>
            {o.name}
          </EntityChip>
        ))}
        {r.documents.map((d) => (
          <EntityChip key={d.id} to={`/documents/${d.id}`} icon={<FileText className="h-3.5 w-3.5 text-fg-3" aria-hidden />}>
            {d.title}
          </EntityChip>
        ))}
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ Answer */

export function EngineLine({ answer }: { answer: Pick<Answer, 'engine'> }) {
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-fg-3" data-testid="engine-label">
      <Cpu className="h-3.5 w-3.5 shrink-0 text-violet" aria-hidden />
      <span className="font-medium text-fg-2">{answer.engine.answer_label}</span>
      <span aria-hidden>·</span>
      <span>{answer.engine.retrieval_label}</span>
    </p>
  )
}

/**
 * Notes the answer engine attached to this answer, shown exactly as it sent them (for example that the passages
 * are the closest ones and not a direct answer, or that a known conflict between documents was added).
 */
function AnswerNotes({ answer }: { answer: Answer }) {
  const notes = (answer.trace.answer as TraceAnswer).notes?.filter((n) => n.trim().length > 0) ?? []
  if (notes.length === 0) return null
  return (
    <ul className="space-y-1.5 rounded-lg border border-warn/35 bg-warn/[0.07] px-3.5 py-2.5" data-testid="answer-notes" aria-label="Notes on this answer">
      {notes.map((note) => (
        <li key={note} className="flex items-start gap-2 text-[13px] leading-relaxed text-fg">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn" aria-hidden />
          <span>{note}</span>
        </li>
      ))}
    </ul>
  )
}

export function AnswerView({ answer, onFollowUp, busy }: { answer: Answer; onFollowUp: (question: string) => void; busy: boolean }) {
  const navigate = useNavigate()
  const [active, setActive] = useState<number | null>(null)
  const [copied, setCopied] = useState(false)
  // The API names the kind of reply. Only a reply it calls direct is laid out as the answer; any other tier it
  // may send is shown under its own name as related reading, and a refusal keeps the fixed refusal sentence.
  const tier = answer.tier || 'direct'
  const direct = tier === 'direct'

  const open = useCallback(
    (c: Citation) => {
      const href = citationHref(c)
      if (href) navigate(href)
    },
    [navigate],
  )

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(stripCitations(answer.answer).replace(/\*\*/g, ''))
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setCopied(false)
    }
  }

  return (
    <article className="cq animate-rise-in" data-testid="answer" aria-label={`Answer to: ${answer.question}`}>
      <h2 className="max-w-3xl text-[22px] font-semibold leading-snug tracking-[-0.02em] text-fg sm:text-[26px]">{answer.question}</h2>
      <div className="answer-grid mt-5">
        <div className="min-w-0 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <EngineLine answer={answer} />
            <span className="flex flex-wrap items-center gap-1.5">
              {!direct && !answer.abstained && (
                <span data-testid="answer-tier">
                  <Badge tone="warn">{humanize(tier)}</Badge>
                </span>
              )}
              <ConfidenceBadge label={answer.confidence.label} />
            </span>
          </div>

          {answer.abstained ? (
            <div className="rounded-xl border border-line-strong bg-panel p-5" data-testid="abstained" role="status">
              <div className="flex gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-raised text-fg-3">
                  <SearchX className="h-4 w-4" aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="text-[15px] font-medium leading-relaxed text-fg">{answer.answer}</p>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">
                    Nothing is guessed. The wording is the same whether the information does not exist or sits in documents your role cannot open.
                  </p>
                </div>
              </div>
            </div>
          ) : direct ? (
            <>
              <AnswerNotes answer={answer} />
              <CitedMarkdown content={answer.answer} citations={answer.citations} onOpen={open} onHover={setActive} active={active} />
            </>
          ) : (
            <section className="space-y-3 rounded-xl border border-dashed border-warn/40 bg-panel/60 p-4 sm:p-5" data-testid="related-reading" aria-label={humanize(tier)}>
              <AnswerNotes answer={answer} />
              <div>
                <CitedMarkdown content={answer.answer} citations={answer.citations} onOpen={open} onHover={setActive} active={active} />
              </div>
            </section>
          )}

          {!answer.abstained && (
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="ghost" icon={copied ? <Check className="h-3.5 w-3.5 text-ok" /> : <Copy className="h-3.5 w-3.5" />} onClick={() => void copy()}>
                {copied ? 'Copied' : 'Copy answer'}
              </Button>
              <span className="text-xs text-fg-3">{answer.confidence.basis}</span>
            </div>
          )}

          <RelatedChips answer={answer} />
          <HowAnswered answer={answer} />

          {answer.follow_ups.length > 0 && (
            <section aria-label="Follow-up questions">
              <h3 className="mb-2 text-xs font-medium text-fg-3">Ask next</h3>
              <div className="flex flex-wrap gap-2">
                {answer.follow_ups.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={busy}
                    onClick={() => onFollowUp(q)}
                    className="rounded-full border border-line-strong bg-panel px-3 py-1.5 text-left text-[13px] text-fg-2 transition-colors hover:border-violet/50 hover:text-fg disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>

        {answer.citations.length > 0 && (
          <aside className="answer-aside min-w-0">
            <SourcesRail citations={answer.citations} active={active} onHover={setActive} onOpen={open} />
          </aside>
        )}
      </div>
    </article>
  )
}
