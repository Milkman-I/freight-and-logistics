/* ============================================================
   F&L services — metadata & runtime config endpoints (src/services/api/meta.ts)
   ============================================================ */

import type { MetaCategory, MetaCountry, RuntimeConfig } from '../../types/money'
import type { AccountType } from '../../types/user'
import { apiRequest, extractList } from './client'

function formatCodeLabel(code: string): string {
  return code.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

export async function getRuntimeConfig(): Promise<RuntimeConfig> {
  return apiRequest<RuntimeConfig>('/api/meta/config', { auth: false })
}

export async function getCategories(accountType: AccountType): Promise<MetaCategory[]> {
  const raw = await apiRequest<unknown>(
    `/api/meta/categories?account_type=${encodeURIComponent(accountType)}`,
    { auth: false },
  )
  return extractList(raw, 'items')
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === 'object'))
    .map((o) => {
      const code = String(o.code || '')
      return {
        code,
        name: String(o.name || formatCodeLabel(code)),
        accountType: o.accountType as AccountType | undefined,
        active: o.active as boolean | undefined,
      }
    })
    .filter((c) => c.code && c.active !== false)
}

export async function getCountries(): Promise<MetaCountry[]> {
  const raw = await apiRequest<unknown>('/api/meta/countries', { auth: false })
  return extractList(raw, 'items')
    .filter((entry): entry is Record<string, unknown> => Boolean(entry && typeof entry === 'object'))
    .map((o) => {
      const code = String(o.code2 || o.code || '').toUpperCase()
      return {
        code,
        name: String(o.nameIso || o.name || code),
        currency: o.currency ? String(o.currency) : undefined,
        schemas: Array.isArray(o.schemas) ? (o.schemas as string[]) : undefined,
        isSupported: o.isSupported !== false,
      }
    })
    .filter((c) => c.code && c.isSupported !== false)
    .sort((a, b) => a.name.localeCompare(b.name))
}

export async function getMetaInstitutions(
  country: string,
  schema: string,
): Promise<{ value: string; label: string }[]> {
  const res = await apiRequest<unknown>(
    `/api/meta/institutions/${encodeURIComponent(country.toUpperCase())}/${encodeURIComponent(schema)}`,
  )
  const items = extractList(res, 'institutions', 'items', 'data')
  return items
    .map((item) => {
      if (!item || typeof item !== 'object') return null
      const obj = item as Record<string, unknown>
      const value = String(obj.code || obj.id || obj.institutionId || '').trim()
      const label = String(obj.name || obj.label || value).trim()
      return value ? { value, label } : null
    })
    .filter((x): x is { value: string; label: string } => Boolean(x))
}

export async function getMetaSchemas(): Promise<{ value: string; label: string }[]> {
  const res = await apiRequest<unknown>('/api/meta/schemas')
  let ids: string[] = []
  if (Array.isArray(res)) {
    ids = res
      .map((item) => {
        if (typeof item === 'string') return item
        if (item && typeof item === 'object') {
          const obj = item as Record<string, unknown>
          return String(obj.schema || obj.id || obj.name || '')
        }
        return ''
      })
      .filter(Boolean)
  } else if (res && typeof res === 'object') {
    const obj = res as Record<string, unknown>
    const list = obj.schemas ?? obj.items
    if (Array.isArray(list)) {
      ids = list.map((x) => String(x)).filter(Boolean)
    } else {
      ids = Object.keys(obj)
    }
  }

  return Array.from(new Set(ids)).map((id) => ({
    value: id,
    label: formatCodeLabel(id),
  }))
}
