/* ============================================================
   kyc/components/FxQuotesSection — Two-box Wise-style Transfer Quote
   converter powered by /api/meta/channels and POST /api/transfers/quote.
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
import { getQuoteRailOptions, quoteTransfer } from '../../../services/api'
import type { QuoteRailOption } from '../../../types/money'

type QuoteSide = {
  rail?: string
  currency?: string
  amount?: string
  fee?: string
  applicationFee?: string
  totalFee?: string
}

const CORRIDOR_PRESETS = [
  { label: 'USDC → EUR', src: 'base:USDC', dst: 'sepa:EUR' },
  { label: 'USD → EUR', src: 'ach:USD', dst: 'sepa:EUR' },
  { label: 'EUR → USD', src: 'sepa:EUR', dst: 'ach:USD' },
  { label: 'USD → GBP', src: 'ach:USD', dst: 'fp:GBP' },
  { label: 'USDC → AED', src: 'base:USDC', dst: 'mena_local:AED' },
] as const

const AMOUNT_PRESETS = ['100', '500', '1000', '5000'] as const

export function FxQuotesSection({ verified }: { verified: boolean }) {
  const [sources, setSources] = useState<QuoteRailOption[]>([])
  const [destinations, setDestinations] = useState<QuoteRailOption[]>([])
  const [railsLoaded, setRailsLoaded] = useState(false)
  const [srcId, setSrcId] = useState('')
  const [dstId, setDstId] = useState('')
  const [mode, setMode] = useState<'send' | 'receive'>('send')
  const [sendAmount, setSendAmount] = useState('1000')
  const [receiveAmount, setReceiveAmount] = useState('')
  const [quote, setQuote] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const reqSeqRef = useRef(0)

  useEffect(() => {
    let cancelled = false
    async function loadRails() {
      try {
        let data = await getQuoteRailOptions(verified)
        if (data.sources.length === 0 && data.destinations.length === 0 && verified) {
          data = await getQuoteRailOptions(false)
        }
        if (cancelled) return
        setSources(data.sources)
        setDestinations(data.destinations)
        const defaultSrc =
          data.sources.find((r) => r.id === 'base:USDC') ??
          data.sources.find((r) => r.currency === 'USD') ??
          data.sources[0]
        const defaultDst =
          data.destinations.find((r) => r.id === 'sepa:EUR' && r.id !== defaultSrc?.id) ??
          data.destinations.find((r) => r.id !== defaultSrc?.id) ??
          data.destinations[0]
        if (defaultSrc) setSrcId((prev) => (prev && data.sources.some((r) => r.id === prev) ? prev : defaultSrc.id))
        if (defaultDst) {
          setDstId((prev) =>
            prev && data.destinations.some((r) => r.id === prev) ? prev : defaultDst.id,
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
    void loadRails()
    return () => {
      cancelled = true
    }
  }, [verified])

  const sourceOptions = useMemo(
    () => sources.map((p) => ({ value: p.id, label: p.label })),
    [sources],
  )
  const destOptions = useMemo(
    () => destinations.map((p) => ({ value: p.id, label: p.label })),
    [destinations],
  )

  const srcPreset = sources.find((p) => p.id === srcId) ?? sources[0] ?? null
  const dstPreset = destinations.find((p) => p.id === dstId) ?? destinations[0] ?? null

  const availableCorridors = useMemo(
    () =>
      CORRIDOR_PRESETS.filter(
        (c) =>
          sources.some((s) => s.id === c.src) && destinations.some((d) => d.id === c.dst),
      ),
    [sources, destinations],
  )

  const canSwap =
    Boolean(srcPreset && dstPreset) &&
    sources.some((s) => s.id === dstPreset?.id) &&
    destinations.some((d) => d.id === srcPreset?.id)

  const activeAmount = mode === 'send' ? sendAmount : receiveAmount

  const fetchLiveQuote = useCallback(
    async (
      src: QuoteRailOption,
      dst: QuoteRailOption,
      quoteMode: 'send' | 'receive',
      rawAmount: string,
    ) => {
      const trimmed = rawAmount.trim()
      const parsed = Number(trimmed)
      if (!trimmed || !Number.isFinite(parsed) || parsed <= 0) return
      if (src.id === dst.id) {
        setNotice({ kind: 'error', message: 'Choose two different rail/currency pairs.' })
        return
      }

      const seq = ++reqSeqRef.current
      setBusy(true)
      setNotice(null)
      try {
        const res = await quoteTransfer({
          source: {
            rail: src.rail,
            currency: src.currency,
            amount: quoteMode === 'send' ? trimmed : '0',
          },
          destination: {
            rail: dst.rail,
            currency: dst.currency,
            amount: quoteMode === 'receive' ? trimmed : '0',
          },
        })
        if (seq !== reqSeqRef.current) return
        setQuote(res)
        const resSrc = (res.source ?? {}) as QuoteSide
        const resDst = (res.destination ?? {}) as QuoteSide
        if (quoteMode === 'send' && resDst.amount !== undefined) {
          setReceiveAmount(String(resDst.amount))
        } else if (quoteMode === 'receive' && resSrc.amount !== undefined) {
          setSendAmount(String(resSrc.amount))
        }
      } catch (err) {
        if (seq !== reqSeqRef.current) return
        setQuote(null)
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Could not fetch transfer quote.',
        })
      } finally {
        if (seq === reqSeqRef.current) setBusy(false)
      }
    },
    [],
  )

  // Auto-quote after a brief typing pause whenever inputs are valid and user is verified
  useEffect(() => {
    if (!verified || !railsLoaded || !srcPreset || !dstPreset) return
    const trimmed = activeAmount.trim()
    const parsed = Number(trimmed)
    if (!trimmed || !Number.isFinite(parsed) || parsed <= 0 || srcPreset.id === dstPreset.id) {
      return
    }
    const timer = window.setTimeout(() => {
      void fetchLiveQuote(srcPreset, dstPreset, mode, trimmed)
    }, 450)
    return () => window.clearTimeout(timer)
  }, [verified, railsLoaded, srcPreset, dstPreset, mode, activeAmount, fetchLiveQuote])

  function handleSwap() {
    if (!canSwap || !srcPreset || !dstPreset) return
    setSrcId(dstPreset.id)
    setDstId(srcPreset.id)
    setQuote(null)
    setNotice(null)
    if (mode === 'send') {
      setReceiveAmount('')
    } else {
      setSendAmount('')
    }
  }

  function handleSelectCorridor(src: string, dst: string) {
    setSrcId(src)
    setDstId(dst)
    setMode('send')
    setReceiveAmount('')
    setQuote(null)
    setNotice(null)
  }

  const qSrc = (quote?.source ?? {}) as QuoteSide
  const qDst = (quote?.destination ?? {}) as QuoteSide
  const fxRate = quote?.fxRate !== undefined ? Number(quote.fxRate) : null
  const fxMarkup = quote?.fxMarkup !== undefined ? Number(quote.fxMarkup) : null
  const expiresAt = quote?.expiresAt ? String(quote.expiresAt) : null
  const srcCur = qSrc.currency ?? srcPreset?.currency ?? ''
  const dstCur = qDst.currency ?? dstPreset?.currency ?? ''

  return (
    <SectionCard
      title="Transfer Quotes"
      subtitle="Select From and To, enter an amount, and see live rates and total fees."
      action={
        busy ? (
          <span className="rounded-full bg-spring px-3 py-1 text-[11px] font-bold text-ink">
            Updating…
          </span>
        ) : fxRate !== null && Number.isFinite(fxRate) ? (
          <span className="rounded-full bg-spring px-3 py-1 font-mono text-[11px] font-bold text-ink">
            1 {qDst.currency ?? dstPreset?.currency} = {fxRate.toFixed(4)}{' '}
            {qSrc.currency ?? srcPreset?.currency}
          </span>
        ) : null
      }
    >
      {!verified && (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-3.5 text-xs text-muted">
          Complete KYC &amp; Terms of Service above to request live transfer quotes.
        </p>
      )}

      <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-4" />

      {!railsLoaded ? (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
          Loading available rails and currencies…
        </p>
      ) : sources.length === 0 || destinations.length === 0 ? (
        <p className="mt-4 rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-xs text-muted">
          No transfer channels returned from the API right now.
        </p>
      ) : (
        <div className="mt-5 space-y-3">
          {availableCorridors.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11px] font-bold uppercase tracking-wider text-muted">
                Popular:
              </span>
              {availableCorridors.map((c) => {
                const active = srcId === c.src && dstId === c.dst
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

            <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-[1fr_220px]">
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
                {srcPreset && (
                  <CurrencyIcon
                    currency={srcPreset.currency}
                    fallback={srcPreset.currency.slice(0, 2)}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <Select
                    value={srcPreset?.id ?? ''}
                    onChange={(v) => {
                      setSrcId(v)
                      setQuote(null)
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

            <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-[1fr_220px]">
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
                {dstPreset && (
                  <CurrencyIcon
                    currency={dstPreset.currency}
                    fallback={dstPreset.currency.slice(0, 2)}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <Select
                    value={dstPreset?.id ?? ''}
                    onChange={(v) => {
                      setDstId(v)
                      setQuote(null)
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
              disabled={busy || !verified || !srcPreset || !dstPreset}
              onClick={() => {
                if (srcPreset && dstPreset) {
                  void fetchLiveQuote(srcPreset, dstPreset, mode, activeAmount)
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
            <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
              Fee &amp; Rate Details
            </p>
            {qSrc.fee !== undefined && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">Source rail fee ({qSrc.rail ?? srcPreset?.rail})</span>
                <span className="font-mono font-bold text-ink">
                  {qSrc.fee} {srcCur}
                </span>
              </div>
            )}
            {qDst.fee !== undefined && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">
                  Destination rail fee ({qDst.rail ?? dstPreset?.rail})
                </span>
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
