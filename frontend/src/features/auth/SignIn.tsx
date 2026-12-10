import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Quote, ScanSearch, ShieldCheck } from 'lucide-react'
import { api, errorMessage } from '../../api/client'
import type { DemoUser } from '../../api/types'
import { TAGLINE, Wordmark } from '../../components/Wordmark'
import { Avatar, Badge, Skeleton, Spinner } from '../../components/ui/primitives'
import { ErrorState } from '../../components/ui/states'
import { cn } from '../../lib/format'
import { useDocumentTitle } from '../../lib/hooks'

const PROMISES = [
  { icon: Quote, title: 'Every answer cites its source', body: 'Each sentence links to the exact passage of the document or record it came from.' },
  { icon: ShieldCheck, title: 'Permissions come first', body: 'Search runs only over what the signed-in person may open. Nothing else is counted, ranked or hinted at.' },
  { icon: ScanSearch, title: 'It says which engine answered', body: 'Without a language model, answers are extractive and labelled that way.' },
]

export function SignIn({ onSignIn }: { onSignIn: (userId: string) => Promise<void> }) {
  useDocumentTitle('Sign in')
  const users = useQuery({ queryKey: ['auth', 'users'], queryFn: () => api.get<DemoUser[]>('/api/auth/users'), retry: 1 })
  const [pending, setPending] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const choose = async (user: DemoUser) => {
    setPending(user.id)
    setError(null)
    try {
      await onSignIn(user.id)
    } catch (e) {
      setError(errorMessage(e))
      setPending(null)
    }
  }

  return (
    <div className="relative min-h-screen overflow-hidden">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(900px 520px at 12% -10%, rgb(108 92 231 / 0.22), transparent 62%), radial-gradient(760px 480px at 100% 110%, rgb(63 140 255 / 0.14), transparent 60%)',
        }}
      />
      <div className="relative mx-auto grid min-h-screen w-full max-w-[1240px] gap-10 px-5 py-10 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,520px)] lg:items-center lg:gap-16 lg:py-14">
        <section className="max-w-xl">
          <Wordmark size={34} />
          <h1 className="mt-10 text-[34px] font-semibold leading-[1.12] tracking-[-0.03em] text-fg sm:text-[44px]">{TAGLINE}</h1>
          <p className="mt-5 max-w-lg text-base leading-relaxed text-fg-2">
            Documents, meetings, decisions, people and projects in one permission-aware index. Ask in plain language and get an answer you can check.
          </p>
          <ul className="mt-9 space-y-5">
            {PROMISES.map((item) => (
              <li key={item.title} className="flex gap-3.5">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-raised text-violet">
                  <item.icon className="h-4 w-4" aria-hidden />
                </span>
                <span>
                  <span className="block text-sm font-medium text-fg">{item.title}</span>
                  <span className="mt-0.5 block text-[13px] leading-relaxed text-fg-3">{item.body}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="signin-title" className="rounded-2xl border border-line-strong bg-panel/90 p-5 shadow-pop backdrop-blur sm:p-6">
          <h2 id="signin-title" className="text-lg font-semibold text-fg">
            Sign in to the demo
          </h2>
          <p className="mt-1.5 text-[13px] leading-relaxed text-fg-3">
            Demo sign-in has no passwords. Pick a person to see exactly what their role may see. In production, sign-in goes through your identity provider (SSO / OIDC).
          </p>

          {error && (
            <p className="mt-4 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-[13px] text-danger" role="alert">
              {error}
            </p>
          )}

          <div className="mt-4">
            {users.isPending && (
              <div className="space-y-2" role="status" aria-label="Loading demo users">
                {Array.from({ length: 6 }, (_, i) => (
                  <Skeleton key={i} className="h-[62px] w-full rounded-xl" />
                ))}
              </div>
            )}
            {users.isError && <ErrorState error={users.error} onRetry={() => void users.refetch()} compact />}
            {users.data && (
              <ul className="-mr-2 max-h-[min(58vh,560px)] space-y-2 overflow-y-auto pr-2">
                {users.data.map((user) => (
                  <li key={user.id}>
                    <button
                      type="button"
                      disabled={pending !== null}
                      onClick={() => void choose(user)}
                      title={user.description}
                      className={cn(
                        'group flex w-full items-center gap-3 rounded-xl border border-line bg-raised/40 px-3 py-2.5 text-left transition-colors hover:border-violet/50 hover:bg-raised disabled:cursor-wait',
                        pending && pending !== user.id && 'opacity-50',
                      )}
                    >
                      <Avatar name={user.name} size={38} />
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className="text-sm font-medium text-fg">{user.name}</span>
                          <Badge tone={user.role === 'administrator' ? 'violet' : user.role === 'employee' ? 'neutral' : 'blue'}>{user.role_label}</Badge>
                          {user.is_executive && <Badge>Executive</Badge>}
                        </span>
                        <span className="mt-0.5 block truncate text-[13px] text-fg-3">
                          {user.title}, {user.department}
                        </span>
                      </span>
                      {pending === user.id ? <Spinner /> : <ArrowRight className="h-4 w-4 shrink-0 text-fg-3 transition-transform group-hover:translate-x-0.5 group-hover:text-violet" aria-hidden />}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <p className="mt-4 border-t border-line pt-4 text-xs leading-relaxed text-fg-3">NovaTech Solutions, its people, suppliers and documents are fictional demo data.</p>
        </section>
      </div>
    </div>
  )
}
