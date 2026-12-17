import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { clearUserCache } from '../services/cache'
import { setCachedRailProfile } from '../services/profiles'
import { supabase } from '../services/supabase'

// oxlint-disable-next-line react/only-export-components
export function useAuthSession() {
  const navigate = useNavigate()
  const [session, setSession] = useState<Session | null>(null)
  const [ready, setReady] = useState(false)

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

  return { session, ready }
}

export function RequireSession({
  session,
  children,
}: {
  session: Session | null
  children: ReactNode
}) {
  const location = useLocation()
  if (!session) {
    return (
      <Navigate to="/login" state={{ from: `${location.pathname}${location.search}` }} replace />
    )
  }
  return <>{children}</>
}

function PublicRedirect() {
  const location = useLocation()
  const postSignupResultRef = useRef<boolean | null>(null)
  const [postSignupRedirect, setPostSignupRedirect] = useState<boolean | null>(null)

  useEffect(() => {
    let active = true
    if (postSignupResultRef.current === null) {
      let postSignup = false
      try {
        postSignup = Boolean(sessionStorage.getItem('fl-post-signup'))
        if (postSignup) sessionStorage.removeItem('fl-post-signup')
      } catch {
        // Ignore storage access restrictions
      }
      postSignupResultRef.current = postSignup
    }
    const targetIsKyc = postSignupResultRef.current
    void Promise.resolve().then(() => {
      if (active) setPostSignupRedirect(targetIsKyc)
    })
    return () => {
      active = false
    }
  }, [])

  if (postSignupRedirect === null) return null
  if (postSignupRedirect) return <Navigate to="/kyc" replace />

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

export function PublicOnly({
  session,
  children,
}: {
  session: Session | null
  children: ReactNode
}) {
  if (session) {
    return <PublicRedirect />
  }

  return <>{children}</>
}
