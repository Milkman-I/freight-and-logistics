/* ============================================================
   F&L types — users (src/types/user.ts)
   Mirrors FastAPI UserProfileResponse.
   ============================================================ */

export type KycStatus = 'not_started' | 'under_review' | 'incomplete' | 'approved' | 'rejected'

export type TosStatus = 'pending' | 'accepted'

export type AccountType = 'individual' | 'business'

export type UserStatus = 'active' | 'deactivated'

export type UserProfile = {
  id: string
  email: string
  full_name: string
  account_type: AccountType | null
  country: string | null
  category: string | null
  due_account_id: string | null
  kyc_status: KycStatus
  tos_status: TosStatus
  status: UserStatus
  must_reset_password: boolean
  app_fee_bps: number
  created_at: string
  updated_at: string
}
