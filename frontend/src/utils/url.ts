/* ============================================================
   F&L utils — safe external URL opener (src/utils/url.ts)
   ============================================================ */

export function openExternalUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl)
    const isLocalHttp =
      parsed.protocol === 'http:' &&
      (parsed.hostname === 'localhost' || parsed.hostname === '127.0.0.1')
    if (parsed.protocol !== 'https:' && !isLocalHttp) {
      return false
    }
    window.open(parsed.toString(), '_blank', 'noopener,noreferrer')
    return true
  } catch {
    return false
  }
}
