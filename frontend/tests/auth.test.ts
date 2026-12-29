import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { UserProfile } from '../src/types/user'
import {
  clearAuthSession,
  getAuthSession,
  refreshAccessToken,
  setAuthSession,
  signOut,
  subscribeAuth,
  syncAuthSessionFromStorage,
  type AuthSession,
} from '../src/services/auth'

const user: UserProfile = {
  id: 'u-1',
  email: 'alice@example.com',
  full_name: 'Alice',
  account_type: 'individual',
  country: 'US',
  category: null,
  due_account_id: null,
  kyc_status: 'approved',
  tos_status: 'accepted',
  status: 'active',
  must_reset_password: false,
  app_fee_bps: 250,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const session: AuthSession = {
  accessToken: 'acc-1',
  refreshToken: 'ref-1',
  user,
}

function createMemoryStorage(): Storage {
  const store = new Map<string, string>()
  return {
    get length() {
      return store.size
    },
    clear: () => store.clear(),
    getItem: (key: string) => store.get(key) ?? null,
    key: (index: number) => Array.from(store.keys())[index] ?? null,
    removeItem: (key: string) => {
      store.delete(key)
    },
    setItem: (key: string, value: string) => {
      store.set(key, value)
    },
  }
}

const memoryStorage = createMemoryStorage()

beforeEach(() => {
  vi.stubGlobal('localStorage', memoryStorage)
  memoryStorage.clear()
  syncAuthSessionFromStorage()
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAuthSession()
})

describe('auth session store', () => {
  it('persists session, notifies subscribers, and restores from localStorage', () => {
    const listener = vi.fn()
    const unsubscribe = subscribeAuth(listener)

    setAuthSession(session)
    expect(getAuthSession()).toEqual(session)
    expect(listener).toHaveBeenCalledWith(session)

    expect(syncAuthSessionFromStorage()).toEqual(session)

    clearAuthSession()
    expect(getAuthSession()).toBeNull()
    expect(listener).toHaveBeenLastCalledWith(null)
    unsubscribe()
  })

  it('deduplicates concurrent refreshAccessToken calls', async () => {
    setAuthSession(session)
    const fetchMock = vi.fn(async () => {
      await Promise.resolve()
      return new Response(
        JSON.stringify({
          access_token: 'acc-2',
          refresh_token: 'ref-2',
          token_type: 'bearer',
          expires_in: 900,
          user,
        }),
        { status: 200 },
      )
    })
    vi.stubGlobal('fetch', fetchMock)

    const [a, b] = await Promise.all([refreshAccessToken(), refreshAccessToken()])
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(a?.accessToken).toBe('acc-2')
    expect(b?.accessToken).toBe('acc-2')
    expect(getAuthSession()?.refreshToken).toBe('ref-2')
  })

  it('clears session and sends best-effort logout on signOut', async () => {
    setAuthSession(session)
    const fetchMock = vi.fn<(input: string) => Promise<Response>>(async () =>
      new Response(JSON.stringify({ message: 'ok' })),
    )
    vi.stubGlobal('fetch', fetchMock)

    await signOut()
    expect(getAuthSession()).toBeNull()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain('/api/auth/logout')
  })
})
