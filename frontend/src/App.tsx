import { Suspense, lazy, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ApiError } from './api/client'
import { AppShell } from './components/layout/AppShell'
import { BrandMark } from './components/Wordmark'
import { ToastProvider } from './components/ui/overlay'
import { Spinner } from './components/ui/primitives'
import { ErrorState, NotFoundState } from './components/ui/states'
import { SignIn } from './features/auth/SignIn'
import { SessionProvider, useSession } from './state/session'

const HomePage = lazy(() => import('./features/home/HomePage').then((m) => ({ default: m.HomePage })))
const AskPage = lazy(() => import('./features/ask/AskPage').then((m) => ({ default: m.AskPage })))
const ExplorerPage = lazy(() => import('./features/explorer/ExplorerPage').then((m) => ({ default: m.ExplorerPage })))
const GraphPage = lazy(() => import('./features/graph/GraphPage').then((m) => ({ default: m.GraphPage })))
const DocumentsPage = lazy(() => import('./features/documents/DocumentsPage').then((m) => ({ default: m.DocumentsPage })))
const DocumentPage = lazy(() => import('./features/documents/DocumentPage').then((m) => ({ default: m.DocumentPage })))
const MemoryPage = lazy(() => import('./features/memory/MemoryPage').then((m) => ({ default: m.MemoryPage })))
const PeoplePage = lazy(() => import('./features/people/PeoplePage').then((m) => ({ default: m.PeoplePage })))
const PersonPage = lazy(() => import('./features/people/PersonPage').then((m) => ({ default: m.PersonPage })))
const ProjectsPage = lazy(() => import('./features/projects/ProjectsPage').then((m) => ({ default: m.ProjectsPage })))
const ProjectPage = lazy(() => import('./features/projects/ProjectPage').then((m) => ({ default: m.ProjectPage })))
const DecisionsPage = lazy(() => import('./features/meetings/DecisionsPage').then((m) => ({ default: m.DecisionsPage })))
const MeetingPage = lazy(() => import('./features/meetings/MeetingPage').then((m) => ({ default: m.MeetingPage })))
const InsightsPage = lazy(() => import('./features/insights/InsightsPage').then((m) => ({ default: m.InsightsPage })))
const SourcesPage = lazy(() => import('./features/sources/SourcesPage').then((m) => ({ default: m.SourcesPage })))
const AdminPage = lazy(() => import('./features/admin/AdminPage').then((m) => ({ default: m.AdminPage })))

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
        // Client errors (hidden record, missing permission, bad input) will not change on a retry.
        retry: (failures, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && failures < 2,
      },
      mutations: { retry: false },
    },
  })
}

function Splash() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4" role="status" aria-label="Loading CompanyBrain">
      <BrandMark size={44} />
      <Spinner />
    </div>
  )
}

function PageFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center" role="status" aria-label="Loading">
      <Spinner />
    </div>
  )
}

function AppRoutes() {
  const { me } = useSession()
  const location = useLocation()
  return (
    <AppShell>
      {/* Remount every page when the person or the company changes: nothing from the previous identity stays on screen. */}
      <Suspense fallback={<PageFallback />} key={`${me.user.id}:${me.company.id}`}>
        <Routes location={location}>
          <Route path="/" element={<HomePage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="/ask/:conversationId" element={<AskPage />} />
          <Route path="/explorer" element={<ExplorerPage />} />
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/documents/:documentId" element={<DocumentPage />} />
          <Route path="/memory" element={<MemoryPage />} />
          <Route path="/memory/:memoryId" element={<MemoryPage />} />
          <Route path="/people" element={<PeoplePage />} />
          <Route path="/people/:personId" element={<PersonPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:projectId" element={<ProjectPage />} />
          <Route path="/decisions" element={<DecisionsPage />} />
          <Route path="/decisions/:decisionId" element={<DecisionsPage />} />
          <Route path="/meetings" element={<Navigate to="/decisions?tab=meetings" replace />} />
          <Route path="/meetings/:meetingId" element={<MeetingPage />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="/insights/:insightId" element={<InsightsPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route path="*" element={<NotFoundState what="This page" backTo="/" backLabel="Go to Intelligence Home" />} />
        </Routes>
      </Suspense>
    </AppShell>
  )
}

export function App() {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <SessionProvider
          loading={<Splash />}
          signedOut={(signIn) => <SignIn onSignIn={signIn} />}
          failed={(error, retry) => (
            <div className="mx-auto flex min-h-screen max-w-lg flex-col justify-center px-6">
              <ErrorState error={error} onRetry={retry} />
            </div>
          )}
        >
          <AppRoutes />
        </SessionProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
