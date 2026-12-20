import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Layout } from './components/Layout'
import { Spinner } from './components/ui'
import { useAuth } from './lib/auth'
import LoginPage from './pages/LoginPage'
import NotFound from './pages/NotFound'

const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const ChatPage = lazy(() => import('./pages/ChatPage'))
const HerdPage = lazy(() => import('./pages/HerdPage'))
const AnimalPage = lazy(() => import('./pages/AnimalPage'))
const RemindersPage = lazy(() => import('./pages/RemindersPage'))
const PlannerPage = lazy(() => import('./pages/PlannerPage'))
const RationPage = lazy(() => import('./pages/RationPage'))
const EarningsPage = lazy(() => import('./pages/EarningsPage'))
const KnowledgePage = lazy(() => import('./pages/KnowledgePage'))
const AgentLogsPage = lazy(() => import('./pages/AgentLogsPage'))
const EvalsPage = lazy(() => import('./pages/EvalsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))

function RequireAuth({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  const loc = useLocation()
  if (status === 'loading') return <Spinner label="Signing in…" />
  if (status === 'signed_out') return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/login" element={<LoginPage mode="login" />} />
        <Route path="/register" element={<LoginPage mode="register" />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="chat" element={<ChatPage />} />
          <Route path="herd" element={<HerdPage />} />
          <Route path="herd/:id" element={<AnimalPage />} />
          <Route path="reminders" element={<RemindersPage />} />
          <Route path="planner" element={<PlannerPage />} />
          <Route path="ration" element={<RationPage />} />
          <Route path="earnings" element={<EarningsPage />} />
          <Route path="knowledge" element={<KnowledgePage />} />
          <Route path="agent" element={<AgentLogsPage />} />
          <Route path="evals" element={<EvalsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
