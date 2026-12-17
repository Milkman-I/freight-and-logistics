import { describe, it, expect } from 'vitest'
import { isBlockedProfile, isEndorsementFailed, isEndorsementPending, statusTone } from './status'
import type { UserProfile } from '../types/user'

const makeProfile = (status: UserProfile['status']): UserProfile => ({
  id: 'u-1',
  email: 'a@example.com',
  full_name: 'Alice',
  account_type: 'individual',
  country: 'US',
  category: null,
  due_account_id: null,
  kyc_status: 'approved',
  tos_status: 'accepted',
  tos_link: null,
  tos_accepted_at: null,
  status,
  created_at: '2026-01-01T00:00:00Z',
})

describe('status utilities', () => {
  it('identifies blocked and deactivated profiles', () => {
    expect(isBlockedProfile(makeProfile('blocked'))).toBe(true)
    expect(isBlockedProfile(makeProfile('deactivated'))).toBe(true)
    expect(isBlockedProfile(makeProfile('active'))).toBe(false)
    expect(isBlockedProfile(null)).toBe(false)
    expect(isBlockedProfile(undefined)).toBe(false)
  })

  it.each([
    { status: 'settled', tone: 'ok' },
    { status: 'APPROVED', tone: 'ok' },
    { status: 'payment_processed', tone: 'ok' },
    { status: 'failed', tone: 'bad' },
    { status: 'CANCELLED', tone: 'bad' },
    { status: 'processing_error', tone: 'bad' },
    { status: 'not_started', tone: 'neutral' },
    { status: 'NOT_REQUESTED', tone: 'neutral' },
    { status: 'under_review', tone: 'warn' },
    { status: 'something_unknown', tone: 'warn' },
  ])('maps status "$status" to tone "$tone"', ({ status, tone }) => {
    expect(statusTone(status)).toBe(tone)
  })

  it('detects pending and failed endorsement statuses case-insensitively', () => {
    for (const s of ['requested', 'PENDING', 'under_review', 'processing', 'awaiting_approval']) {
      expect(isEndorsementPending(s)).toBe(true)
      expect(isEndorsementFailed(s)).toBe(false)
    }

    for (const s of ['processing_error', 'REJECTED', 'failed', 'revoked']) {
      expect(isEndorsementFailed(s)).toBe(true)
      expect(isEndorsementPending(s)).toBe(false)
    }

    expect(isEndorsementPending('approved')).toBe(false)
    expect(isEndorsementFailed('approved')).toBe(false)
  })
})
