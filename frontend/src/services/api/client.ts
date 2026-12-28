/* ============================================================
   F&L services — HTTP client & FastAPI error normalization (src/services/api/client.ts)
   ============================================================ */

import { getAuthSession, refreshAccessToken } from '../auth'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(
  /\/+$/,
  '',
)

const AUTH_REFRESH_EXCLUDED_PATHS = new Set([
  '/api/auth/login',
  '/api/auth/signup',
  '/api/auth/refresh',
  '/api/auth/logout',
  '/api/auth/forgot-password',
  '/api/auth/reset-password',
])

export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, unknown> | null

  constructor(
    status: number,
    code: string,
    message: string,
    fields: Record<string, unknown> | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

export function isOnboardingNotStartedError(err: unknown): boolean {
  return err instanceof ApiError && err.status === 409 && err.code === 'onboarding_not_started'
}

export function extractList(raw: unknown, ...keys: string[]): unknown[] {
  if (Array.isArray(raw)) return raw
  if (raw && typeof raw === 'object') {
    const obj = raw as Record<string, unknown>
    for (const k of keys) {
      if (Array.isArray(obj[k])) return obj[k] as unknown[]
    }
  }
  return []
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

export async function buildRequestHeaders(
  auth: boolean,
  hasBody: boolean,
  tokenOverride?: string,
): Promise<Record<string, string>> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (hasBody) headers['Content-Type'] = 'application/json'

  if (auth) {
    const token = tokenOverride ?? getAuthSession()?.accessToken
    if (!token) {
      throw new ApiError(401, 'missing_bearer_token', 'Please sign in to continue.')
    }
    headers.Authorization = `Bearer ${token}`
  }

  return headers
}

export function parseApiError(status: number, parsed: unknown, rawText: string): ApiError {
  const obj = isPlainObject(parsed) ? parsed : {}
  const detail = obj.detail
  if (isPlainObject(detail)) {
    const fields = isPlainObject(detail.fields) ? detail.fields : null
    const baseMsg = String(detail.message || `Request failed (${status})`)
    const fieldList = fields
      ? Object.entries(fields)
          .map(([k, v]) => `${k} (${String(v)})`)
          .join(', ')
      : ''
    return new ApiError(
      status,
      String(detail.code || 'api_error'),
      fieldList ? `${baseMsg}: ${fieldList}` : baseMsg,
      fields,
    )
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = isPlainObject(detail[0]) ? detail[0] : {}
    return new ApiError(status, 'validation_error', String(first.msg || 'Invalid request input.'))
  }
  return new ApiError(
    status,
    'api_error',
    String(obj.message || rawText || `Request failed (${status})`),
  )
}

async function performFetch(
  path: string,
  method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
  body: unknown,
  headers: Record<string, string>,
  signal?: AbortSignal,
): Promise<{ res: Response; parsed: unknown; rawText: string }> {
  const controller = new AbortController()
  let timedOut = false
  const timeoutId = window.setTimeout(() => {
    timedOut = true
    controller.abort()
  }, 30_000)

  const onAbort = () => {
    controller.abort(signal?.reason)
  }
  if (signal) {
    if (signal.aborted) {
      controller.abort(signal.reason)
    } else {
      signal.addEventListener('abort', onAbort, { once: true })
    }
  }

  let res: Response
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })
  } catch (err) {
    if (timedOut && err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError(504, 'request_timeout', 'Request timed out. Please try again.')
    }
    throw err
  } finally {
    window.clearTimeout(timeoutId)
    signal?.removeEventListener('abort', onAbort)
  }

  const rawText = await res.text()
  let parsed: unknown = null
  if (rawText) {
    try {
      parsed = JSON.parse(rawText)
    } catch {
      parsed = { message: rawText }
    }
  }

  return { res, parsed, rawText }
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
    body?: unknown
    auth?: boolean
    signal?: AbortSignal
  } = {},
): Promise<T> {
  const { method = 'GET', body, auth = true, signal } = options
  if (signal?.aborted) {
    throw signal.reason ?? new DOMException('The operation was aborted.', 'AbortError')
  }

  const headers = await buildRequestHeaders(auth, body !== undefined)
  let { res, parsed, rawText } = await performFetch(path, method, body, headers, signal)

  const pathname = path.split('?')[0] ?? path
  if (res.status === 401 && auth && !AUTH_REFRESH_EXCLUDED_PATHS.has(pathname)) {
    const refreshed = await refreshAccessToken()
    if (refreshed?.accessToken) {
      const retryHeaders = await buildRequestHeaders(true, body !== undefined, refreshed.accessToken)
      ;({ res, parsed, rawText } = await performFetch(path, method, body, retryHeaders, signal))
    }
  }

  if (!res.ok) {
    throw parseApiError(res.status, parsed, rawText)
  }

  return parsed as T
}
