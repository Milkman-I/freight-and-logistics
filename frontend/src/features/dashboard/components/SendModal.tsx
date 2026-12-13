/* ============================================================
   Send Money Modal — 3-step transfer flow (Details -> Quote -> Result)
   with recipient builder & one-click funding address copy.
   ============================================================ */

import { useEffect, useMemo, useState } from 'react'
import {
  FieldLabel,
  type Notice,
  NoticeBanner,
  PillButton,
  Select,
  StatusPill,
  TextInput,
} from '../../../components/ui'
import { useCopy } from '../../../hooks/useCopy'
import {
  createTransfer,
  deleteRecipient,
  getAvailableBankChannels,
  getMetaSchemas,
  getQuoteRailOptions,
  quoteTransfer,
} from '../../../services/api'
import type {
  AvailableBankChannel,
  CreateTransferResponse,
  QuoteRailOption,
  RecipientRow,
  WalletRow,
} from '../../../types/money'
import { RecipientForm } from './RecipientForm'

const CRYPTO_SCHEMAS = new Set(['evm', 'solana', 'starknet', 'tron'])

export function SendModal({
  wallets,
  recipients,
  settlementRail,
  onClose,
  onCreated,
}: {
  wallets: WalletRow[]
  recipients: RecipientRow[]
  settlementRail: string
  onClose: () => void
  onCreated: () => Promise<void>
}) {
  const [sourceWalletId, setSourceWalletId] = useState<string>(() => {
    const primary = wallets.find((w) => w.is_primary) ?? wallets[0]
    return primary?.id ?? ''
  })
  const [selectedRecipientId, setSelectedRecipientId] = useState<string>(
    () => recipients[0]?.id ?? '',
  )
  const [amount, setAmount] = useState('100.00')
  const [memo, setMemo] = useState('')
  const [quoteRes, setQuoteRes] = useState<Record<string, unknown> | null>(null)
  const [idempotencyKey, setIdempotencyKey] = useState<string>('')
  const [result, setResult] = useState<CreateTransferResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const { isCopied, copy } = useCopy()

  const [schemaOptions, setSchemaOptions] = useState<{ value: string; label: string }[]>([])
  const [sourceRails, setSourceRails] = useState<QuoteRailOption[]>([])
  const [quoteRails, setQuoteRails] = useState<QuoteRailOption[]>([])
  const [bankChannels, setBankChannels] = useState<AvailableBankChannel[]>([])
  const [showNewRec, setShowNewRec] = useState(false)
  const [cryptoToken, setCryptoToken] = useState('')
  const [purposeCode, setPurposeCode] = useState('')

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  useEffect(() => {
    let cancelled = false
    async function loadMeta() {
      const [schemas, railData, banks] = await Promise.all([
        getMetaSchemas().catch(() => []),
        getQuoteRailOptions(true).catch(() => ({ sources: [], destinations: [] })),
        getAvailableBankChannels(undefined, true).catch(() => []),
      ])
      if (cancelled) return
      setSchemaOptions(schemas)
      setSourceRails(railData.sources)
      setQuoteRails(railData.destinations)
      setBankChannels(banks)
    }
    void loadMeta()
    return () => {
      cancelled = true
    }
  }, [])

  const recipientId =
    selectedRecipientId && recipients.some((r) => r.id === selectedRecipientId)
      ? selectedRecipientId
      : (recipients[0]?.id ?? '')

  const selectedRecipient = recipients.find((r) => r.id === recipientId) ?? null
  const recSchemaValue = selectedRecipient?.schema || ''
  const recCurrency =
    typeof selectedRecipient?.details?.currency === 'string'
      ? selectedRecipient.details.currency.toUpperCase()
      : ''
  const isCryptoRecipient = CRYPTO_SCHEMAS.has(recSchemaValue)
  const matchedWithdrawal =
    quoteRails.find(
      (r) => r.schemas?.includes(recSchemaValue) && (!recCurrency || r.currency === recCurrency),
    ) ??
    quoteRails.find((r) => r.schemas?.includes(recSchemaValue)) ??
    null
  const matchedBank = bankChannels.find((c) => c.schema_in === recSchemaValue) ?? null
  const purposeCodeOptions = matchedWithdrawal?.purposeCodes ?? []
  const effectivePurposeCode =
    purposeCode && purposeCodeOptions.includes(purposeCode)
      ? purposeCode
      : (purposeCodeOptions[0] ?? '')

  const bankRailSet = useMemo(() => {
    const rails = new Set(bankChannels.map((b) => b.rail))
    for (const r of [...sourceRails, ...quoteRails]) {
      if (r.schemas?.some((s) => s.startsWith('bank_'))) {
        rails.add(r.rail)
      }
    }
    return rails
  }, [bankChannels, sourceRails, quoteRails])

  const targetRail = recSchemaValue === 'evm' ? settlementRail : recSchemaValue
  const cryptoTokenOptions = Array.from(
    new Set(
      quoteRails
        .filter((r) => (isCryptoRecipient ? r.rail === targetRail : !bankRailSet.has(r.rail)))
        .map((r) => r.currency),
    ),
  ).map((t) => ({ value: t, label: t }))

  const effectiveCryptoToken =
    cryptoToken && cryptoTokenOptions.some((o) => o.value === cryptoToken)
      ? cryptoToken
      : (cryptoTokenOptions[0]?.value ?? 'USDC')

  const payFromOptions = useMemo(() => {
    const walletOpts = wallets.map((w) => ({
      value: w.id,
      label: `${w.kind === 'due_vault' ? 'Due MPC Vault' : `External (${w.network_family})`} · ${w.address.slice(0, 8)}…`,
    }))
    const fiatOpts = sourceRails
      .filter((r) => bankRailSet.has(r.rail))
      .map((r) => ({
        value: `__fiat__:${r.rail}:${r.currency}`,
        label: `Bank transfer (${r.label})`,
      }))
    return [...walletOpts, ...fiatOpts]
  }, [wallets, sourceRails, bankRailSet])

  const effectiveSourceValue =
    sourceWalletId && payFromOptions.some((o) => o.value === sourceWalletId)
      ? sourceWalletId
      : (payFromOptions[0]?.value ?? '')

  const isFiatSource = effectiveSourceValue.startsWith('__fiat__:')
  const [, fiatSrcRail = '', fiatSrcCurrency = ''] = isFiatSource
    ? effectiveSourceValue.split(':')
    : []
  const selectedWallet = wallets.find((w) => w.id === effectiveSourceValue) ?? null
  const walletRail = selectedWallet?.network_family === 'starknet' ? 'starknet' : settlementRail

  const dstRail = isCryptoRecipient
    ? recSchemaValue === 'solana'
      ? 'solana'
      : settlementRail
    : (matchedWithdrawal?.rail ?? matchedBank?.rail ?? '')
  const dstCurrency = isCryptoRecipient
    ? effectiveCryptoToken
    : (matchedWithdrawal?.currency ?? matchedBank?.currency_in ?? '')
  const srcRail = isFiatSource ? fiatSrcRail : walletRail
  const srcCurrency = isFiatSource
    ? fiatSrcCurrency
    : isCryptoRecipient
      ? effectiveCryptoToken
      : (matchedBank?.currency_out ?? 'USDT')

  const activeStep = result ? 3 : quoteRes ? 2 : 1

  function resetQuote() {
    setQuoteRes(null)
    setIdempotencyKey('')
  }

  async function handleQuote() {
    setNotice(null)
    const parsedAmount = Number(amount.trim())
    if (!amount.trim() || !Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setNotice({ kind: 'error', message: 'Enter a positive transfer amount.' })
      return
    }
    if (!srcRail || !srcCurrency || !dstRail || !dstCurrency) {
      setNotice({ kind: 'error', message: 'Select a valid funding source and recipient rail.' })
      return
    }
    setBusy(true)
    resetQuote()
    try {
      const res = await quoteTransfer({
        source: { rail: srcRail, currency: srcCurrency, amount: amount.trim() },
        destination: { rail: dstRail, currency: dstCurrency, amount: '0' },
      })
      setQuoteRes(res)
      setIdempotencyKey(crypto.randomUUID())
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not fetch quote.',
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleSend() {
    setNotice(null)
    const token = String(quoteRes?.token || quoteRes?.quote || '')
    if (!token || !recipientId) {
      setNotice({ kind: 'error', message: 'Get a quote and choose a recipient first.' })
      return
    }
    const extId = idempotencyKey || crypto.randomUUID()
    if (!idempotencyKey) setIdempotencyKey(extId)

    setBusy(true)
    try {
      const res = await createTransfer({
        quote_token: token,
        recipient_id: recipientId,
        source_wallet_id: isFiatSource || !effectiveSourceValue ? null : effectiveSourceValue,
        memo: memo.trim() || null,
        purpose_code: effectivePurposeCode || null,
        external_id: extId,
      })
      setResult(res)
      setNotice({
        kind: 'success',
        message: `Transfer created (${res.execution_mode.replace(/_/g, ' ')}).`,
      })
      await onCreated()
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Transfer failed.',
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleDeleteRecipient() {
    if (!recipientId) return
    setNotice(null)
    setBusy(true)
    try {
      await deleteRecipient(recipientId)
      setSelectedRecipientId('')
      resetQuote()
      setNotice({ kind: 'success', message: 'Recipient removed.' })
      await onCreated()
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Could not delete recipient.',
      })
    } finally {
      setBusy(false)
    }
  }

  const quoteDst = quoteRes?.destination as Record<string, unknown> | undefined
  const quoteSrc = quoteRes?.source as Record<string, unknown> | undefined
  const fundingAddress =
    result?.funding_address?.details?.address ?? result?.funding_address?.address

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-[#0B1A04]/70 p-4 py-8 backdrop-blur-sm sm:items-center"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        onClick={(e) => e.stopPropagation()}
        className="dialog-in relative my-auto w-full max-w-lg rounded-[32px] border border-line bg-paper p-6 shadow-[0_28px_72px_rgba(0,0,0,0.45)] sm:p-7"
      >
        <div className="flex items-start justify-between gap-3 border-b border-line pb-4">
          <div>
            <h2 className="flex items-center gap-2.5 text-xl font-black tracking-tight text-ink">
              <span className="h-2.5 w-2.5 rounded-full bg-ink" aria-hidden />
              Send money
            </h2>
            <p className="mt-1 pl-5 text-xs text-muted">
              Live quoted payout across supported rails
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-fog text-xs font-bold text-muted transition-colors hover:bg-spring hover:text-ink"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        {/* 3-Step Pill Track */}
        <div className="mt-4 grid grid-cols-3 gap-1 rounded-full bg-[#163300] p-1 text-center text-[10px] font-bold uppercase tracking-[0.06em] sm:gap-1.5 sm:text-[11px]">
          {[
            { n: 1, label: '1. Details' },
            { n: 2, label: '2. Quote' },
            { n: 3, label: '3. Sent' },
          ].map((s) => (
            <div
              key={s.n}
              className={`rounded-full py-1.5 transition-colors ${
                activeStep === s.n
                  ? 'bg-[#9FE870] text-[#163300]'
                  : activeStep > s.n
                    ? 'bg-[#244711] text-[#9FE870]'
                    : 'text-[#A9BCA0]'
              }`}
            >
              {s.label}
            </div>
          ))}
        </div>

        <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} className="mt-4" />

        {result ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-2xl border border-moss/25 bg-spring/45 p-5">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                  <svg
                    viewBox="0 0 24 24"
                    className="h-5 w-5"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={2.5}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden
                  >
                    <path d="m5 13 4 4L19 7" />
                  </svg>
                </span>
                <div className="min-w-0">
                  <p className="text-base font-black tracking-tight text-ink">
                    {result.execution_mode === 'vault_submitted'
                      ? 'Payment sent successfully'
                      : result.execution_mode === 'funding_address'
                        ? 'Send crypto to complete transfer'
                        : result.execution_mode === 'fiat_instructions'
                          ? 'Bank transfer instructions ready'
                          : 'Transfer recorded'}
                  </p>
                  <p className="text-xs text-muted">
                    {result.execution_mode === 'vault_submitted'
                      ? 'Signed by your MPC Vault and submitted for settlement.'
                      : result.execution_mode === 'funding_address'
                        ? 'Transfer the exact amount to the deposit address below.'
                        : result.execution_mode === 'fiat_instructions'
                          ? 'Send the transfer from your bank using the details below.'
                          : `Status: ${result.transfer.status.replace(/_/g, ' ')}`}
                  </p>
                </div>
              </div>

              <div className="mt-4 space-y-2 rounded-2xl border border-line bg-paper p-4 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted">You sent</span>
                  <span className="font-mono font-bold text-ink">
                    {String(quoteSrc?.amount ?? amount)} {srcCurrency}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted">Recipient gets</span>
                  <span className="font-mono font-bold text-[#163300]">
                    {String(quoteDst?.amount ?? '—')} {dstCurrency}
                  </span>
                </div>
                {selectedRecipient?.label && (
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-muted">Recipient</span>
                    <span className="font-semibold text-ink">{selectedRecipient.label}</span>
                  </div>
                )}
                <div className="flex items-center justify-between gap-2 border-t border-line pt-2">
                  <span className="text-muted">Status</span>
                  <StatusPill tone="ok">
                    {result.execution_mode === 'vault_submitted' &&
                    result.transfer.status === 'awaiting_funds'
                      ? 'Submitted'
                      : result.transfer.status.replace(/_/g, ' ')}
                  </StatusPill>
                </div>
              </div>

              {typeof fundingAddress === 'string' && fundingAddress && (
                <div className="mt-3 rounded-2xl border border-line bg-paper p-3.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                      Send {srcCurrency} on {srcRail} to
                    </p>
                    <button
                      type="button"
                      onClick={() => void copy(fundingAddress)}
                      className="text-[11px] font-bold text-moss underline dark:text-lime"
                    >
                      {isCopied() ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                  <p className="mt-1 break-all font-mono text-xs font-bold text-ink">
                    {fundingAddress}
                  </p>
                </div>
              )}

              {result.execution_mode === 'fiat_instructions' &&
                result.transfer_instructions &&
                typeof result.transfer_instructions === 'object' && (
                  <div className="mt-3 space-y-1.5 rounded-2xl border border-line bg-paper p-3.5 text-xs">
                    {Object.entries(result.transfer_instructions as Record<string, unknown>).map(
                      ([k, v]) =>
                        v !== null && v !== undefined && v !== '' ? (
                          <div key={k} className="flex items-center justify-between gap-2">
                            <span className="capitalize text-muted">
                              {k.replace(/([A-Z])/g, ' $1').replace(/_/g, ' ')}
                            </span>
                            <span className="font-mono font-bold text-ink">{String(v)}</span>
                          </div>
                        ) : null,
                    )}
                  </div>
                )}
            </div>
            <PillButton onClick={onClose} className="w-full">
              Done
            </PillButton>
          </div>
        ) : (
          <div className="mt-6 space-y-4">
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-bold text-ink">Recipient</span>
                <div className="flex items-center gap-3">
                  {!showNewRec && recipientId && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleDeleteRecipient()}
                      className="text-xs font-bold text-danger underline underline-offset-2 disabled:opacity-50"
                    >
                      Remove
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setShowNewRec((s) => !s)}
                    className="text-xs font-bold text-moss underline underline-offset-2 dark:text-lime"
                  >
                    {showNewRec ? 'Choose existing' : '+ Add recipient'}
                  </button>
                </div>
              </div>

              {showNewRec ? (
                <RecipientForm
                  schemaOptions={schemaOptions}
                  busy={busy}
                  setBusy={setBusy}
                  setNotice={setNotice}
                  onCreated={async (created) => {
                    setSelectedRecipientId(created.id)
                    setShowNewRec(false)
                    resetQuote()
                    setNotice({ kind: 'success', message: 'Recipient added.' })
                    await onCreated()
                  }}
                />
              ) : recipients.length === 0 ? (
                <p className="rounded-2xl border border-dashed border-line bg-fog/50 p-3.5 text-xs text-muted">
                  No saved recipients yet — click &ldquo;+ Add recipient&rdquo; above.
                </p>
              ) : (
                <Select
                  value={recipientId}
                  onChange={(v) => {
                    setSelectedRecipientId(v)
                    resetQuote()
                  }}
                  options={recipients.map((r) => ({
                    value: r.id,
                    label: `${r.label || 'Recipient'} (${r.schema || 'bank'})`,
                  }))}
                />
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className={isCryptoRecipient ? '' : 'sm:col-span-2'}>
                <FieldLabel>Pay from</FieldLabel>
                {payFromOptions.length === 0 ? (
                  <p className="rounded-2xl border border-dashed border-line bg-fog/50 p-3 text-xs text-muted">
                    Loading available funding sources…
                  </p>
                ) : (
                  <Select
                    value={effectiveSourceValue}
                    onChange={(v) => {
                      setSourceWalletId(v)
                      resetQuote()
                    }}
                    options={payFromOptions}
                  />
                )}
              </div>
              {isCryptoRecipient && cryptoTokenOptions.length > 0 && (
                <div>
                  <FieldLabel>Destination token</FieldLabel>
                  <Select
                    value={effectiveCryptoToken}
                    onChange={(v) => {
                      setCryptoToken(v)
                      resetQuote()
                    }}
                    options={cryptoTokenOptions}
                  />
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <FieldLabel>Amount ({srcCurrency || '—'})</FieldLabel>
                <TextInput
                  value={amount}
                  onChange={(e) => {
                    setAmount(e.target.value)
                    resetQuote()
                  }}
                  inputMode="decimal"
                  className="font-mono font-bold"
                />
              </div>
              <div>
                <FieldLabel>Memo (optional)</FieldLabel>
                <TextInput
                  value={memo}
                  onChange={(e) => setMemo(e.target.value)}
                  placeholder="Invoice #104"
                />
              </div>
            </div>

            {purposeCodeOptions.length > 0 && (
              <div>
                <FieldLabel>Purpose code</FieldLabel>
                <Select
                  value={effectivePurposeCode}
                  onChange={setPurposeCode}
                  options={purposeCodeOptions.map((code) => ({
                    value: code,
                    label: code.replace(/_/g, ' '),
                  }))}
                />
              </div>
            )}

            {quoteRes && (
              <div className="rounded-2xl border border-moss/25 bg-spring/60 p-4 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-muted">
                    Quoted payout
                  </span>
                  {quoteSrc?.fee !== undefined && (
                    <span className="font-mono text-[11px] font-semibold text-muted">
                      Fee: {String(quoteSrc.fee)} {srcCurrency}
                    </span>
                  )}
                </div>
                <p className="mt-1.5 font-mono text-sm font-extrabold text-ink">
                  {String(quoteSrc?.amount ?? amount)} {srcCurrency} →{' '}
                  <span className="text-[#163300]">
                    {String(quoteDst?.amount ?? '—')} {dstCurrency}
                  </span>
                </p>
              </div>
            )}

            <div className="flex gap-3 pt-2">
              <PillButton
                variant="secondary"
                onClick={() => void handleQuote()}
                disabled={busy || !recipientId}
                className="flex-1"
              >
                {busy && !quoteRes ? 'Quoting…' : 'Get Quote'}
              </PillButton>
              <PillButton
                onClick={() => void handleSend()}
                disabled={busy || !quoteRes}
                className="flex-1"
              >
                {busy && quoteRes ? 'Sending…' : 'Confirm & Send'}
              </PillButton>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
