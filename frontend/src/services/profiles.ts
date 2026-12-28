/* ============================================================
   F&L services — profiles (src/services/profiles.ts)
   Backed by FastAPI GET /api/auth/me (no direct DB access).
   ============================================================ */

import type { UserProfile } from '../types/user'
import { getMe } from './api/auth'
import { getAuthSession, updateAuthUser } from './auth'

let cachedRailProfile: UserProfile | null = null

export function getCachedRailProfile(): UserProfile | null {
  const currentUserId = getAuthSession()?.user.id
  if (!currentUserId || cachedRailProfile?.id !== currentUserId) {
    return null
  }
  return cachedRailProfile
}

export function setCachedRailProfile(profile: UserProfile | null): void {
  cachedRailProfile = profile
}

export async function fetchProfile(_userId?: string): Promise<UserProfile> {
  const profile = await getMe()
  cachedRailProfile = profile
  updateAuthUser(profile)
  return profile
}
