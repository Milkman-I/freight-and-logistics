/* ============================================================
   F&L services — rail channels & quote option aggregation (src/services/api/channels.ts)
   ============================================================ */

import type {
  AvailableBankChannel,
  QuoteCurrencyOption,
  QuoteRailCandidate,
  QuoteRailOption,
} from '../../types/money'
import { apiRequest, extractList } from './client'

export function extractChannelList(raw: unknown): Record<string, unknown>[] {
  return extractList(raw, 'channels', 'items').filter(
    (entry): entry is Record<string, unknown> => Boolean(entry) && typeof entry === 'object',
  )
}

export function pickDefaultStable(rawList: Record<string, unknown>[]): string {
  const availableCryptoCurrencies = new Set<string>()
  for (const ch of rawList) {
    const cur = String(ch.currencyCode || '').toUpperCase()
    const rail = String(ch.rail || '').toLowerCase()
    if (cur && ['USDC', 'EURC', 'USDT', 'BRLA'].includes(cur) && rail) {
      availableCryptoCurrencies.add(cur)
    }
  }
  return ['USDC', 'USDT', 'EURC', 'BRLA'].find((c) => availableCryptoCurrencies.has(c)) ?? 'USDC'
}

const BANK_CURRENCY_PRIORITY = ['USD', 'EUR', 'GBP', 'AED', 'AUD', 'MXN', 'BRL', 'COP', 'NGN']

function parseAvailableBankChannels(
  rawList: Record<string, unknown>[],
  accountType?: string | null,
): AvailableBankChannel[] {
  const defaultStable = pickDefaultStable(rawList)
  const byKey = new Map<string, AvailableBankChannel>()

  for (const ch of rawList) {
    if (ch.type !== 'static_deposit') continue
    const chAccountType = ch.accountType ? String(ch.accountType) : null
    if (accountType && chAccountType && chAccountType !== 'any' && chAccountType !== accountType) {
      continue
    }

    const currencyIn = String(ch.currencyCode || '').toUpperCase()
    const rail = String(ch.rail || '')
    const rs = (
      ch.railSettings && typeof ch.railSettings === 'object' ? ch.railSettings : {}
    ) as Record<string, unknown>
    const schemas = Array.isArray(rs.schemas) ? (rs.schemas as string[]) : []
    const bankSchemas = schemas.filter((s) => typeof s === 'string' && s.startsWith('bank_'))
    if (!currencyIn || bankSchemas.length === 0) continue

    const endorsements = Array.isArray(ch.endorsementsRequired)
      ? (ch.endorsementsRequired as unknown[]).map((x) => String(x)).filter(Boolean)
      : []

    const currencyOut = defaultStable

    for (const bankSchema of bankSchemas) {
      const needEurNamed =
        accountType === 'business' && bankSchema === 'bank_sepa' && currencyIn === 'EUR'
      const railEndorsements = needEurNamed
        ? Array.from(new Set([...endorsements, 'eur_va_named_v1']))
        : endorsements
      const key = `${bankSchema}:${currencyIn}`
      const existing = byKey.get(key)
      if (existing) {
        existing.endorsements_required = Array.from(
          new Set([...existing.endorsements_required, ...railEndorsements]),
        )
        continue
      }

      byKey.set(key, {
        schema_in: bankSchema,
        currency_in: currencyIn,
        currency_out: currencyOut,
        rail,
        endorsements_required: [...railEndorsements],
      })
    }
  }

  return Array.from(byKey.values()).sort((a, b) => {
    const ia = BANK_CURRENCY_PRIORITY.indexOf(a.currency_in)
    const ib = BANK_CURRENCY_PRIORITY.indexOf(b.currency_in)
    if (ia !== -1 && ib !== -1) return ia - ib
    if (ia !== -1) return -1
    if (ib !== -1) return 1
    return a.currency_in.localeCompare(b.currency_in)
  })
}

function toNumber(value: unknown): number {
  const num = Number(value)
  return Number.isFinite(num) ? num : 0
}

function sortCandidates(a: QuoteRailCandidate, b: QuoteRailCandidate): number {
  if (a.feeBps !== b.feeBps) return a.feeBps - b.feeBps
  if (a.feeFixed !== b.feeFixed) return a.feeFixed - b.feeFixed
  if (a.speedRank !== b.speedRank) return a.speedRank - b.speedRank
  if (a.channelType !== b.channelType) {
    if (a.channelType === 'deposit') return -1
    if (b.channelType === 'deposit') return 1
  }
  return a.rail.localeCompare(b.rail)
}

