/* ============================================================
   kyc/components/FxQuotesSection — Two-box Wise-style Transfer Quote
   converter with currency-only picker & cheapest/fastest smart routing.
   ============================================================ */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  CurrencyIcon,
  type Notice,
  NoticeBanner,
  PillButton,
  SectionCard,
  Select,
} from '../../../components/ui'
import { estimateTransfer, getFxQuote, getQuoteCurrencyOptions } from '../../../services/api'
import type { QuoteCurrencyOption, QuoteRailCandidate } from '../../../types/money'

type QuoteSide = {
  rail?: string
  currency?: string
  amount?: string
  fee?: string
  applicationFee?: string
  totalFee?: string
}

type RoutePair = {
  src: QuoteRailCandidate
  dst: QuoteRailCandidate
  estCost: number
  speedScore: number
}

const CORRIDOR_PRESETS = [
  { label: 'AED → USDT', src: 'AED', dst: 'USDT' },
  { label: 'USDC → EUR', src: 'USDC', dst: 'EUR' },
  { label: 'USD → EUR', src: 'USD', dst: 'EUR' },
  { label: 'EUR → USD', src: 'EUR', dst: 'USD' },
  { label: 'USD → GBP', src: 'USD', dst: 'GBP' },
  { label: 'USDC → AED', src: 'USDC', dst: 'AED' },
] as const

const AMOUNT_PRESETS = ['100', '500', '1000', '5000'] as const

