/* ============================================================
   quoteRouting — route pair ranking & live quote fetching with AbortSignal.
   ============================================================ */

import { estimateTransfer, getFxQuote } from '../../services/api'
import type { QuoteCurrencyOption, QuoteRailCandidate } from '../../types/money'

export type QuoteSide = {
  rail?: string
  currency?: string
  amount?: string
  fee?: string
  applicationFee?: string
  totalFee?: string
}

export type RoutePair = {
  src: QuoteRailCandidate
  dst: QuoteRailCandidate
  estCost: number
  speedScore: number
}

export type FetchBestQuoteResult =
  | { status: 'aborted' }
  | {
      status: 'ok'
      quote: Record<string, unknown>
      receiveAmount?: string
      sendAmount?: string
    }
  | { status: 'error'; message: string }

function isAbortError(err: unknown, signal?: AbortSignal): boolean {
  if (signal?.aborted) return true
  return err instanceof DOMException && err.name === 'AbortError'
}

export function rankRoutePairs(
  srcOpt: QuoteCurrencyOption,
  dstOpt: QuoteCurrencyOption,
  amount: number,
): RoutePair[] {
  const pairs: RoutePair[] = []
  for (const src of srcOpt.channels) {
    for (const dst of dstOpt.channels) {
      const srcCost = (amount * src.feeBps) / 10000 + src.feeFixed
      const dstCost = (amount * dst.feeBps) / 10000 + dst.feeFixed
      pairs.push({
        src,
        dst,
        estCost: srcCost + dstCost,
        speedScore: src.speedRank + dst.speedRank,
      })
    }
  }
  pairs.sort((a, b) => {
    if (Math.abs(a.estCost - b.estCost) > 1e-6) return a.estCost - b.estCost
    if (a.speedScore !== b.speedScore) return a.speedScore - b.speedScore
    if (a.src.channelType !== b.src.channelType) {
      return a.src.channelType === 'deposit' ? -1 : 1
    }
    return 0
  })
  return pairs
}

export async function fetchBestQuote({
  src,
  dst,
  quoteMode,
  trimmedAmount,
  canEstimate,
  candidates,
  signal,
}: {
  src: QuoteCurrencyOption
  dst: QuoteCurrencyOption
  quoteMode: 'send' | 'receive'
  trimmedAmount: string
  canEstimate: boolean
  candidates: RoutePair[]
  signal?: AbortSignal
}): Promise<FetchBestQuoteResult> {
  if (signal?.aborted) {
    return { status: 'aborted' }
  }

  if (!canEstimate) {
    try {
      const fx = await getFxQuote(
        {
          currency_in: src.currency,
          currency_out: dst.currency,
          ...(quoteMode === 'send' ? { amount_in: trimmedAmount } : { amount_out: trimmedAmount }),
        },
        signal,
      )
      if (signal?.aborted) return { status: 'aborted' }
      return {
        status: 'ok',
        quote: {
          source: { currency: fx.currencyIn, amount: fx.amountIn },
          destination: { currency: fx.currencyOut, amount: fx.amountOut },
          fxRate: fx.rate,
          fxMarkup: fx.markupBps,
        },
        ...(quoteMode === 'send' && fx.amountOut !== undefined
          ? { receiveAmount: String(fx.amountOut) }
          : {}),
        ...(quoteMode === 'receive' && fx.amountIn !== undefined
          ? { sendAmount: String(fx.amountIn) }
          : {}),
      }
    } catch (err) {
      if (isAbortError(err, signal)) return { status: 'aborted' }
      return {
        status: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch public FX quote.',
      }
    }
  }

  let lastErr: unknown = null
  for (const route of candidates.slice(0, 4)) {
    if (signal?.aborted) return { status: 'aborted' }
    try {
      const payload = {
        source: {
          rail: route.src.rail,
          currency: src.currency,
          amount: quoteMode === 'send' ? trimmedAmount : '0',
          ...(route.src.channelType === 'static_deposit'
            ? { channel_type: 'static_deposit' as const }
            : {}),
        },
        destination: {
          rail: route.dst.rail,
          currency: dst.currency,
          amount: quoteMode === 'receive' ? trimmedAmount : '0',
        },
      }
      const res = await estimateTransfer(payload, signal)
      if (signal?.aborted) return { status: 'aborted' }
      const resSrc = (res.source ?? {}) as QuoteSide
      const resDst = (res.destination ?? {}) as QuoteSide
      return {
        status: 'ok',
        quote: res,
        ...(quoteMode === 'send' && resDst.amount !== undefined
          ? { receiveAmount: String(resDst.amount) }
          : {}),
        ...(quoteMode === 'receive' && resSrc.amount !== undefined
          ? { sendAmount: String(resSrc.amount) }
          : {}),
      }
    } catch (err) {
      if (isAbortError(err, signal)) return { status: 'aborted' }
      lastErr = err
    }
  }

  return {
    status: 'error',
    message: lastErr instanceof Error ? lastErr.message : 'Could not fetch transfer quote.',
  }
}
