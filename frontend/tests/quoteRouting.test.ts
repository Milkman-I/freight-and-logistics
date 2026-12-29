import { describe, it, expect, vi, beforeEach } from 'vitest'
import type { QuoteCurrencyOption, QuoteRailCandidate } from '../src/types/money'

vi.mock('../src/services/api', () => ({
  estimateTransfer: vi.fn(),
  getFxQuote: vi.fn(),
}))

import { estimateTransfer, getFxQuote } from '../src/services/api'
import { fetchBestQuote, rankRoutePairs } from '../src/features/transfers/quoteRouting'

const makeCandidate = (overrides: Partial<QuoteRailCandidate> = {}): QuoteRailCandidate => ({
  rail: 'base',
  railDisplayName: 'Base',
  channelType: 'deposit',
  feeBps: 10,
  feeFixed: 0,
  speed: 'Instant',
  speedRank: 1,
  ...overrides,
})

const makeOpt = (currency: string, channels: QuoteRailCandidate[]): QuoteCurrencyOption => ({
  currency,
  channels,
})

describe('rankRoutePairs', () => {
  it('sorts pairs by lowest estimated cost, then lowest speedScore, then deposit channelType', () => {
    const srcOpt = makeOpt('USD', [
      makeCandidate({
        rail: 'wire',
        channelType: 'static_deposit',
        feeBps: 0,
        feeFixed: 5,
        speedRank: 2,
      }),
      makeCandidate({
        rail: 'ach_static',
        channelType: 'static_deposit',
        feeBps: 10,
        feeFixed: 0,
        speedRank: 1,
      }),
      makeCandidate({
        rail: 'ach_deposit',
        channelType: 'deposit',
        feeBps: 10,
        feeFixed: 0,
        speedRank: 1,
      }),
      makeCandidate({
        rail: 'card',
        channelType: 'deposit',
        feeBps: 10,
        feeFixed: 0,
        speedRank: 3,
      }),
    ])
    const dstOpt = makeOpt('EUR', [
      makeCandidate({
        rail: 'sepa',
        channelType: 'withdrawal',
        feeBps: 20,
        feeFixed: 1,
        speedRank: 1,
      }),
    ])

    const ranked = rankRoutePairs(srcOpt, dstOpt, 1000)

    expect(ranked).toHaveLength(4)
    expect(ranked.map((p) => p.src.rail)).toEqual(['ach_deposit', 'ach_static', 'card', 'wire'])
    expect(ranked[0].estCost).toBeCloseTo(4, 6)
    expect(ranked[0].speedScore).toBe(2)
    expect(ranked[3].estCost).toBeCloseTo(8, 6)
  })

  it('returns an empty list when either side has no channels', () => {
    expect(rankRoutePairs(makeOpt('USD', []), makeOpt('EUR', [makeCandidate()]), 100)).toEqual([])
    expect(rankRoutePairs(makeOpt('USD', [makeCandidate()]), makeOpt('EUR', []), 100)).toEqual([])
  })
})

