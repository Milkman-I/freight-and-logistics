/* ============================================================
   F&L services — FastAPI Auth endpoints (src/services/api/auth.ts)
   ============================================================ */

import type { AccountType, UserProfile } from '../../types/user'
import { apiRequest } from './client'

export type AuthTokenResponse = {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
  expires_in: number
  user: UserProfile
}

export type SignupRequest = {
  email: string
  password: string
  full_name?: string
}

export type LoginRequest = {
  email: string
  password: string
}

export type UpdateProfileRequest = {
  full_name?: string | null
  account_type?: AccountType | null
  country?: string | null
  category?: string | null
}

export type MessageResponse = {
  message: string
}

export function signup(payload: SignupRequest): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>('/api/auth/signup', {
    method: 'POST',
    body: payload,
    auth: false,
  })
}

export function login(payload: LoginRequest): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>('/api/auth/login', {
    method: 'POST',
    body: payload,
    auth: false,
  })
}

export function refreshTokens(refreshToken: string): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>('/api/auth/refresh', {
    method: 'POST',
    body: { refresh_token: refreshToken },
    auth: false,
  })
}

export function logout(refreshToken: string): Promise<MessageResponse> {
  return apiRequest<MessageResponse>('/api/auth/logout', {
    method: 'POST',
    body: { refresh_token: refreshToken },
    auth: false,
  })
}

export function forgotPassword(email: string): Promise<MessageResponse> {
  return apiRequest<MessageResponse>('/api/auth/forgot-password', {
    method: 'POST',
    body: { email },
    auth: false,
  })
}

export function resetPassword(token: string, newPassword: string): Promise<MessageResponse> {
  return apiRequest<MessageResponse>('/api/auth/reset-password', {
    method: 'POST',
    body: { token, new_password: newPassword },
    auth: false,
  })
}

export function getMe(): Promise<UserProfile> {
  return apiRequest<UserProfile>('/api/auth/me', { auth: true })
}

export function updateMe(payload: UpdateProfileRequest): Promise<UserProfile> {
  return apiRequest<UserProfile>('/api/auth/me', {
    method: 'PATCH',
    body: payload,
    auth: true,
  })
}
