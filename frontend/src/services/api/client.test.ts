import { describe, it, expect, vi } from 'vitest'

vi.mock('../supabase', () => ({
  supabase: {
    auth: {
      getSession: vi.fn(),
    },
  },
}))

import { ApiError, extractList, isOnboardingNotStartedError, parseApiError } from './client'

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
    expect(err.status).toBe(422)
    expect(err.code).toBe('invalid_fields')
    expect(err.message).toBe(
      'Validation failed: iban (invalid checksum), amount (must be positive)',
    )
    expect(err.fields).toEqual({ iban: 'invalid checksum', amount: 'must be positive' })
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