describe('fetchBestQuote', () => {
  const srcOpt = makeOpt('USD', [makeCandidate({ rail: 'ach' })])
  const dstOpt = makeOpt('EUR', [makeCandidate({ rail: 'sepa', channelType: 'withdrawal' })])

  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('returns aborted immediately when signal is already aborted', async () => {
    const controller = new AbortController()
    controller.abort()

    const result = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '100',
      canEstimate: true,
      candidates: rankRoutePairs(srcOpt, dstOpt, 100),
      signal: controller.signal,
    })

    expect(result).toEqual({ status: 'aborted' })
    expect(estimateTransfer).not.toHaveBeenCalled()
    expect(getFxQuote).not.toHaveBeenCalled()
  })

  it('uses getFxQuote when canEstimate is false and maps send vs receive amounts', async () => {
    vi.mocked(getFxQuote).mockResolvedValueOnce({
      currencyIn: 'USD',
      currencyOut: 'EUR',
      amountIn: '100',
      amountOut: '92.15',
      rate: 0.9215,
      markupBps: 25,
      createdAt: '2026-01-01T00:00:00Z',
    })

    const sendResult = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '100',
      canEstimate: false,
      candidates: [],
    })

    expect(getFxQuote).toHaveBeenCalledWith(
      { currency_in: 'USD', currency_out: 'EUR', amount_in: '100' },
      undefined,
    )
    expect(sendResult).toEqual({
      status: 'ok',
      quote: {
        source: { currency: 'USD', amount: '100' },
        destination: { currency: 'EUR', amount: '92.15' },
        fxRate: 0.9215,
        fxMarkup: 25,
      },
      receiveAmount: '92.15',
    })

    vi.mocked(getFxQuote).mockResolvedValueOnce({
      currencyIn: 'USD',
      currencyOut: 'EUR',
      amountIn: '108.50',
      amountOut: '100',
      rate: 0.9216,
      markupBps: 25,
      createdAt: '2026-01-01T00:00:00Z',
    })

    const receiveResult = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'receive',
      trimmedAmount: '100',
      canEstimate: false,
      candidates: [],
    })

    expect(getFxQuote).toHaveBeenLastCalledWith(
      { currency_in: 'USD', currency_out: 'EUR', amount_out: '100' },
      undefined,
    )
    expect(receiveResult).toMatchObject({ status: 'ok', sendAmount: '108.50' })
  })

  it('returns aborted or error when getFxQuote rejects', async () => {
    vi.mocked(getFxQuote).mockRejectedValueOnce(new DOMException('Aborted', 'AbortError'))
    const aborted = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '100',
      canEstimate: false,
      candidates: [],
    })
    expect(aborted).toEqual({ status: 'aborted' })

    vi.mocked(getFxQuote).mockRejectedValueOnce(new Error('FX service unavailable'))
    const errored = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '100',
      canEstimate: false,
      candidates: [],
    })
    expect(errored).toEqual({ status: 'error', message: 'FX service unavailable' })
  })

  it('tries at most 4 candidates, falls back on failure, and tags static_deposit channel_type', async () => {
    const candidates = [
      {
        src: makeCandidate({ rail: 'r1', channelType: 'static_deposit' }),
        dst: makeCandidate({ rail: 'sepa', channelType: 'withdrawal' }),
        estCost: 1,
        speedScore: 1,
      },
      {
        src: makeCandidate({ rail: 'r2', channelType: 'deposit' }),
        dst: makeCandidate({ rail: 'sepa', channelType: 'withdrawal' }),
        estCost: 2,
        speedScore: 1,
      },
      {
        src: makeCandidate({ rail: 'r3' }),
        dst: makeCandidate({ rail: 'sepa' }),
        estCost: 3,
        speedScore: 1,
      },
      {
        src: makeCandidate({ rail: 'r4' }),
        dst: makeCandidate({ rail: 'sepa' }),
        estCost: 4,
        speedScore: 1,
      },
      {
        src: makeCandidate({ rail: 'r5' }),
        dst: makeCandidate({ rail: 'sepa' }),
        estCost: 5,
        speedScore: 1,
      },
    ]

    vi.mocked(estimateTransfer)
      .mockRejectedValueOnce(new Error('Route 1 unavailable'))
      .mockResolvedValueOnce({
        source: { rail: 'r2', currency: 'USD', amount: '250' },
        destination: { rail: 'sepa', currency: 'EUR', amount: '230.50' },
      })

    const res = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '250',
      canEstimate: true,
      candidates,
    })

    expect(estimateTransfer).toHaveBeenCalledTimes(2)
    expect(vi.mocked(estimateTransfer).mock.calls[0][0]).toEqual({
      source: { rail: 'r1', currency: 'USD', amount: '250', channel_type: 'static_deposit' },
      destination: { rail: 'sepa', currency: 'EUR', amount: '0' },
    })
    expect(vi.mocked(estimateTransfer).mock.calls[1][0]).toEqual({
      source: { rail: 'r2', currency: 'USD', amount: '250' },
      destination: { rail: 'sepa', currency: 'EUR', amount: '0' },
    })
    expect(res).toEqual({
      status: 'ok',
      quote: {
        source: { rail: 'r2', currency: 'USD', amount: '250' },
        destination: { rail: 'sepa', currency: 'EUR', amount: '230.50' },
      },
      receiveAmount: '230.50',
    })

    vi.clearAllMocks()
    vi.mocked(estimateTransfer).mockRejectedValue(new Error('All routes failed'))
    const allFail = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'receive',
      trimmedAmount: '100',
      canEstimate: true,
      candidates,
    })
    expect(estimateTransfer).toHaveBeenCalledTimes(4)
    expect(allFail).toEqual({ status: 'error', message: 'All routes failed' })
  })

  it('returns aborted when estimateTransfer rejects with AbortError', async () => {
    const controller = new AbortController()
    vi.mocked(estimateTransfer).mockImplementationOnce(async () => {
      controller.abort()
      throw new DOMException('Aborted', 'AbortError')
    })

    const res = await fetchBestQuote({
      src: srcOpt,
      dst: dstOpt,
      quoteMode: 'send',
      trimmedAmount: '100',
      canEstimate: true,
      candidates: rankRoutePairs(srcOpt, dstOpt, 100),
      signal: controller.signal,
    })

    expect(res).toEqual({ status: 'aborted' })
    expect(estimateTransfer).toHaveBeenCalledTimes(1)
  })
})
