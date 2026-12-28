/*
  app/App — F&L routing (src/app is the route layer; pages live in features).
  ───────────
  /                 landing (public)
  /login            auth page — gradient left, form right (public)
  /signup           auth page — gradient left, form right (public)
  /forgot-password  request password reset email (public)
  /reset-password   complete password reset using ?token=...
  /app              dashboard (requires session)
  /activity         transfers & RFIs ledger (requires session)
  /kyc              onboarding, compliance, wallets & bank setup (requires session)
  /kyc/done         redirects to /kyc
  /terms, /privacy  legal pages (public)

  Auth flows:
  · signed-in + public route → /app (or /kyc right after signup)
  · signed-out + protected   → /login
*/

import { Suspense, lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { BrandOverlayLoader, ToastViewport } from '../components/ui'
import { PublicOnly, RequireSession, useAuthSession } from './RouteGuards'

const Landing = lazy(() => import('../features/landing/page').then((m) => ({ default: m.Landing })))
const AuthPage = lazy(() => import('../features/auth/page').then((m) => ({ default: m.AuthPage })))
const Dashboard = lazy(() =>
  import('../features/dashboard/page').then((m) => ({ default: m.Dashboard })),
)
const ActivityPage = lazy(() =>
  import('../features/activity/page').then((m) => ({ default: m.ActivityPage })),
)
const LegalPage = lazy(() =>
  import('../features/legal/page').then((m) => ({ default: m.LegalPage })),
)
const KycPage = lazy(() => import('../features/kyc/page').then((m) => ({ default: m.KycPage })))

function AppRoutes() {
  const { session, ready } = useAuthSession()

  if (!ready) {
    return <BrandOverlayLoader visible routeKey="boot" />
  }

  return (
    <Suspense fallback={<BrandOverlayLoader visible />}>
      <Routes>
        <Route
          path="/"
          element={
            <PublicOnly session={session}>
              <Landing />
            </PublicOnly>
          }
        />
        <Route
          path="/login"
          element={
            <PublicOnly session={session}>
              <AuthPage key="signin" mode="signin" />
            </PublicOnly>
          }
        />
        <Route
          path="/signup"
          element={
            <PublicOnly session={session}>
              <AuthPage key="signup" mode="signup" />
            </PublicOnly>
          }
        />
        <Route
          path="/forgot-password"
          element={
            <PublicOnly session={session}>
              <AuthPage key="forgot" mode="forgot" />
            </PublicOnly>
          }
        />
        <Route path="/reset-password" element={<AuthPage key="reset" mode="reset" />} />
        <Route
          path="/app"
          element={
            <RequireSession session={session}>
              {session ? <Dashboard key={session.user.id} session={session} /> : null}
            </RequireSession>
          }
        />
        <Route
          path="/activity"
          element={
            <RequireSession session={session}>
              {session ? <ActivityPage key={session.user.id} session={session} /> : null}
            </RequireSession>
          }
        />
        <Route
          path="/kyc"
          element={
            <RequireSession session={session}>
              {session ? <KycPage key={session.user.id} session={session} /> : null}
            </RequireSession>
          }
        />
        <Route path="/kyc/done" element={<Navigate to="/kyc" replace />} />
        <Route path="/terms" element={<LegalPage kind="terms" />} />
        <Route path="/privacy" element={<LegalPage kind="privacy" />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
      <ToastViewport />
    </BrowserRouter>
  )
}
