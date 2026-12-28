/* ============================================================
   FxQuotesSection — Two-box Wise-style Transfer Quote
   converter with currency-only picker & cheapest/fastest smart routing.
   ============================================================ */

import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  type Notice,
  NoticeBanner,
  PillButton,
  SectionCard,
  Select,
} from '../../../components/ui'
import { getQuoteCurrencyOptions } from '../../../services/api'
import type { QuoteCurrencyOption } from '../../../types/money'
import { currencyFlagUrl } from '../../../utils/accounts'
import { fetchBestQuote, type QuoteSide, rankRoutePairs } from '../quoteRouting'

const AMOUNT_PRESETS = ['100', '500', '1000', '5000'] as const

function QuoteAmountBox({
  label,
  headerRight,
  value,
  onAmountChange,
  placeholder,
  ariaLabel,
  currency,
  currencyOptions,
  onCurrencyChange,
}: {
  label: string
  headerRight: ReactNode
  value: string
  onAmountChange: (v: string) => void
  placeholder: string
  ariaLabel: string
  currency: string
  currencyOptions: { value: string; label: string; icon?: string }[]
  onCurrencyChange: (v: string) => void
}) {
  return (
    <div className="rounded-2xl border border-line bg-fog/65 p-4 transition-colors focus-within:border-moss focus-within:bg-paper">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-muted">
          {label}
        </span>
        {headerRight}
      </div>

      <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-[1fr_148px]">
        <input
          value={value}
          onChange={(e) => onAmountChange(e.target.value)}
          inputMode="decimal"
          placeholder={placeholder}
          aria-label={ariaLabel}
          className="w-full bg-transparent font-mono text-2xl font-black tracking-tight text-ink outline-none placeholder:text-muted/40 sm:text-3xl"
        />
        <Select value={currency} onChange={onCurrencyChange} options={currencyOptions} />
      </div>
    </div>
  )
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
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      abortRef.current?.abort()
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    async function loadCurrencies() {
      try {
        const data = await getQuoteCurrencyOptions(canEstimate)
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
            prev && data.destinations.some((c) => c.currency === prev) ? prev : defaultDst.currency,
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
  }, [canEstimate])

  const sourceOptions = useMemo(
    () =>
      sources.map((c) => ({
        value: c.currency,
        label: c.currency,
        icon: currencyFlagUrl(c.currency) ?? undefined,
      })),
    [sources],
  )
  const destOptions = useMemo(
    () =>
      destinations.map((c) => ({
        value: c.currency,
        label: c.currency,
        icon: currencyFlagUrl(c.currency) ?? undefined,
      })),
    [destinations],
  )

  const srcOption = useMemo(
    () => sources.find((c) => c.currency === srcCurrency) ?? sources[0] ?? null,
    [sources, srcCurrency],
  )
  const dstOption = useMemo(
    () => destinations.find((c) => c.currency === dstCurrency) ?? destinations[0] ?? null,
    [destinations, dstCurrency],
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

      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setBusy(true)
      setNotice(null)

      try {
        const res = await fetchBestQuote({
          src,
          dst,
          quoteMode,
          trimmedAmount: trimmed,
          canEstimate,
          candidates,
          signal: controller.signal,
        })
        if (controller.signal.aborted || abortRef.current !== controller) return

        if (res.status === 'ok') {
          setQuote(res.quote)
          if (res.receiveAmount !== undefined) {
            setReceiveAmount(res.receiveAmount)
          } else if (res.sendAmount !== undefined) {
            setSendAmount(res.sendAmount)
          }
        } else if (res.status === 'error') {
          setQuote(null)
          setNotice({ kind: 'error', message: res.message })
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null
          if (mountedRef.current) setBusy(false)
        }
      }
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
    return () => {
      window.clearTimeout(timer)
      abortRef.current?.abort()
    }
  }, [railsLoaded, srcOption, dstOption, mode, activeAmount, fetchLiveQuote])

  function handleSwap() {
    if (!canSwap || !srcOption || !dstOption) return
    setSrcCurrency(dstOption.currency)
    setDstCurrency(srcOption.currency)
    setQuote(null)
    setNotice(null)
    if (mode === 'send') {
      setReceiveAmount('')
    } else {
      setSendAmount('')
    }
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
            1 {srcCur} = {fxRate.toFixed(4)} {dstCur}
          </span>
        ) : null
      }
    >
      {!canEstimate && (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-3.5 text-xs text-muted">
          Showing live public FX rates. Complete onboarding above to see exact rail &amp; platform
          fees.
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
          <QuoteAmountBox
            label="From · You send"
            headerRight={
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
            }
            value={sendAmount}
            onAmountChange={(v) => {
              setMode('send')
              setSendAmount(v)
              setReceiveAmount('')
              setQuote(null)
            }}
            placeholder="1000"
            ariaLabel="You send amount"
            currency={srcOption?.currency ?? ''}
            currencyOptions={sourceOptions}
            onCurrencyChange={(v) => {
              setSrcCurrency(v)
              setReceiveAmount('')
              setQuote(null)
            }}
          />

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

          <QuoteAmountBox
            label="To · Recipient gets"
            headerRight={
              <span className="text-[11px] font-medium text-muted">
                {mode === 'receive' ? 'Exact target amount' : 'Calculated live (editable)'}
              </span>
            }
            value={receiveAmount}
            onAmountChange={(v) => {
              setMode('receive')
              setReceiveAmount(v)
              setSendAmount('')
              setQuote(null)
            }}
            placeholder={busy && mode === 'send' ? 'Calculating…' : '0.00'}
            ariaLabel="Recipient gets amount"
            currency={dstOption?.currency ?? ''}
            currencyOptions={destOptions}
            onCurrencyChange={(v) => {
              setDstCurrency(v)
              setSendAmount('')
              setQuote(null)
            }}
          />

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <PillButton
              type="button"
              disabled={busy || !srcOption || !dstOption}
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
              <p className="mt-0.5 font-mono text-sm font-extrabold text-ink dark:text-lime">
                {qDst.amount ?? '—'} {dstCur}
              </p>
            </div>
          </div>
          {fxMarkup !== null && Number.isFinite(fxMarkup) && (
            <div className="mt-3 flex items-center justify-between gap-2 border-t border-moss/20 pt-2.5">
              <span className="text-muted">FX spread markup</span>
              <span className="font-mono font-bold text-ink">{fxMarkup} bps</span>
            </div>
          )}
        </div>
      )}
    </SectionCard>
  )
}
