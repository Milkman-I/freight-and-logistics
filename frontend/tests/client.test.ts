import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  clearAuthSession,
  setAuthSession,
  syncAuthSessionFromStorage,
  type AuthSession,
} from '../src/services/auth'
import type { UserProfile } from '../src/types/user'
import {
  ApiError,
  apiRequest,
  extractList,
  isOnboardingNotStartedError,
  parseApiError,
} from '../src/services/api/client'

const mockUser: UserProfile = {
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

const initialSession: AuthSession = {
  accessToken: 'expired-access',
  refreshToken: 'valid-refresh',
  user: mockUser,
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
  vi.stubGlobal('window', {
    setTimeout: globalThis.setTimeout.bind(globalThis),
    clearTimeout: globalThis.clearTimeout.bind(globalThis),
  })
  memoryStorage.clear()
  syncAuthSessionFromStorage()
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAuthSession()
})

describe('parseApiError', () => {
  it('parses structured FastAPI detail objects including field errors', () => {
    const err = parseApiError(
      422,
      {
        detail: {
          code: 'invalid_fields',
          message: 'Validation failed',
          fields: { iban: 'invalid checksum', amount: 'must be positive' },
        },
      },
      '',
    )

    expect(err).toBeInstanceOf(ApiError)
    expect(err.name).toBe('ApiError')
    expect(err.status).toBe(422)
    expect(err.code).toBe('invalid_fields')
    expect(err.message).toBe(
      'Validation failed: iban (invalid checksum), amount (must be positive)',
    )
    expect(err.fields).toEqual({ iban: 'invalid checksum', amount: 'must be positive' })
  })

  it('ignores non-object detail.fields safely', () => {
    const err = parseApiError(400, { detail: { code: 'bad', message: 'Bad', fields: 'oops' } }, '')
    expect(err.fields).toBeNull()
    expect(err.message).toBe('Bad')
  })

  it('parses structured detail objects without fields and defaults code/message', () => {
    const err = parseApiError(409, { detail: {} }, '')
    expect(err.status).toBe(409)
    expect(err.code).toBe('api_error')
    expect(err.message).toBe('Request failed (409)')
    expect(err.fields).toBeNull()
  })

  it('parses Pydantic array detail validation errors', () => {
    const err = parseApiError(
      422,
      { detail: [{ loc: ['body', 'amount'], msg: 'Input should be greater than 0' }] },
      '',
    )
    expect(err.status).toBe(422)
    expect(err.code).toBe('validation_error')
    expect(err.message).toBe('Input should be greater than 0')

    const fallback = parseApiError(422, { detail: [{}] }, '')
    expect(fallback.code).toBe('validation_error')
    expect(fallback.message).toBe('Invalid request input.')
  })

  it('falls back to obj.message, rawText, or HTTP status message', () => {
    expect(parseApiError(500, { message: 'Boom' }, 'raw').message).toBe('Boom')
    expect(parseApiError(502, null, 'Bad Gateway').message).toBe('Bad Gateway')
    const empty = parseApiError(503, null, '')
    expect(empty.code).toBe('api_error')
    expect(empty.message).toBe('Request failed (503)')
  })
})

describe('apiRequest', () => {
  it('throws 401 ApiError when auth is required and no session exists', async () => {
    await expect(apiRequest('/api/auth/me')).rejects.toMatchObject({
      name: 'ApiError',
      status: 401,
      code: 'missing_bearer_token',
    })
  })

  it('retries once with a refreshed token on 401 using single-flight refresh', async () => {
    setAuthSession(initialSession)
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/api/auth/refresh')) {
        return new Response(
          JSON.stringify({
            access_token: 'fresh-access',
            refresh_token: 'fresh-refresh',
            token_type: 'bearer',
            expires_in: 900,
            user: mockUser,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }
      const authHeader = (init?.headers as Record<string, string> | undefined)?.Authorization
      if (authHeader === 'Bearer fresh-access') {
        return new Response(JSON.stringify({ ok: true }), { status: 200 })
      }
      return new Response(JSON.stringify({ detail: { code: 'expired', message: 'Expired' } }), {
        status: 401,
      })
    })
    vi.stubGlobal('fetch', fetchMock)

    const [r1, r2] = await Promise.all([
      apiRequest<{ ok: boolean }>('/api/wallets'),
      apiRequest<{ ok: boolean }>('/api/transfers'),
    ])

    expect(r1).toEqual({ ok: true })
    expect(r2).toEqual({ ok: true })
    const refreshCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).endsWith('/api/auth/refresh'),
    )
    expect(refreshCalls).toHaveLength(1)
  })
})

describe('extractList', () => {
  it('returns direct arrays, extracts first matching key, or returns empty array', () => {
    expect(extractList([1, 2, 3], 'items')).toEqual([1, 2, 3])
    expect(extractList({ items: ['a'], data: ['b'] }, 'data', 'items')).toEqual(['b'])
    expect(extractList({ items: ['a'] }, 'missing', 'items')).toEqual(['a'])
    expect(extractList({ items: 'not-an-array' }, 'items')).toEqual([])
    expect(extractList(null, 'items')).toEqual([])
    expect(extractList('str', 'items')).toEqual([])
  })
})

describe('isOnboardingNotStartedError', () => {
  it('returns true only for ApiError with status 409 and code onboarding_not_started', () => {
    expect(
      isOnboardingNotStartedError(new ApiError(409, 'onboarding_not_started', 'Not started')),
    ).toBe(true)
    expect(
      isOnboardingNotStartedError(new ApiError(400, 'onboarding_not_started', 'Wrong status')),
    ).toBe(false)
    expect(isOnboardingNotStartedError(new ApiError(409, 'other_code', 'Wrong code'))).toBe(false)
    expect(isOnboardingNotStartedError({ status: 409, code: 'onboarding_not_started' })).toBe(false)
    expect(isOnboardingNotStartedError(new Error('nope'))).toBe(false)
  })
})
