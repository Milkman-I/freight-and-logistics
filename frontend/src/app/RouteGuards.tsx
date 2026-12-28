import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { getAuthSession, subscribeAuth } from '../services/auth'
import type { AuthSession } from '../services/auth'
import { clearUserCache } from '../services/cache'
import { setCachedRailProfile } from '../services/profiles'

// oxlint-disable-next-line react/only-export-components
export function useAuthSession() {
  const [session, setSession] = useState<AuthSession | null>(() => getAuthSession())
  const prevUserIdRef = useRef<string | null>(session?.user.id ?? null)

  useEffect(() => {
    return subscribeAuth((next) => {
      const nextUserId = next?.user.id ?? null
      if (!nextUserId || (prevUserIdRef.current && prevUserIdRef.current !== nextUserId)) {
        setCachedRailProfile(null)
        clearUserCache()
      }
      prevUserIdRef.current = nextUserId
      setSession(next)
    })
  }, [])

  return { session, ready: true }
}

export function RequireSession({
  session,
  children,
}: {
  session: AuthSession | null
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

function consumePostSignupFlag(): boolean {
  try {
    const flag = Boolean(sessionStorage.getItem('fl-post-signup'))
    if (flag) sessionStorage.removeItem('fl-post-signup')
    return flag
  } catch {
    return false
  }
}

function PublicRedirect() {
  const location = useLocation()
  const [target] = useState<string>(() => {
    if (consumePostSignupFlag()) return '/kyc'
    const from = (location.state as { from?: string } | null)?.from
    const isSafeInternal =
      typeof from === 'string' &&
      from.startsWith('/') &&
      !from.startsWith('//') &&
      from !== '/login' &&
      from !== '/signup' &&
      from !== '/forgot-password' &&
      from !== '/reset-password'
    return isSafeInternal ? from : '/app'
  })

  return <Navigate to={target} replace />
}

export function PublicOnly({
  session,
  children,
}: {
  session: AuthSession | null
  children: ReactNode
}) {
  if (session) {
    return <PublicRedirect />
  }

  return <>{children}</>
}
