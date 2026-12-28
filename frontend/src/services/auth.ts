/* ============================================================
   F&L services — FastAPI JWT session store (src/services/auth.ts)
   Zero-cycle module: owns localStorage persistence, listener subscriptions,
   single-flight refresh token rotation, and best-effort logout.
   ============================================================ */

import type { UserProfile } from '../types/user'
import { clearUserCache } from './cache'

const AUTH_STORAGE_KEY = 'fl-auth:v1'
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(
  /\/+$/,
  '',
)

export type AuthSession = {
  accessToken: string
  refreshToken: string
  user: UserProfile
}

type AuthListener = (session: AuthSession | null) => void

const listeners = new Set<AuthListener>()
let currentSession: AuthSession | null = readStoredSession()
let refreshInFlight: Promise<AuthSession | null> | null = null

function isValidSession(raw: unknown): raw is AuthSession {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return false
  const obj = raw as Record<string, unknown>
  return (
    typeof obj.accessToken === 'string' &&
    obj.accessToken.length > 0 &&
    typeof obj.refreshToken === 'string' &&
    obj.refreshToken.length > 0 &&
    Boolean(obj.user && typeof obj.user === 'object' && !Array.isArray(obj.user)) &&
    typeof (obj.user as Record<string, unknown>).id === 'string'
  )
}

function readStoredSession(): AuthSession | null {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!isValidSession(parsed)) {
      localStorage.removeItem(AUTH_STORAGE_KEY)
      return null
    }
    return parsed
  } catch {
    return null
  }
}

function persistSession(session: AuthSession | null): void {
  try {
    if (session) {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(session))
    } else {
      localStorage.removeItem(AUTH_STORAGE_KEY)
    }
  } catch {
    // Ignore storage quota or privacy-mode errors
  }
}

function notifyListeners(session: AuthSession | null): void {
  for (const listener of listeners) {
    listener(session)
  }
}

export function getAuthSession(): AuthSession | null {
  return currentSession
}

export function setAuthSession(session: AuthSession): void {
  const prevUserId = currentSession?.user.id ?? null
  if (prevUserId && prevUserId !== session.user.id) {
    clearUserCache()
  }
  currentSession = session
  persistSession(session)
  notifyListeners(session)
}

export function updateAuthUser(user: UserProfile): void {
  if (!currentSession || currentSession.user.id !== user.id) return
  const next: AuthSession = { ...currentSession, user }
  currentSession = next
  persistSession(next)
  notifyListeners(next)
}

export function clearAuthSession(): void {
  currentSession = null
  persistSession(null)
  clearUserCache()
  notifyListeners(null)
}

export function subscribeAuth(listener: AuthListener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/**
 * Exchange the current refresh token for a rotated access/refresh token pair.
 * Concurrent callers share the same in-flight promise so rotating tokens never race.
 */
export function refreshAccessToken(): Promise<AuthSession | null> {
  if (refreshInFlight) return refreshInFlight

  const refreshToken = currentSession?.refreshToken
  if (!refreshToken) {
    clearAuthSession()
    return Promise.resolve(null)
  }

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/auth/refresh`, {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
      if (!res.ok) {
        clearAuthSession()
        return null
      }
      const data: unknown = await res.json()
      if (!data || typeof data !== 'object' || Array.isArray(data)) {
        clearAuthSession()
        return null
      }
      const obj = data as Record<string, unknown>
      if (
        typeof obj.access_token !== 'string' ||
        typeof obj.refresh_token !== 'string' ||
        !obj.user ||
        typeof obj.user !== 'object'
      ) {
        clearAuthSession()
        return null
      }
      const next: AuthSession = {
        accessToken: obj.access_token,
        refreshToken: obj.refresh_token,
        user: obj.user as UserProfile,
      }
      setAuthSession(next)
      return next
    } catch {
      return null
    } finally {
      refreshInFlight = null
    }
  })()

  return refreshInFlight
}

/**
 * Revoke the refresh token on the server (best-effort) and clear local session/cache.
 */
export async function signOut(): Promise<void> {
  const token = currentSession?.refreshToken ?? null
  clearAuthSession()
  if (!token) return
  try {
    await fetch(`${API_BASE_URL}/api/auth/logout`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: token }),
    })
  } catch {
    // Best-effort revocation; local session is already cleared
  }
}

/**
 * Reset in-memory auth state from localStorage (used by tests and storage sync).
 */
export function syncAuthSessionFromStorage(): AuthSession | null {
  currentSession = readStoredSession()
  notifyListeners(currentSession)
  return currentSession
}

if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === AUTH_STORAGE_KEY || event.key === null) {
      syncAuthSessionFromStorage()
    }
  })
}
