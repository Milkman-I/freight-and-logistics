/* ============================================================
   F&L services — client cache (src/services/cache.ts)
   In-memory + sessionStorage cache scoped per user so opening
   or switching tabs renders saved balances & transactions
   instantly while background auto-sync refreshes live data.
   ============================================================ */

const PREFIX = 'fl-cache:v1:'
const memory = new Map<string, unknown>()

function storageKey(scope: string, key: string): string {
  return `${PREFIX}${scope}:${key}`
}

export function readCache<T>(scope: string, key: string): T | null {
  const k = storageKey(scope, key)
  if (memory.has(k)) return memory.get(k) as T
  try {
    const raw = window.sessionStorage.getItem(k)
    if (!raw) return null
    const parsed = JSON.parse(raw) as T
    memory.set(k, parsed)
    return parsed
  } catch {
    return null
  }
}

export function writeCache<T>(scope: string, key: string, value: T): void {
  const k = storageKey(scope, key)
  memory.set(k, value)
  try {
    window.sessionStorage.setItem(k, JSON.stringify(value))
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

export function clearUserCache(): void {
  memory.clear()
  try {
    const toRemove: string[] = []
    for (let i = 0; i < window.sessionStorage.length; i++) {
      const k = window.sessionStorage.key(i)
      if (k?.startsWith(PREFIX)) toRemove.push(k)
    }
    for (const k of toRemove) window.sessionStorage.removeItem(k)
  } catch {
    // Ignore storage errors
  }
}
