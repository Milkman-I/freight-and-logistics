/* ============================================================
   kyc/components/FxQuotesSection — Live FX market rate & quote calculator.
   ============================================================ */

import { useEffect, useMemo, useState } from 'react'
import {
  FieldLabel,
  type Notice,
  NoticeBanner,
  PillButton,
  SectionCard,
  Select,
  TextInput,
} from '../../../components/ui'
import { getFxMarkets, getFxQuote } from '../../../services/api'
import type { FxMarket, FxQuote } from '../../../types/money'

const FALLBACK_CURRENCIES = ['USD', 'EUR', 'GBP', 'USDC', 'EURC']

export function FxQuotesSection() {
  const [markets, setMarkets] = useState<FxMarket[]>([])
  const [currencyIn, setCurrencyIn] = useState('USD')
  const [currencyOut, setCurrencyOut] = useState('EUR')
  const [amountIn, setAmountIn] = useState('1000')
  const [quote, setQuote] = useState<FxQuote | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)

  useEffect(() => {
    void getFxMarkets()
      .then((list) => setMarkets(list))
      .catch(() => null)
  }, [])

  const currencies = useMemo(() => {
    const set = new Set<string>(FALLBACK_CURRENCIES)
    for (const m of markets) {
      const [base, target] = m.pair.split('/')
      if (base) set.add(base)
      if (target) set.add(target)
    }
    return Array.from(set).sort()
  }, [markets])

  const currencyOptions = useMemo(
    () => currencies.map((c) => ({ value: c, label: c })),
    [currencies],
  )

  function handleSwap() {
    setCurrencyIn(currencyOut)
    setCurrencyOut(currencyIn)
    setQuote(null)
    setNotice(null)
  }

  async function handleGetQuote(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    const trimmed = amountIn.trim()
    const parsed = Number(trimmed)
    if (!trimmed || !Number.isFinite(parsed) || parsed <= 0) {
      setNotice({ kind: 'error', message: 'Enter a positive amount to quote.' })
      return
    }
    if (currencyIn === currencyOut) {
      setNotice({ kind: 'error', message: 'Choose two different currencies.' })
      return
    }

    setBusy(true)
    try {
      const res = await getFxQuote({
        currency_in: currencyIn,
        currency_out: currencyOut,
        amount_in: trimmed,
      })
      setQuote(res)
    } catch (err) {
      setQuote(null)
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch FX quote.',
      })
    } finally {
      setBusy(false)
    }
  }

  const outNum = quote ? Number(quote.amountOut) : NaN
  const formattedOut = Number.isFinite(outNum)
    ? outNum.toLocaleString('en-US', { maximumFractionDigits: 4 })
    : (quote?.amountOut ?? '—')

  return (
    <SectionCard
      title="FX Quotes"
      subtitle="Check live cross-currency conversion rates and spreads before sending."
    >
      <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-4" />

      <form onSubmit={handleGetQuote} className="mt-5 space-y-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_auto_1fr_1fr]">
          <div>
            <FieldLabel>From</FieldLabel>
            <Select
              value={currencyIn}
              onChange={(v) => {
                setCurrencyIn(v)
                setQuote(null)
              }}
              options={currencyOptions}
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={handleSwap}
              aria-label="Swap currencies"
              className="flex h-11 w-full items-center justify-center rounded-2xl border border-line bg-fog px-3 text-sm font-bold text-ink transition-colors hover:border-moss sm:w-11"
            >
              ⇄
            </button>
          </div>

          <div>
            <FieldLabel>To</FieldLabel>
            <Select
              value={currencyOut}
              onChange={(v) => {
                setCurrencyOut(v)
                setQuote(null)
              }}
              options={currencyOptions}
            />
          </div>

          <div>
            <FieldLabel>Amount ({currencyIn})</FieldLabel>
            <TextInput
              value={amountIn}
              onChange={(e) => {
                setAmountIn(e.target.value)
                setQuote(null)
              }}
              placeholder="1000"
            />
          </div>
        </div>

        <PillButton type="submit" disabled={busy}>
          {busy ? 'Fetching quote…' : 'Get FX quote'}
        </PillButton>
      </form>

      {quote && (
        <div className="mt-5 rounded-2xl border border-line bg-fog p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                Estimated conversion
              </p>
              <p className="mt-1 text-xl font-black tracking-tight text-ink">
                {quote.amountIn} {quote.currencyIn} → {formattedOut} {quote.currencyOut}
              </p>
            </div>
            <span className="rounded-full bg-spring px-3 py-1 text-xs font-bold text-ink">
              1 {quote.currencyIn} = {quote.rate.toFixed(4)} {quote.currencyOut}
            </span>
          </div>

          <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-t border-line/70 pt-3 text-xs text-muted">
            <span>
              Markup: <strong className="text-ink">{quote.markupBps} bps</strong> (
              {(quote.markupBps / 100).toFixed(2)}%)
            </span>
            <span>
              Quoted:{' '}
              <strong className="text-ink">
                {new Date(quote.createdAt).toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit',
                })}
              </strong>
            </span>
          </div>
        </div>
      )}
    </SectionCard>
  )
}
