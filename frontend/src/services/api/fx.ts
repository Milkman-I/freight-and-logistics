/* ============================================================
   F&L services — public FX markets & quotes (src/services/api/fx.ts)
   ============================================================ */

import type { FxMarket, FxQuote } from '../../types/money'
import { apiRequest, extractList } from './client'

export async function getFxMarkets(): Promise<FxMarket[]> {
  const res = await apiRequest<unknown>('/api/fx/markets', { auth: false })
  return extractList(res, 'markets', 'items') as FxMarket[]
}

export async function getFxQuote(
  payload: {
    currency_in: string
    currency_out: string
    amount_in?: string
    amount_out?: string
  },
  signal?: AbortSignal,
): Promise<FxQuote> {
  return apiRequest<FxQuote>('/api/fx/quote', {
    method: 'POST',
    body: payload,
    auth: false,
    signal,
  })
}
