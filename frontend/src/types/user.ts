/* ============================================================
   F&L types — users (src/types/user.ts)
   Mirrors public.profiles on Supabase.
   ============================================================ */

export type KycStatus = 'not_started' | 'under_review' | 'incomplete' | 'approved' | 'rejected'

export type TosStatus = 'pending' | 'accepted'

export type AccountType = 'individual' | 'business'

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
  tos_link: string | null
  tos_accepted_at: string | null
  status: 'active' | 'blocked' | 'deactivated'
  created_at: string
  updated_at?: string
}
