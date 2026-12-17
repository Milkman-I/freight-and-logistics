export type AuthMode = 'signin' | 'signup' | 'forgot' | 'reset'

export function mapAuthError(msg: string): string {
  if (/invalid login credentials/i.test(msg)) {
    return 'Email or password is incorrect. Try again or reset your password.'
  }
  if (/email not confirmed/i.test(msg)) {
    return 'Confirm your email first — check your inbox for the F&L confirmation link.'
  }
  if (/rate limit/i.test(msg)) {
    return 'Too many attempts. Wait a minute and try again.'
  }
  return msg
}

export function mapSignupError(msg: string): string {
  const lower = msg.toLowerCase()
  if (
    lower.includes('database error saving new user') ||
    lower.includes('already registered') ||
    lower.includes('duplicate')
  ) {
    return 'An account with this email already exists. Please sign in instead.'
  }
  return msg
}

export function isValidEmail(email: string): boolean {
  return /^\S+@\S+\.\S+$/.test(email.trim())
}

export function getPasswordScore(password: string): 0 | 1 | 2 | 3 {
  if (password.length === 0) return 0
  if (password.length >= 12 && /[A-Z]/.test(password) && /[0-9]/.test(password)) return 3
  if (password.length >= 8) return 2
  return 1
}
