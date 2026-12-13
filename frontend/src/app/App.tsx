/*
  app/App — F&L routing (src/app is the route layer; pages live in features).
  ───────────
  /          landing (public)
  /login     auth page — gradient left, form right (public)
  /signup    auth page — gradient left, form right (public)
  /app       dashboard (requires session)

  Auth flows:
  · signed-in + public route → /app
  · signed-out + /app        → /login
*/

import { useEffect, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { PageLoader } from '../components/PageLoader'
import { clearUserCache } from '../services/cache'
import { setCachedRailProfile } from '../services/profiles'
import { supabase } from '../services/supabase'
import { Landing } from '../features/landing/page'
import { AuthPage } from '../features/auth/page'
import { Dashboard } from '../features/dashboard/page'
import { ActivityPage } from '../features/activity/page'
import { LegalPage } from '../features/legal/page'
import { KycPage } from '../features/kyc/page'

function RequireSession({
  session,
  children,
}: {
  session: Session | null
  children: React.ReactNode
}) {
  const location = useLocation()
  if (!session) {
    return (
      <Navigate to="/login" state={{ from: `${location.pathname}${location.search}` }} replace />
    )
  }
  return <>{children}</>
}

function PublicOnly({ session, children }: { session: Session | null; children: React.ReactNode }) {
  const location = useLocation()
  if (session) {
    let postSignup = false
    try {
      postSignup = Boolean(sessionStorage.getItem('fl-post-signup'))
      if (postSignup) sessionStorage.removeItem('fl-post-signup')
    } catch {
      // Ignore storage access restrictions
    }
    if (postSignup) return <Navigate to="/kyc" replace />
    const from = (location.state as { from?: string } | null)?.from
    const isSafeInternal =
      typeof from === 'string' &&
      from.startsWith('/') &&
      !from.startsWith('//') &&
      from !== '/login' &&
      from !== '/signup' &&
      from !== '/forgot-password' &&
      from !== '/reset-password'
    const target = isSafeInternal ? from : '/app'
    return <Navigate to={target} replace />
  }
  return <>{children}</>
}

function AppRoutes() {
  const location = useLocation()
  const navigate = useNavigate()
  const [session, setSession] = useState<Session | null>(null)
  const [ready, setReady] = useState(false)
  const [loadedPath, setLoadedPath] = useState<string | null>(null)

  useEffect(() => {
    const timer = window.setTimeout(() => setLoadedPath(location.pathname), 420)
    return () => window.clearTimeout(timer)
  }, [location.pathname])
  const transitioning = loadedPath !== location.pathname

  useEffect(() => {
    supabase.auth
      .getSession()
      .then(({ data }) => {
        setSession(data.session)
        setReady(true)
      })
      .catch(() => {
        setSession(null)
        setReady(true)
      })
    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, s) => {
      if (!s) {
        setCachedRailProfile(null)
        clearUserCache()
      }
      setSession(s)
      setReady(true)
      if (event === 'PASSWORD_RECOVERY') {
        navigate('/reset-password', { replace: true })
      }
    })
    return () => subscription.unsubscribe()
  }, [navigate])

  if (!ready) {
    return <PageLoader visible routeKey="boot" />
  }

  return (
    <>
      <PageLoader visible={transitioning} routeKey={location.pathname} />
      <Routes>
        <Route
          path="/"
          element={
            <PublicOnly session={session}>
              <Landing session={session} />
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
        <Route
          path="/reset-password"
          element={<AuthPage key="reset" mode="reset" session={session} />}
        />
        <Route
          path="/app"
          element={
            <RequireSession session={session}>
              <Dashboard key={session?.user.id} session={session!} />
            </RequireSession>
          }
        />
        <Route
          path="/activity"
          element={
            <RequireSession session={session}>
              <ActivityPage key={session?.user.id} session={session!} />
            </RequireSession>
          }
        />
        <Route
          path="/kyc"
          element={
            <RequireSession session={session}>
              <KycPage key={session?.user.id} session={session!} />
            </RequireSession>
          }
        />
        <Route path="/kyc/done" element={<Navigate to="/kyc" replace />} />
        <Route path="/terms" element={<LegalPage kind="terms" />} />
        <Route path="/privacy" element={<LegalPage kind="privacy" />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
