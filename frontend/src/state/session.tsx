import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, UNAUTHENTICATED_EVENT, api } from '../api/client'
import type { CompanyOut, Me } from '../api/types'

interface Session {
  me: Me
  /** Sign in as a demo user (also used by "Switch user"). */
  signIn: (userId: string) => Promise<void>
  signOut: () => Promise<void>
  switchCompany: (companyId: string) => Promise<void>
  createCompany: (name: string) => Promise<CompanyOut>
  refreshMe: () => Promise<void>
}

const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside SessionProvider')
  return value
}

const ME_KEY = ['me'] as const

/** `null` means signed out; the backend decides who the caller is from the session cookie alone. */
async function fetchMe(): Promise<Me | null> {
  try {
    return await api.get<Me>('/api/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

interface ProviderProps {
  children: ReactNode
  signedOut: (signIn: (userId: string) => Promise<void>) => ReactNode
  loading: ReactNode
  failed: (error: unknown, retry: () => void) => ReactNode
}

export function SessionProvider({ children, signedOut, loading, failed }: ProviderProps) {
  const queryClient = useQueryClient()
  const query = useQuery({ queryKey: ME_KEY, queryFn: fetchMe, retry: false, staleTime: 60_000, refetchOnWindowFocus: true })

  // Everything cached belongs to one identity and one company: drop it whenever either changes.
  const adopt = useCallback(
    (me: Me | null) => {
      queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
      queryClient.setQueryData(ME_KEY, me)
    },
    [queryClient],
  )

  useEffect(() => {
    const onSignedOut = () => adopt(null)
    window.addEventListener(UNAUTHENTICATED_EVENT, onSignedOut)
    return () => window.removeEventListener(UNAUTHENTICATED_EVENT, onSignedOut)
  }, [adopt])

  const signIn = useCallback(
    async (userId: string) => {
      adopt(await api.post<Me>('/api/auth/login', { user_id: userId }))
    },
    [adopt],
  )

  const session = useMemo<Session | null>(() => {
    if (!query.data) return null
    return {
      me: query.data,
      signIn,
      signOut: async () => {
        await api.post('/api/auth/logout')
        adopt(null)
      },
      switchCompany: async (companyId: string) => {
        adopt(await api.post<Me>('/api/companies/switch', { company_id: companyId }))
      },
      createCompany: (name: string) => api.post<CompanyOut>('/api/companies', { name }),
      refreshMe: async () => {
        await queryClient.invalidateQueries({ queryKey: ME_KEY })
      },
    }
  }, [query.data, signIn, adopt, queryClient])

  if (query.isPending) return <>{loading}</>
  if (query.isError) return <>{failed(query.error, () => void query.refetch())}</>
  if (!session) return <>{signedOut(signIn)}</>
  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>
}

/** For tests and stories: provide a fixed session. */
export function StaticSession({ value, children }: { value: Session; children: ReactNode }) {
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
