/* ============================================================
   kyc/components/FxQuotesSection — Live Transfer Quote calculator
   powered dynamically by /api/meta/channels and POST /api/transfers/quote.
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
import { getQuoteRailOptions, quoteTransfer } from '../../../services/api'
import type { QuoteRailOption } from '../../../types/money'

type QuoteSide = {
  rail?: string
  currency?: string
  amount?: string
  fee?: string
  totalFee?: string
}

export function FxQuotesSection({ verified }: { verified: boolean }) {
  const [sources, setSources] = useState<QuoteRailOption[]>([])
  const [destinations, setDestinations] = useState<QuoteRailOption[]>([])
  const [railsLoaded, setRailsLoaded] = useState(false)
  const [srcId, setSrcId] = useState('')
  const [dstId, setDstId] = useState('')
  const [mode, setMode] = useState<'send' | 'receive'>('send')
  const [amount, setAmount] = useState('1000')
  const [quote, setQuote] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)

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
        if (data.sources.length > 0) {
          setSrcId((prev) =>
            prev && data.sources.some((r) => r.id === prev) ? prev : data.sources[0].id,
          )
        }
        if (data.destinations.length > 0) {
          setDstId((prev) =>
            prev && data.destinations.some((r) => r.id === prev)
              ? prev
              : (data.destinations.find((r) => r.id !== data.sources[0]?.id)?.id ??
                data.destinations[0].id),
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
  const canSwap =
    Boolean(srcPreset && dstPreset) &&
    sources.some((s) => s.id === dstPreset?.id) &&
    destinations.some((d) => d.id === srcPreset?.id)

  function handleSwap() {
    if (!canSwap || !srcPreset || !dstPreset) return
    setSrcId(dstPreset.id)
    setDstId(srcPreset.id)
    setQuote(null)
    setNotice(null)
  }

  async function handleGetQuote(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    if (!srcPreset || !dstPreset) {
      setNotice({ kind: 'error', message: 'No rail channels loaded from API yet.' })
      return
    }
    const trimmed = amount.trim()
    const parsed = Number(trimmed)
    if (!trimmed || !Number.isFinite(parsed) || parsed <= 0) {
      setNotice({ kind: 'error', message: 'Enter a positive amount to quote.' })
      return
    }
    if (srcPreset.id === dstPreset.id) {
      setNotice({ kind: 'error', message: 'Choose two different rail/currency pairs.' })
      return
    }

    setBusy(true)
    try {
      const res = await quoteTransfer({
        source: {
          rail: srcPreset.rail,
          currency: srcPreset.currency,
          amount: mode === 'send' ? trimmed : '0',
        },
        destination: {
          rail: dstPreset.rail,
          currency: dstPreset.currency,
          amount: mode === 'receive' ? trimmed : '0',
        },
      })
      setQuote(res)
    } catch (err) {
      setQuote(null)
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch transfer quote.',
      })
    } finally {
      setBusy(false)
    }
  }

  const qSrc = (quote?.source ?? {}) as QuoteSide
  const qDst = (quote?.destination ?? {}) as QuoteSide
  const fxRate = quote?.fxRate !== undefined ? Number(quote.fxRate) : null
  const fxMarkup = quote?.fxMarkup !== undefined ? Number(quote.fxMarkup) : null
  const expiresAt = quote?.expiresAt ? String(quote.expiresAt) : null

  return (
    <SectionCard
      title="Transfer Quotes"
      subtitle="Get live rail-to-rail transfer pricing, fees, and FX rates."
      action={
        <div className="inline-flex rounded-full bg-[#163300] p-1">
          {(['send', 'receive'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => {
                setMode(m)
                setQuote(null)
              }}
              className={`rounded-full px-3.5 py-1 text-[11px] font-bold uppercase tracking-[0.06em] transition-colors ${
                mode === m ? 'bg-[#9FE870] text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
              }`}
            >
              {m === 'send' ? 'Send amount' : 'Receive amount'}
            </button>
          ))}
        </div>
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
        <form onSubmit={handleGetQuote} className="mt-5 space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_auto_1fr_1fr]">
            <div>
              <FieldLabel>From rail</FieldLabel>
              <Select
                value={srcPreset?.id ?? ''}
                onChange={(v) => {
                  setSrcId(v)
                  setQuote(null)
                }}
                options={sourceOptions}
              />
            </div>

            <div className="flex items-end">
              <button
                type="button"
                onClick={handleSwap}
                disabled={!canSwap}
                aria-label="Swap rails"
                className="flex h-11 w-full items-center justify-center rounded-2xl border border-line bg-fog px-3 text-sm font-bold text-ink transition-colors hover:border-moss disabled:pointer-events-none disabled:opacity-40 sm:w-11"
              >
                ⇄
              </button>
            </div>

            <div>
              <FieldLabel>To rail</FieldLabel>
              <Select
                value={dstPreset?.id ?? ''}
                onChange={(v) => {
                  setDstId(v)
                  setQuote(null)
                }}
                options={destOptions}
              />
            </div>

            <div>
              <FieldLabel>
                {mode === 'send'
                  ? `Send (${srcPreset?.currency ?? ''})`
                  : `Receive (${dstPreset?.currency ?? ''})`}
              </FieldLabel>
              <TextInput
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value)
                  setQuote(null)
                }}
                inputMode="decimal"
                placeholder="1000"
              />
            </div>
          </div>

          <PillButton type="submit" disabled={busy || !verified}>
            {busy ? 'Fetching quote…' : 'Get transfer quote'}
          </PillButton>
        </form>
      )}

      {quote && (
        <div className="mt-5 rounded-2xl border border-line bg-fog p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                Quoted transfer ({qSrc.rail} → {qDst.rail})
              </p>
              <p className="mt-1 text-xl font-black tracking-tight text-ink">
                {qSrc.amount ?? '—'} {qSrc.currency ?? srcPreset?.currency} → {qDst.amount ?? '—'}{' '}
                {qDst.currency ?? dstPreset?.currency}
              </p>
            </div>
            {fxRate !== null && Number.isFinite(fxRate) && (
              <span className="rounded-full bg-spring px-3 py-1 text-xs font-bold text-ink">
                1 {qDst.currency ?? dstPreset?.currency} = {fxRate.toFixed(6)}{' '}
                {qSrc.currency ?? srcPreset?.currency}
              </span>
            )}
          </div>

          <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-t border-line/70 pt-3 text-xs text-muted">
            {qSrc.totalFee && (
              <span>
                Source fee:{' '}
                <strong className="text-ink">
                  {qSrc.totalFee} {qSrc.currency ?? srcPreset?.currency}
                </strong>
              </span>
            )}
            {qDst.totalFee && (
              <span>
                Dest fee:{' '}
                <strong className="text-ink">
                  {qDst.totalFee} {qDst.currency ?? dstPreset?.currency}
                </strong>
              </span>
            )}
            {fxMarkup !== null && Number.isFinite(fxMarkup) && (
              <span>
                Markup: <strong className="text-ink">{fxMarkup} bps</strong>
              </span>
            )}
            {expiresAt && (
              <span>
                Expires:{' '}
                <strong className="text-ink">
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
    </SectionCard>
  )
}
