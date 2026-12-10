import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUp, History, Lock, MessageSquarePlus, Trash2 } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { Answer, Conversation, ConversationSummary, Suggestions } from '../../api/types'
import { BrandMark } from '../../components/Wordmark'
import { ConfirmDialog, SidePanel, useToast } from '../../components/ui/overlay'
import { Button, IconButton, Skeleton, Spinner } from '../../components/ui/primitives'
import { ErrorState } from '../../components/ui/states'
import { cn, relativeTime } from '../../lib/format'
import { useDocumentTitle, useMediaQuery } from '../../lib/hooks'
import { useSession } from '../../state/session'
import { AnswerView } from './AnswerView'

/* ---------------------------------------------------------------- Composer */

function Composer({ onAsk, busy, large, placeholder, autoFocus }: { onAsk: (question: string) => void; busy: boolean; large?: boolean; placeholder: string; autoFocus?: boolean }) {
  const [text, setText] = useState('')
  const ref = useRef<HTMLTextAreaElement>(null)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`
  }, [text])

  const submit = () => {
    const question = text.trim()
    if (!question || busy) return
    onAsk(question)
    setText('')
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
      className={cn(
        'group relative rounded-2xl border border-line-strong bg-panel transition-shadow focus-within:border-violet/60 focus-within:shadow-glow',
        large ? 'p-2' : 'p-1.5',
      )}
    >
      <label htmlFor="ask-input" className="sr-only">
        Ask a question about the company
      </label>
      <textarea
        id="ask-input"
        ref={ref}
        rows={large ? 2 : 1}
        value={text}
        autoFocus={autoFocus}
        maxLength={2000}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            submit()
          }
        }}
        placeholder={placeholder}
        className={cn('block w-full resize-none bg-transparent pr-14 text-fg outline-none placeholder:text-fg-3', large ? 'min-h-[64px] px-3.5 py-3 text-[17px] leading-relaxed' : 'px-3 py-2.5 text-[15px]')}
      />
      <button
        type="submit"
        disabled={busy || !text.trim()}
        aria-label="Ask"
        className={cn(
          'brand-gradient absolute flex items-center justify-center rounded-xl text-white transition-opacity disabled:opacity-35',
          large ? 'bottom-3 right-3 h-10 w-10' : 'bottom-2 right-2 h-9 w-9',
        )}
      >
        {busy ? <Spinner className="text-white" label="Answering" /> : <ArrowUp className="h-5 w-5" aria-hidden />}
      </button>
    </form>
  )
}

/* ----------------------------------------------------------------- History */

function HistoryList({ activeId, onPick }: { activeId?: string; onPick?: () => void }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const [removing, setRemoving] = useState<ConversationSummary | null>(null)
  const list = useQuery({ queryKey: ['conversations'], queryFn: () => api.get<ConversationSummary[]>('/api/conversations') })
  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`/api/conversations/${id}`),
    onSuccess: (_, id) => {
      void queryClient.invalidateQueries({ queryKey: ['conversations'] })
      queryClient.removeQueries({ queryKey: ['conversation', id] })
      setRemoving(null)
      toast.ok('Conversation deleted')
      if (id === activeId) navigate('/ask')
    },
    onError: (e) => toast.error('Could not delete the conversation', errorMessage(e)),
  })

  return (
    <div className="flex h-full flex-col">
      <div className="p-3">
        <Link
          to="/ask"
          onClick={onPick}
          className="flex h-9 items-center justify-center gap-2 rounded-lg border border-line-strong bg-raised text-sm font-medium text-fg transition-colors hover:border-violet/50"
        >
          <MessageSquarePlus className="h-4 w-4 text-violet" aria-hidden />
          New question
        </Link>
      </div>
      <p className="px-4 pb-1.5 text-xs font-medium text-fg-3">Your conversations</p>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {list.isPending && (
          <div className="space-y-2 px-2" role="status" aria-label="Loading conversations">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        )}
        {list.isError && <p className="px-2 text-[13px] text-danger">{errorMessage(list.error)}</p>}
        {list.data && list.data.length === 0 && <p className="px-2 text-[13px] leading-relaxed text-fg-3">Questions you ask are kept here, visible only to you.</p>}
        <ul className="space-y-0.5">
          {list.data?.map((c) => (
            <li key={c.id} className="group relative">
              <Link
                to={`/ask/${c.id}`}
                onClick={onPick}
                aria-current={c.id === activeId ? 'page' : undefined}
                className={cn('block rounded-lg py-2 pl-2.5 pr-9 transition-colors', c.id === activeId ? 'bg-raised' : 'hover:bg-raised/60')}
              >
                <span className={cn('line-clamp-2 text-[13px] leading-snug', c.id === activeId ? 'text-fg' : 'text-fg-2')}>{c.title}</span>
                <span className="mt-0.5 block text-2xs text-fg-3">
                  {relativeTime(c.updated_at)} · {c.questions} {c.questions === 1 ? 'question' : 'questions'}
                </span>
              </Link>
              <IconButton label={`Delete conversation: ${c.title}`} size="sm" className="absolute right-1.5 top-1.5 opacity-0 focus-visible:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100" onClick={() => setRemoving(c)}>
                <Trash2 className="h-3.5 w-3.5" />
              </IconButton>
            </li>
          ))}
        </ul>
      </div>
      {removing && (
        <ConfirmDialog
          title="Delete this conversation?"
          body={<>"{removing.title}" and its answers are removed from your history. The documents it cited are not affected.</>}
          confirmLabel="Delete conversation"
          danger
          busy={remove.isPending}
          onConfirm={() => remove.mutate(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  )
}

/* ------------------------------------------------------------------- Page */

function PendingTurn({ question }: { question: string }) {
  return (
    <div className="cq" data-testid="pending-answer" role="status" aria-label="Answering">
      <h2 className="max-w-3xl text-[22px] font-semibold leading-snug tracking-[-0.02em] text-fg sm:text-[26px]">{question}</h2>
      <div className="answer-grid mt-5">
        <div className="space-y-3">
          <p className="flex items-center gap-2 text-[13px] text-fg-3">
            <Spinner /> Searching the documents and records you may open
          </p>
          <Skeleton className="h-4 w-11/12" />
          <Skeleton className="h-4 w-10/12" />
          <Skeleton className="h-4 w-9/12" />
          <Skeleton className="h-4 w-7/12" />
        </div>
        <div className="space-y-2">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      </div>
    </div>
  )
}

export function AskPage() {
  const { conversationId } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { me } = useSession()
  const wide = useMediaQuery('(min-width: 1024px)')
  const [historyOpen, setHistoryOpen] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  useDocumentTitle('Ask CompanyBrain')

  const conversation = useQuery({
    queryKey: ['conversation', conversationId],
    queryFn: () => api.get<Conversation>(`/api/conversations/${conversationId}`),
    enabled: Boolean(conversationId),
    staleTime: Infinity,
  })
  const suggestions = useQuery({ queryKey: ['ask', 'suggestions'], queryFn: () => api.get<Suggestions>('/api/ask/suggestions'), staleTime: 5 * 60_000, enabled: !conversationId })

  const ask = useMutation({
    mutationFn: (question: string) => api.post<Answer>('/api/ask', { question, conversation_id: conversationId ?? null }),
    onSuccess: (answer) => {
      const id = answer.conversation_id
      if (!id) return
      queryClient.setQueryData<Conversation>(['conversation', id], (old) => {
        const base: Conversation = old ?? { id, title: answer.question, created_at: answer.created_at, updated_at: answer.created_at, messages: [] }
        return {
          ...base,
          updated_at: answer.created_at,
          messages: [
            ...base.messages,
            { id: `${answer.message_id}-q`, role: 'user', content: answer.question, created_at: answer.created_at },
            { id: answer.message_id ?? `${id}-${base.messages.length}`, role: 'assistant', content: answer.answer, answer, created_at: answer.created_at },
          ],
        }
      })
      void queryClient.invalidateQueries({ queryKey: ['conversations'] })
      if (id !== conversationId) navigate(`/ask/${id}`, { replace: true })
    },
  })
  const askQuestion = ask.mutate
  const resetAsk = ask.reset

  // "Investigate" on an insight (and other deep links) arrive as /ask?q=...: run the question once.
  const ran = useRef<string | null>(null)
  const prefilled = params.get('q')
  useEffect(() => {
    if (!prefilled || ran.current === prefilled) return
    ran.current = prefilled
    setParams({}, { replace: true })
    askQuestion(prefilled)
  }, [prefilled, setParams, askQuestion])

  useEffect(() => {
    resetAsk()
  }, [conversationId, resetAsk])

  const answers = (conversation.data?.messages ?? []).map((m) => m.answer).filter((a): a is Answer => Boolean(a))
  const count = answers.length
  useEffect(() => {
    // Bring the newest turn to the top of the view, so the question and the start of its answer are what is read first.
    if (count > 0 || ask.isPending) endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [count, ask.isPending])

  const onAsk = useCallback((question: string) => askQuestion(question), [askQuestion])
  const empty = !conversationId && !ask.isPending && !ask.isError

  return (
    <div className="flex min-h-[calc(100vh-56px)]">
      {wide && (
        <aside className="sticky top-14 h-[calc(100vh-56px)] w-[236px] shrink-0 border-r border-line bg-panel/40" aria-label="Conversation history">
          <HistoryList activeId={conversationId} />
        </aside>
      )}
      {!wide && historyOpen && (
        <SidePanel label="Conversation history" title="Conversation history" side="left" width="max-w-[320px]" onClose={() => setHistoryOpen(false)}>
          <HistoryList activeId={conversationId} onPick={() => setHistoryOpen(false)} />
        </SidePanel>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {!wide && (
          <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-2">
            <Button size="sm" variant="ghost" icon={<History className="h-4 w-4" />} onClick={() => setHistoryOpen(true)}>
              History
            </Button>
            {conversationId && (
              <Link to="/ask" className="inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[13px] font-medium text-fg-2 hover:bg-raised hover:text-fg">
                <MessageSquarePlus className="h-4 w-4" aria-hidden />
                New question
              </Link>
            )}
          </div>
        )}

        {empty ? (
          <div className="relative flex flex-1 flex-col items-center px-4 pb-16 pt-[9vh] sm:px-8">
            <div
              aria-hidden
              className="pointer-events-none absolute inset-x-0 top-0 h-[420px]"
              style={{ background: 'radial-gradient(640px 300px at 50% 0%, rgb(108 92 231 / 0.16), transparent 70%)' }}
            />
            <div className="relative w-full max-w-[760px]">
              <div className="flex flex-col items-center text-center">
                <BrandMark size={44} />
                <h1 className="mt-5 text-[28px] font-semibold leading-tight tracking-[-0.025em] text-fg sm:text-[36px]">Ask {me.company.name} anything</h1>
                <p className="mt-2.5 max-w-xl text-[15px] leading-relaxed text-fg-3">Answers come only from documents and records you may open, and every sentence cites its source.</p>
              </div>
              <div className="mt-8">
                <Composer onAsk={onAsk} busy={ask.isPending} large autoFocus={wide} placeholder="Ask about a policy, a decision, a project, a supplier, a person" />
                <p className="mt-3 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-center text-xs text-fg-3" data-testid="engine-note">
                  <Lock className="h-3 w-3" aria-hidden />
                  <span>
                    Searching as {me.user.name} ({me.user.role_label})
                  </span>
                  <span aria-hidden>·</span>
                  <span>{me.engine.answer_label}</span>
                </p>
              </div>

              <section className="mt-10" aria-label="Suggested questions">
                <h2 className="mb-3 text-xs font-medium text-fg-3">Try one of these</h2>
                {suggestions.isPending && (
                  <div className="grid gap-2 sm:grid-cols-2" role="status" aria-label="Loading suggestions">
                    {Array.from({ length: 6 }, (_, i) => (
                      <Skeleton key={i} className="h-12 rounded-xl" />
                    ))}
                  </div>
                )}
                {suggestions.isError && <p className="text-[13px] text-fg-3">Suggestions could not be loaded. You can still type a question.</p>}
                {suggestions.data && suggestions.data.questions.length === 0 && <p className="text-[13px] text-fg-3">No suggestions for this company yet. Upload documents, then ask about them.</p>}
                {suggestions.data && (
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {suggestions.data.questions.map((q) => (
                      <li key={q}>
                        <button
                          type="button"
                          onClick={() => onAsk(q)}
                          className="flex h-full w-full items-center rounded-xl border border-line bg-panel px-3.5 py-3 text-left text-[13.5px] leading-snug text-fg-2 transition-colors hover:border-violet/50 hover:bg-raised hover:text-fg"
                        >
                          {q}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          </div>
        ) : (
          <>
            <div className="flex-1 px-4 py-8 sm:px-7">
              <div className="mx-auto w-full max-w-[1180px] space-y-12">
                {conversationId && conversation.isPending && (
                  <div className="space-y-3" role="status" aria-label="Loading conversation">
                    <Skeleton className="h-8 w-2/3" />
                    <Skeleton className="h-4 w-11/12" />
                    <Skeleton className="h-4 w-10/12" />
                    <Skeleton className="h-4 w-8/12" />
                  </div>
                )}
                {conversation.isError && <ErrorState error={conversation.error} what="This conversation" backTo="/ask" backLabel="Ask a new question" onRetry={() => void conversation.refetch()} />}
                {answers.map((answer, index) => (
                  <div key={answer.message_id ?? index} ref={index === answers.length - 1 && !ask.isPending ? endRef : undefined} className={cn('scroll-mt-20', index > 0 && 'border-t border-line pt-12')}>
                    <AnswerView answer={answer} onFollowUp={onAsk} busy={ask.isPending} />
                  </div>
                ))}
                {ask.isPending && (
                  <div ref={endRef} className={cn('scroll-mt-20', answers.length > 0 && 'border-t border-line pt-12')}>
                    <PendingTurn question={ask.variables ?? ''} />
                  </div>
                )}
                {ask.isError && (
                  <div className="rounded-xl border border-danger/30 bg-danger/5 p-4" role="alert">
                    <p className="text-sm font-medium text-fg">The question could not be answered</p>
                    <p className="mt-1 text-[13px] text-fg-2">{errorMessage(ask.error)}</p>
                    <Button className="mt-3" size="sm" onClick={() => ask.variables && onAsk(ask.variables)}>
                      Ask again
                    </Button>
                  </div>
                )}
              </div>
            </div>
            {!conversation.isError && (
              <div className="sticky bottom-0 z-10 border-t border-line bg-bg/90 px-4 py-3 backdrop-blur-md sm:px-8">
                <div className="mx-auto w-full max-w-[860px]">
                  <Composer onAsk={onAsk} busy={ask.isPending} placeholder="Ask a follow-up" />
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
