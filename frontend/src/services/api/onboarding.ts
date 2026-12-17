/* ============================================================
   F&L services — onboarding & sandbox KYC endpoints (src/services/api/onboarding.ts)
   ============================================================ */

import type { OnboardingAccountResponse, OnboardingStatus } from '../../types/money'
import type { AccountType } from '../../types/user'
import { apiRequest } from './client'

export async function getOnboardingStatus(sync = false): Promise<OnboardingStatus> {
  return apiRequest<OnboardingStatus>(`/api/onboarding/status?sync=${sync}`)
}

export async function createOnboardingAccount(payload: {
  type: AccountType
  name: string
  country: string
  category: string
  kyc_return_url?: string | null
}): Promise<OnboardingAccountResponse> {
  return apiRequest<OnboardingAccountResponse>('/api/onboarding/account', {
    method: 'POST',
    body: payload,
  })
}

export async function getTosLink(
  redirectUrl?: string | null,
): Promise<{ tos_status: string; tos_url: string | null }> {
  return apiRequest('/api/onboarding/tos/link', {
    method: 'POST',
    body: redirectUrl ? { redirect_url: redirectUrl } : {},
  })
}

export async function getKycLink(
  force = false,
): Promise<{ kyc_status: string; kyc_url: string | null }> {
  return apiRequest('/api/onboarding/kyc/link', {
    method: 'POST',
    body: { force },
  })
}

export async function sandboxApproveKyc(): Promise<void> {
  await apiRequest('/api/dev/kyc/approve', { method: 'POST', body: {} })
}