function parseQuoteCurrencyOptions(rawList: Record<string, unknown>[]): {
  sources: QuoteCurrencyOption[]
  destinations: QuoteCurrencyOption[]
} {
  const srcMap = new Map<string, Map<string, QuoteRailCandidate>>()
  const dstMap = new Map<string, Map<string, QuoteRailCandidate>>()

  for (const ch of rawList) {
    const type = String(ch.type || '')
    const rail = String(ch.rail || '').trim()
    const currency = String(ch.currencyCode || '')
      .trim()
      .toUpperCase()
    if (!rail || !currency) continue
    if (type !== 'deposit' && type !== 'static_deposit' && type !== 'withdrawal') continue

    const rs =
      ch.railSettings && typeof ch.railSettings === 'object'
        ? (ch.railSettings as Record<string, unknown>)
        : {}
    const speed = typeof rs.speed === 'string' && rs.speed.trim() ? rs.speed.trim() : 'Standard'
    const schemas = Array.isArray(rs.schemas)
      ? rs.schemas.map((s) => String(s)).filter(Boolean)
      : []
    const purposeCodes = Array.isArray(ch.purposeCodes)
      ? ch.purposeCodes.map((p) => String(p)).filter(Boolean)
      : []
    const speedRank =
      typeof ch.speedRank === 'number' && Number.isFinite(ch.speedRank) ? ch.speedRank : 9
    const railDisplayName =
      typeof ch.railDisplayName === 'string' && ch.railDisplayName.trim()
        ? ch.railDisplayName.trim()
        : rail

    const candidate: QuoteRailCandidate = {
      rail,
      railDisplayName,
      channelType: type,
      feeBps: toNumber(ch.feeBps),
      feeFixed: toNumber(ch.feeFixed),
      speed,
      speedRank,
      schemas,
      purposeCodes,
    }

    const targetMap = type === 'withdrawal' ? dstMap : srcMap
    let byRail = targetMap.get(currency)
    if (!byRail) {
      byRail = new Map<string, QuoteRailCandidate>()
      targetMap.set(currency, byRail)
    }
    const existing = byRail.get(rail)
    if (!existing || sortCandidates(candidate, existing) < 0) {
      byRail.set(rail, candidate)
    }
  }

  const toSortedCurrencies = (map: Map<string, Map<string, QuoteRailCandidate>>) =>
    Array.from(map.entries())
      .map(([currency, byRail]) => ({
        currency,
        channels: Array.from(byRail.values()).sort(sortCandidates),
      }))
      .sort((a, b) => a.currency.localeCompare(b.currency))

  return {
    sources: toSortedCurrencies(srcMap),
    destinations: toSortedCurrencies(dstMap),
  }
}

function flattenQuoteRailOptions(grouped: {
  sources: QuoteCurrencyOption[]
  destinations: QuoteCurrencyOption[]
}): {
  sources: QuoteRailOption[]
  destinations: QuoteRailOption[]
} {
  const flatten = (list: QuoteCurrencyOption[]): QuoteRailOption[] =>
    list.flatMap((cur) =>
      cur.channels.map((c) => ({
        id: `${c.rail}:${cur.currency}`,
        rail: c.rail,
        currency: cur.currency,
        label: `${cur.currency} · ${c.railDisplayName}`,
        schemas: c.schemas,
        purposeCodes: c.purposeCodes,
      })),
    )
  return {
    sources: flatten(grouped.sources),
    destinations: flatten(grouped.destinations),
  }
}

async function fetchChannelsRaw(onlyAvailable: boolean): Promise<Record<string, unknown>[]> {
  const res = await apiRequest<unknown>(`/api/meta/channels?only_available=${onlyAvailable}`, {
    auth: onlyAvailable,
  })
  return extractChannelList(res)
}

export async function getAvailableBankChannels(
  accountType?: string | null,
  onlyAvailable = false,
): Promise<AvailableBankChannel[]> {
  const rawList = await fetchChannelsRaw(onlyAvailable)
  return parseAvailableBankChannels(rawList, accountType)
}

export async function getQuoteCurrencyOptions(onlyAvailable = false): Promise<{
  sources: QuoteCurrencyOption[]
  destinations: QuoteCurrencyOption[]
}> {
  const rawList = await fetchChannelsRaw(onlyAvailable)
  return parseQuoteCurrencyOptions(rawList)
}

export async function getQuoteRailOptions(onlyAvailable = true): Promise<{
  sources: QuoteRailOption[]
  destinations: QuoteRailOption[]
}> {
  const grouped = await getQuoteCurrencyOptions(onlyAvailable)
  return flattenQuoteRailOptions(grouped)
}

export async function getChannelsBundle(
  onlyAvailable = true,
  accountType?: string | null,
): Promise<{
  bankChannels: AvailableBankChannel[]
  quoteRails: {
    sources: QuoteRailOption[]
    destinations: QuoteRailOption[]
  }
}> {
  const rawList = await fetchChannelsRaw(onlyAvailable)
  return {
    bankChannels: parseAvailableBankChannels(rawList, accountType),
    quoteRails: flattenQuoteRailOptions(parseQuoteCurrencyOptions(rawList)),
  }
}
