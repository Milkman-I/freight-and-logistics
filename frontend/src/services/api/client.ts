/* ============================================================
   F&L services — HTTP client & FastAPI error normalization (src/services/api/client.ts)
   ============================================================ */

import { supabase } from '../supabase'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(
  /\/+$/,
  '',
)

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

export async function buildRequestHeaders(
  auth: boolean,
  hasBody: boolean,
): Promise<Record<string, string>> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (hasBody) headers['Content-Type'] = 'application/json'

  if (auth) {
    const { data } = await supabase.auth.getSession()
    const token = data.session?.access_token
    if (!token) {
      throw new ApiError(401, 'missing_bearer_token', 'Please sign in to continue.')
    }
    headers.Authorization = `Bearer ${token}`
  }

  return headers
}

export function parseApiError(status: number, parsed: unknown, rawText: string): ApiError {
  const obj = (parsed && typeof parsed === 'object' ? parsed : {}) as Record<string, unknown>
  const detail = obj.detail
  if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
    const d = detail as Record<string, unknown>
    const fields = (d.fields as Record<string, unknown> | null) ?? null
    const baseMsg = String(d.message || `Request failed (${status})`)
    const fieldList = fields
      ? Object.entries(fields)
          .map(([k, v]) => `${k} (${String(v)})`)
          .join(', ')
      : ''
    return new ApiError(
      status,
      String(d.code || 'api_error'),
      fieldList ? `${baseMsg}: ${fieldList}` : baseMsg,
      fields,
    )
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as Record<string, unknown>
    return new ApiError(status, 'validation_error', String(first.msg || 'Invalid request input.'))
  }
  return new ApiError(
    status,
    'api_error',
    String(obj.message || rawText || `Request failed (${status})`),
  )
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'DELETE'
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

  if (!res.ok) {
    throw parseApiError(res.status, parsed, rawText)
  }

  return parsed as T
}
