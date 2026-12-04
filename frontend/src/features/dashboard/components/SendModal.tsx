/* ============================================================
   Send Money Modal — 3-step transfer flow (Details -> Quote -> Result)
   with recipient builder & one-click funding address copy.
   ============================================================ */

import { useState } from 'react'
import {
  FieldLabel,
  type Notice,
  NoticeBanner,
  PillButton,
  Select,
  StatusPill,
  TextInput,
} from '../../../components/ui'
import { createRecipient, createTransfer, quoteTransfer } from '../../../services/api'
import type { CreateTransferResponse, RecipientRow, WalletRow } from '../../../types/money'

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
  const [recipientId, setRecipientId] = useState<string>(() => recipients[0]?.id ?? '')
  const [amount, setAmount] = useState('100.00')
  const [memo, setMemo] = useState('')
  const [quoteRes, setQuoteRes] = useState<Record<string, unknown> | null>(null)
  const [result, setResult] = useState<CreateTransferResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [copiedAddr, setCopiedAddr] = useState(false)

  // New recipient sub-form
  const [showNewRec, setShowNewRec] = useState(false)
  const [recName, setRecName] = useState('')
  const [recSchema, setRecSchema] = useState<'bank_us' | 'bank_sepa'>('bank_us')
  const [recRouting, setRecRouting] = useState('')
  const [recAccount, setRecAccount] = useState('')
  const [recIban, setRecIban] = useState('')

  const selectedRecipient = recipients.find((r) => r.id === recipientId) ?? null
  const isSepaRecipient = selectedRecipient?.schema === 'bank_sepa'
  const dstRail = isSepaRecipient ? 'sepa' : 'ach'
  const dstCurrency = isSepaRecipient ? 'EUR' : 'USD'
  const isFiatSource = sourceWalletId === '__fiat__'
  const srcRail = isFiatSource ? (isSepaRecipient ? 'sepa' : 'ach') : settlementRail
  const srcCurrency = isFiatSource ? dstCurrency : isSepaRecipient ? 'EURC' : 'USDC'

  const activeStep = result ? 3 : quoteRes ? 2 : 1

  async function handleCreateRecipient(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    if (!recName.trim()) {
      setNotice({ kind: 'error', message: 'Enter a recipient name.' })
      return
    }
    const details: Record<string, unknown> =
      recSchema === 'bank_us'
        ? {
            schema: 'bank_us',
            routingNumber: recRouting.trim(),
            accountNumber: recAccount.trim(),
            accountName: recName.trim(),
          }
        : {
            schema: 'bank_sepa',
            IBAN: recIban.trim(),
            accountName: recName.trim(),
          }
    setBusy(true)
    try {
      const created = await createRecipient({
        name: recName.trim(),
        is_external: true,
        details,
      })
      setRecipientId(created.id)
      setShowNewRec(false)
      setRecName('')
      setRecRouting('')
      setRecAccount('')
      setRecIban('')
      setNotice({ kind: 'success', message: 'Recipient added.' })
      await onCreated()
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to create recipient.',
      })
    } finally {
      setBusy(false)
    }
  }

  async function handleQuote() {
    setNotice(null)
    if (!amount || Number(amount) <= 0) {
      setNotice({ kind: 'error', message: 'Enter a positive transfer amount.' })
      return
    }
    setBusy(true)
    setQuoteRes(null)
    try {
      const res = await quoteTransfer({
        source: { rail: srcRail, currency: srcCurrency, amount: amount.trim() },
        destination: { rail: dstRail, currency: dstCurrency },
      })
      setQuoteRes(res)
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
    setBusy(true)
    try {
      const res = await createTransfer({
        quote_token: token,
        recipient_id: recipientId,
        source_wallet_id: isFiatSource || !sourceWalletId ? null : sourceWalletId,
        memo: memo.trim() || null,
        external_id: crypto.randomUUID(),
      })
      setResult(res)
      setNotice({
        kind: 'success',
        message: `Transfer created (${res.execution_mode.replace('_', ' ')}).`,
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

  async function copyFundingAddress(addr: string) {
    await navigator.clipboard.writeText(addr)
    setCopiedAddr(true)
    window.setTimeout(() => setCopiedAddr(false), 1800)
  }

  const quoteDst = quoteRes?.destination as Record<string, unknown> | undefined
  const quoteSrc = quoteRes?.source as Record<string, unknown> | undefined
  const fundingAddress = result?.funding_address?.details?.address

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1A04]/70 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        onClick={(e) => e.stopPropagation()}
        className="dialog-in max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-[32px] border border-line bg-paper p-7 shadow-[0_28px_72px_rgba(0,0,0,0.45)]"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2.5 text-xl font-black tracking-tight text-ink">
              <span className="h-2.5 w-2.5 rounded-full bg-ink" aria-hidden />
              Send money
            </h2>
            <p className="mt-1 pl-5 text-xs text-muted">
              Live quoted payout across USD &amp; EUR rails
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-line bg-fog text-xs font-bold text-muted transition-colors hover:bg-spring hover:text-ink"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        {/* 3-Step Pill Track */}
        <div className="mt-5 grid grid-cols-3 gap-1.5 rounded-full bg-[#163300] p-1 text-center text-[11px] font-bold uppercase tracking-[0.06em]">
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

        <NoticeBanner
          notice={notice}
          onDismiss={() => setNotice(null)}
          className="mt-4"
        />

        {result ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-2xl border border-line bg-fog p-5">
              <StatusPill tone="ok">{result.execution_mode.replace(/_/g, ' ')}</StatusPill>
              <p className="mt-3 text-sm font-bold text-ink">
                Transfer status: {result.transfer.status}
              </p>
              {typeof fundingAddress === 'string' && fundingAddress && (
                <div className="mt-3 rounded-2xl border border-line bg-paper p-3.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                      Send {srcCurrency} on {srcRail} to
                    </p>
                    <button
                      type="button"
                      onClick={() => void copyFundingAddress(fundingAddress)}
                      className="text-[11px] font-bold text-moss underline dark:text-lime"
                    >
                      {copiedAddr ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                  <p className="mt-1 break-all font-mono text-xs font-bold text-ink">
                    {fundingAddress}
                  </p>
                </div>
              )}
              {result.transfer_instructions && (
                <pre className="mt-3 overflow-x-auto rounded-2xl border border-line bg-paper p-3 text-xs text-ink">
                  {JSON.stringify(result.transfer_instructions, null, 2)}
                </pre>
              )}
            </div>
            <PillButton onClick={onClose} className="w-full">
              Done
            </PillButton>
          </div>
        ) : (
          <div className="mt-6 space-y-4">
            {/* Recipient */}
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-bold text-ink">Recipient</span>
                <button
                  type="button"
                  onClick={() => setShowNewRec((s) => !s)}
                  className="text-xs font-bold text-moss underline underline-offset-2 dark:text-lime"
                >
                  {showNewRec ? 'Choose existing' : '+ Add recipient'}
                </button>
              </div>

              {showNewRec ? (
                <form
                  onSubmit={handleCreateRecipient}
                  className="space-y-3 rounded-2xl border border-line bg-fog p-4"
                >
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <TextInput
                      value={recName}
                      onChange={(e) => setRecName(e.target.value)}
                      placeholder="Recipient name"
                      className="bg-paper"
                    />
                    <Select
                      value={recSchema}
                      onChange={(v) => setRecSchema(v as 'bank_us' | 'bank_sepa')}
                      options={[
                        { value: 'bank_us', label: 'US Bank (ACH)' },
                        { value: 'bank_sepa', label: 'EUR Bank (SEPA)' },
                      ]}
                    />
                  </div>
                  {recSchema === 'bank_us' ? (
                    <div className="grid grid-cols-2 gap-2.5">
                      <TextInput
                        value={recRouting}
                        onChange={(e) => setRecRouting(e.target.value)}
                        placeholder="Routing number"
                        className="bg-paper"
                      />
                      <TextInput
                        value={recAccount}
                        onChange={(e) => setRecAccount(e.target.value)}
                        placeholder="Account number"
                        className="bg-paper"
                      />
                    </div>
                  ) : (
                    <TextInput
                      value={recIban}
                      onChange={(e) => setRecIban(e.target.value)}
                      placeholder="IBAN (e.g. DE89...)"
                      className="bg-paper"
                    />
                  )}
                  <PillButton type="submit" size="sm" disabled={busy}>
                    Save recipient
                  </PillButton>
                </form>
              ) : recipients.length === 0 ? (
                <p className="rounded-2xl border border-dashed border-line bg-fog/50 p-3.5 text-xs text-muted">
                  No saved recipients yet — click &ldquo;+ Add recipient&rdquo; above.
                </p>
              ) : (
                <Select
                  value={recipientId}
                  onChange={(v) => {
                    setRecipientId(v)
                    setQuoteRes(null)
                  }}
                  options={recipients.map((r) => ({
                    value: r.id,
                    label: `${r.label || 'Recipient'} (${r.schema || 'bank'})`,
                  }))}
                />
              )}
            </div>

            {/* Funding Source */}
            <div>
              <FieldLabel>Pay from</FieldLabel>
              <Select
                value={sourceWalletId || '__fiat__'}
                onChange={(v) => {
                  setSourceWalletId(v)
                  setQuoteRes(null)
                }}
                options={[
                  ...wallets.map((w) => ({
                    value: w.id,
                    label: `${w.kind === 'due_vault' ? 'Due MPC Vault' : `External (${w.network_family})`} · ${w.address.slice(0, 8)}…`,
                  })),
                  { value: '__fiat__', label: `Bank transfer (${dstCurrency})` },
                ]}
              />
            </div>

            {/* Amount & Memo */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <FieldLabel>Amount ({srcCurrency})</FieldLabel>
                <TextInput
                  value={amount}
                  onChange={(e) => {
                    setAmount(e.target.value)
                    setQuoteRes(null)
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

            {quoteRes && (
              <div className="rounded-2xl border border-lime/60 bg-spring p-4 text-xs">
                <p className="font-bold text-ink">
                  Quoted: {String(quoteSrc?.amount ?? amount)} {srcCurrency} →{' '}
                  {String(quoteDst?.amount ?? '—')} {dstCurrency}
                </p>
                {quoteSrc?.fee !== undefined && (
                  <p className="mt-1 text-muted">
                    Fee: {String(quoteSrc.fee)} {srcCurrency}
                  </p>
                )}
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