function rankRoutePairs(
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

export function FxQuotesSection({
  verified,
  canEstimate = verified,
}: {
  verified: boolean
  canEstimate?: boolean
}) {
  const [sources, setSources] = useState<QuoteCurrencyOption[]>([])
  const [destinations, setDestinations] = useState<QuoteCurrencyOption[]>([])
  const [railsLoaded, setRailsLoaded] = useState(false)
  const [srcCurrency, setSrcCurrency] = useState('')
  const [dstCurrency, setDstCurrency] = useState('')
  const [mode, setMode] = useState<'send' | 'receive'>('send')
  const [sendAmount, setSendAmount] = useState('1000')
  const [receiveAmount, setReceiveAmount] = useState('')
  const [quote, setQuote] = useState<Record<string, unknown> | null>(null)
  const [selectedRoute, setSelectedRoute] = useState<RoutePair | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const reqSeqRef = useRef(0)

  useEffect(() => {
    let cancelled = false
    async function loadCurrencies() {
      try {
        const data = await getQuoteCurrencyOptions(false)
        if (cancelled) return
        setSources(data.sources)
        setDestinations(data.destinations)
        const defaultSrc =
          data.sources.find((c) => c.currency === 'USDC') ??
          data.sources.find((c) => c.currency === 'USD') ??
          data.sources[0]
        const defaultDst =
          data.destinations.find(
            (c) => c.currency === 'EUR' && c.currency !== defaultSrc?.currency,
          ) ??
          data.destinations.find((c) => c.currency !== defaultSrc?.currency) ??
          data.destinations[0]
        if (defaultSrc) {
          setSrcCurrency((prev) =>
            prev && data.sources.some((c) => c.currency === prev) ? prev : defaultSrc.currency,
          )
        }
        if (defaultDst) {
          setDstCurrency((prev) =>
            prev && data.destinations.some((c) => c.currency === prev)
              ? prev
              : defaultDst.currency,
          )
        }
      } catch {
        if (!cancelled) {
          setSources([])
          setDestinations([])
        }
      } finally {
        if (!cancelled) setRailsLoaded(true)
      }
    }
    void loadCurrencies()
    return () => {
      cancelled = true
    }
  }, [verified])

  const sourceOptions = useMemo(
    () => sources.map((c) => ({ value: c.currency, label: c.currency })),
    [sources],
  )
  const destOptions = useMemo(
    () => destinations.map((c) => ({ value: c.currency, label: c.currency })),
    [destinations],
  )

  const srcOption = sources.find((c) => c.currency === srcCurrency) ?? sources[0] ?? null
  const dstOption = destinations.find((c) => c.currency === dstCurrency) ?? destinations[0] ?? null

  const availableCorridors = useMemo(
    () =>
      CORRIDOR_PRESETS.filter(
        (c) =>
          sources.some((s) => s.currency === c.src) &&
          destinations.some((d) => d.currency === c.dst),
      ),
    [sources, destinations],
  )

  const canSwap =
    Boolean(srcOption && dstOption) &&
    sources.some((s) => s.currency === dstOption?.currency) &&
    destinations.some((d) => d.currency === srcOption?.currency)

  const activeAmount = mode === 'send' ? sendAmount : receiveAmount

  const fetchLiveQuote = useCallback(
    async (
      src: QuoteCurrencyOption,
      dst: QuoteCurrencyOption,
      quoteMode: 'send' | 'receive',
      rawAmount: string,
    ) => {
      const trimmed = rawAmount.trim()
      const parsed = Number(trimmed)
      if (!trimmed || !Number.isFinite(parsed) || parsed <= 0) return
      if (src.currency === dst.currency) {
        setNotice({ kind: 'error', message: 'Choose two different currencies.' })
        return
      }

      const candidates = rankRoutePairs(src, dst, parsed)
      if (candidates.length === 0) {
        setNotice({ kind: 'error', message: 'No available route for this currency pair.' })
        return
      }

      const seq = ++reqSeqRef.current
      setBusy(true)
      setNotice(null)

      if (!canEstimate) {
        try {
          const fx = await getFxQuote({
            currency_in: src.currency,
            currency_out: dst.currency,
            ...(quoteMode === 'send' ? { amount_in: trimmed } : { amount_out: trimmed }),
          })
          if (seq !== reqSeqRef.current) return
          setQuote({
            source: { currency: fx.currencyIn, amount: fx.amountIn },
            destination: { currency: fx.currencyOut, amount: fx.amountOut },
            fxRate: fx.rate,
            fxMarkup: fx.markupBps,
          })
          setSelectedRoute(candidates[0])
          if (quoteMode === 'send' && fx.amountOut !== undefined) {
            setReceiveAmount(String(fx.amountOut))
          } else if (quoteMode === 'receive' && fx.amountIn !== undefined) {
            setSendAmount(String(fx.amountIn))
          }
          setBusy(false)
          return
        } catch (err) {
          if (seq !== reqSeqRef.current) return
          setQuote(null)
          setSelectedRoute(null)
          setNotice({
            kind: 'error',
            message: err instanceof Error ? err.message : 'Could not fetch public FX quote.',
          })
          setBusy(false)
          return
        }
      }

      let lastErr: unknown = null
      for (const route of candidates.slice(0, 4)) {
        try {
          const payload = {
            source: {
              rail: route.src.rail,
              currency: src.currency,
              amount: quoteMode === 'send' ? trimmed : '0',
              ...(route.src.channelType === 'static_deposit'
                ? { channel_type: 'static_deposit' }
                : {}),
            },
            destination: {
              rail: route.dst.rail,
              currency: dst.currency,
              amount: quoteMode === 'receive' ? trimmed : '0',
            },
          }
          const res = await estimateTransfer(payload)
          if (seq !== reqSeqRef.current) return
          setQuote(res)
          setSelectedRoute(route)
          const resSrc = (res.source ?? {}) as QuoteSide
          const resDst = (res.destination ?? {}) as QuoteSide
          if (quoteMode === 'send' && resDst.amount !== undefined) {
            setReceiveAmount(String(resDst.amount))
          } else if (quoteMode === 'receive' && resSrc.amount !== undefined) {
            setSendAmount(String(resSrc.amount))
          }
          setBusy(false)
          return
        } catch (err) {
          lastErr = err
          if (seq !== reqSeqRef.current) return
        }
      }

      if (seq !== reqSeqRef.current) return
      setQuote(null)
      setSelectedRoute(null)
      setNotice({
        kind: 'error',
        message: lastErr instanceof Error ? lastErr.message : 'Could not fetch transfer quote.',
      })
      setBusy(false)
    },
    [canEstimate],
  )

  useEffect(() => {
    if (!railsLoaded || !srcOption || !dstOption) return
    const trimmed = activeAmount.trim()
    const parsed = Number(trimmed)
    if (
      !trimmed ||
      !Number.isFinite(parsed) ||
      parsed <= 0 ||
      srcOption.currency === dstOption.currency
    ) {
      return
    }
    const timer = window.setTimeout(() => {
      void fetchLiveQuote(srcOption, dstOption, mode, trimmed)
    }, 450)
    return () => window.clearTimeout(timer)
  }, [railsLoaded, srcOption, dstOption, mode, activeAmount, fetchLiveQuote])

  function handleSwap() {
    if (!canSwap || !srcOption || !dstOption) return
    setSrcCurrency(dstOption.currency)
    setDstCurrency(srcOption.currency)
    setQuote(null)
    setSelectedRoute(null)
    setNotice(null)
    if (mode === 'send') {
      setReceiveAmount('')
    } else {
      setSendAmount('')
    }
  }

  function handleSelectCorridor(src: string, dst: string) {
    setSrcCurrency(src)
    setDstCurrency(dst)
    setMode('send')
    setReceiveAmount('')
    setQuote(null)
    setSelectedRoute(null)
    setNotice(null)
  }

  const qSrc = (quote?.source ?? {}) as QuoteSide
  const qDst = (quote?.destination ?? {}) as QuoteSide
  const fxRate = quote?.fxRate !== undefined ? Number(quote.fxRate) : null
  const fxMarkup = quote?.fxMarkup !== undefined ? Number(quote.fxMarkup) : null
  const expiresAt = quote?.expiresAt ? String(quote.expiresAt) : null
  const srcCur = qSrc.currency ?? srcOption?.currency ?? ''
  const dstCur = qDst.currency ?? dstOption?.currency ?? ''

  return (
    <SectionCard
      title="Transfer Quotes"
      subtitle="Pick From and To currencies — we automatically choose the cheapest, fastest route."
      action={
        busy ? (
          <span className="rounded-full bg-spring px-3 py-1 text-[11px] font-bold text-ink">
            Updating…
          </span>
        ) : fxRate !== null && Number.isFinite(fxRate) ? (
          <span className="rounded-full bg-spring px-3 py-1 font-mono text-[11px] font-bold text-ink">
            1 {dstCur} = {fxRate.toFixed(4)} {srcCur}
          </span>
        ) : null
      }
    >
      {!canEstimate && (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-3.5 text-xs text-muted">
          Showing live public FX rates. Complete onboarding above to see exact rail &amp; platform fees.
        </p>
      )}

      <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-4" />

      {!railsLoaded ? (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
          Loading available currencies…
        </p>
      ) : sources.length === 0 || destinations.length === 0 ? (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
          No transfer currencies returned from the API right now.
        </p>
      ) : (
        <div className="mt-5 space-y-3">
          {availableCorridors.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11px] font-bold uppercase tracking-wider text-muted">
                Popular:
              </span>
              {availableCorridors.map((c) => {
                const active = srcCur === c.src && dstCur === c.dst
                return (
                  <button
                    key={c.label}
                    type="button"
                    onClick={() => handleSelectCorridor(c.src, c.dst)}
                    className={`rounded-full border px-3 py-1 text-[11px] font-bold transition-colors ${
                      active
                        ? 'border-[#163300] bg-[#163300] text-[#9FE870]'
                        : 'border-line bg-fog text-ink hover:border-moss'
                    }`}
                  >
                    {c.label}
                  </button>
                )
              })}
            </div>
          )}

          {/* Box 1: You send (From) */}
          <div className="rounded-2xl border border-line bg-fog/65 p-4 transition-colors focus-within:border-moss focus-within:bg-paper">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                From · You send
              </span>
              <div className="flex items-center gap-1">
                {AMOUNT_PRESETS.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => {
                      setMode('send')
                      setSendAmount(preset)
                      setReceiveAmount('')
                    }}
                    className={`rounded-full px-2.5 py-0.5 font-mono text-[11px] font-bold transition-colors ${
                      mode === 'send' && sendAmount.trim() === preset
                        ? 'bg-[#163300] text-[#9FE870]'
                        : 'bg-paper text-muted hover:text-ink'
                    }`}
                  >
                    {Number(preset).toLocaleString()}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-[1fr_170px]">
              <input
                value={sendAmount}
                onChange={(e) => {
                  setMode('send')
                  setSendAmount(e.target.value)
                  setReceiveAmount('')
                  setQuote(null)
                }}
                inputMode="decimal"
                placeholder="1000"
                aria-label="You send amount"
                className="w-full bg-transparent font-mono text-2xl font-black tracking-tight text-ink outline-none placeholder:text-muted/40 sm:text-3xl"
              />
              <div className="flex items-center gap-2">
                {srcOption && (
                  <CurrencyIcon
                    currency={srcOption.currency}
                    fallback={srcOption.currency.slice(0, 2)}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <Select
                    value={srcOption?.currency ?? ''}
                    onChange={(v) => {
                      setSrcCurrency(v)
                      setQuote(null)
                      setSelectedRoute(null)
                    }}
                    options={sourceOptions}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Center Swap Connector */}
          <div className="relative flex items-center justify-center py-0.5">
            <div className="h-px w-full bg-line" />
            <button
              type="button"
              onClick={handleSwap}
              disabled={!canSwap}
              aria-label="Swap From and To"
              className="absolute flex h-9 w-9 items-center justify-center rounded-full border border-line bg-paper text-sm font-black text-ink shadow-sm transition-transform hover:scale-105 hover:border-moss disabled:pointer-events-none disabled:opacity-40"
            >
              ⇅
            </button>
          </div>

          {/* Box 2: Recipient gets (To) */}
          <div className="rounded-2xl border border-line bg-fog/65 p-4 transition-colors focus-within:border-moss focus-within:bg-paper">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
                To · Recipient gets
              </span>
              <span className="text-[11px] font-medium text-muted">
                {mode === 'receive' ? 'Exact target amount' : 'Calculated live (editable)'}
              </span>
            </div>

            <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-[1fr_170px]">
              <input
                value={receiveAmount}
                onChange={(e) => {
                  setMode('receive')
                  setReceiveAmount(e.target.value)
                  setSendAmount('')
                  setQuote(null)
                }}
                inputMode="decimal"
                placeholder={busy && mode === 'send' ? 'Calculating…' : '0.00'}
                aria-label="Recipient gets amount"
                className="w-full bg-transparent font-mono text-2xl font-black tracking-tight text-ink outline-none placeholder:text-muted/40 sm:text-3xl"
              />
              <div className="flex items-center gap-2">
                {dstOption && (
                  <CurrencyIcon
                    currency={dstOption.currency}
                    fallback={dstOption.currency.slice(0, 2)}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <Select
                    value={dstOption?.currency ?? ''}
                    onChange={(v) => {
                      setDstCurrency(v)
                      setQuote(null)
                      setSelectedRoute(null)
                    }}
                    options={destOptions}
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <PillButton
              type="button"
              disabled={busy || !verified || !srcOption || !dstOption}
              onClick={() => {
                if (srcOption && dstOption) {
                  void fetchLiveQuote(srcOption, dstOption, mode, activeAmount)
                }
              }}
            >
              {busy ? 'Calculating…' : 'Refresh quote'}
            </PillButton>

            {expiresAt && (
              <span className="text-xs text-muted">
                Quote valid until{' '}
                <strong className="font-mono text-ink">
                  {new Date(expiresAt).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit',
                  })}
                </strong>
              </span>
            )}
          </div>
        </div>
      )}

      {quote && (
        <div className="mt-4 rounded-2xl border border-moss/25 bg-spring/45 p-4 text-xs">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                You send
              </p>
              <p className="mt-0.5 font-mono text-sm font-extrabold text-ink">
                {qSrc.amount ?? '—'} {srcCur}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Total fees
              </p>
              <p className="mt-0.5 font-mono text-sm font-extrabold text-ink">
                {qSrc.totalFee ? `${qSrc.totalFee} ${srcCur}` : ''}
                {qSrc.totalFee && qDst.totalFee ? ' + ' : ''}
                {qDst.totalFee ? `${qDst.totalFee} ${dstCur}` : ''}
                {!qSrc.totalFee && !qDst.totalFee ? '0.00' : ''}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                Recipient gets
              </p>
              <p className="mt-0.5 font-mono text-sm font-extrabold text-[#163300]">
                {qDst.amount ?? '—'} {dstCur}
              </p>
            </div>
          </div>

          <div className="mt-3 space-y-1.5 border-t border-moss/20 pt-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
                Fee &amp; Rate Details
              </p>
              {selectedRoute && (
                <span className="rounded-full bg-paper/80 px-2.5 py-0.5 text-[10px] font-bold text-[#163300]">
                  Cheapest &amp; fastest · {selectedRoute.dst.speed}
                </span>
              )}
            </div>
            {qSrc.fee !== undefined && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">Source transfer fee</span>
                <span className="font-mono font-bold text-ink">
                  {qSrc.fee} {srcCur}
                </span>
              </div>
            )}
            {qDst.fee !== undefined && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">Destination payout fee</span>
                <span className="font-mono font-bold text-ink">
                  {qDst.fee} {dstCur}
                </span>
              </div>
            )}
            {(qSrc.applicationFee !== undefined || qDst.applicationFee !== undefined) && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">F&amp;L platform fee</span>
                <span className="font-mono font-bold text-ink">
                  {qSrc.applicationFee ? `${qSrc.applicationFee} ${srcCur}` : ''}
                  {qSrc.applicationFee && qDst.applicationFee ? ' + ' : ''}
                  {qDst.applicationFee ? `${qDst.applicationFee} ${dstCur}` : ''}
                </span>
              </div>
            )}
            {fxRate !== null && Number.isFinite(fxRate) && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">Quoted FX rate</span>
                <span className="font-mono font-bold text-ink">
                  1 {dstCur} = {fxRate.toFixed(6)} {srcCur}
                </span>
              </div>
            )}
            {fxMarkup !== null && Number.isFinite(fxMarkup) && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">FX spread markup</span>
                <span className="font-mono font-bold text-ink">{fxMarkup} bps</span>
              </div>
            )}
          </div>
        </div>
      )}
    </SectionCard>
  )
}
