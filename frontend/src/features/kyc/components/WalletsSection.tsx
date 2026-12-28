/* ============================================================
   kyc/components/WalletsSection — external settlement wallet setup
   with a single clean Link External Wallet modal dialog.
   ============================================================ */

import { useEffect, useId, useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import {
  FieldLabel,
  PillButton,
  SectionCard,
  Select,
  StatusPill,
  TextInput,
} from '../../../components/ui'
import { useCopy } from '../../../hooks/useCopy'
import type { WalletRow } from '../../../types/money'
import { formatWalletLabel } from '../../../utils/format'

const EVM_ADDRESS_RE = /^0x[a-fA-F0-9]{40}$/
const STARKNET_ADDRESS_RE = /^0x[a-fA-F0-9]{1,64}$/

export function WalletsSection({
  wallets,
  busyAction,
  onLinkExternal,
}: {
  wallets: WalletRow[]
  busyAction: string | null
  onLinkExternal: (payload: {
    address: string
    network_family: 'evm' | 'starknet'
    set_primary: boolean
  }) => Promise<boolean>
}) {
  const [dialogOpen, setDialogOpen] = useState(false)
  const [extAddress, setExtAddress] = useState('')
  const [extFamily, setExtFamily] = useState<'evm' | 'starknet'>('evm')
  const [extPrimary, setExtPrimary] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const { isCopied, copy } = useCopy()
  const titleId = useId()
  const isLinking = busyAction === 'ext-wallet'

  useEffect(() => {
    if (!dialogOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isLinking) {
        setDialogOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [dialogOpen, isLinking])

  function openDialog() {
    setExtAddress('')
    setExtFamily('evm')
    setExtPrimary(wallets.length === 0)
    setFormError(null)
    setDialogOpen(true)
  }

  function closeDialog() {
    if (isLinking) return
    setDialogOpen(false)
    setFormError(null)
  }

  function validateAddress(addr: string, family: 'evm' | 'starknet'): string | null {
    if (!addr) return 'Enter a wallet address.'
    if (family === 'evm' && !EVM_ADDRESS_RE.test(addr)) {
      return 'Enter a valid EVM address (0x followed by 40 hex characters).'
    }
    if (family === 'starknet' && !STARKNET_ADDRESS_RE.test(addr)) {
      return 'Enter a valid Starknet address starting with 0x.'
    }
    if (wallets.some((w) => w.address.toLowerCase() === addr.toLowerCase())) {
      return 'This wallet address is already linked.'
    }
    return null
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const addr = extAddress.trim()
    const err = validateAddress(addr, extFamily)
    if (err) {
      setFormError(err)
      return
    }
    setFormError(null)
    const ok = await onLinkExternal({
      address: addr,
      network_family: extFamily,
      set_primary: extPrimary,
    })
    if (ok) {
      setDialogOpen(false)
      setExtAddress('')
      setFormError(null)
    }
  }

  return (
    <SectionCard
      title="Settlement Wallets"
      subtitle="Link your external EVM / Starknet wallet address to receive settlements."
      action={
        <PillButton size="sm" onClick={openDialog} disabled={busyAction !== null}>
          + Link external wallet
        </PillButton>
      }
    >
      <div className="mt-5 space-y-2.5">
        {wallets.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-sm text-muted">
            No wallets linked yet — click <strong>+ Link external wallet</strong> to get started.
          </p>
        ) : (
          wallets.map((w) => (
            <div
              key={w.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3.5"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <p className="text-xs font-bold uppercase text-ink">{formatWalletLabel(w)}</p>
                  {w.is_primary && <StatusPill tone="ok">Primary</StatusPill>}
                </div>
                <p className="mt-0.5 truncate font-mono text-xs text-muted">{w.address}</p>
              </div>
              <button
                type="button"
                onClick={() => void copy(w.address, w.id)}
                className="rounded-full border border-line bg-paper px-3.5 py-1.5 text-[11px] font-bold text-ink transition-colors hover:bg-spring"
              >
                {isCopied(w.id) ? 'Copied' : 'Copy'}
              </button>
            </div>
          ))
        )}
      </div>

      {dialogOpen && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center bg-[#0B1A04]/70 p-4 backdrop-blur-sm"
          onClick={closeDialog}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            onClick={(e) => e.stopPropagation()}
            className="dialog-in w-full max-w-md rounded-[28px] border border-line bg-paper p-6 shadow-[0_24px_64px_rgba(0,0,0,0.45)]"
          >
            <div className="flex items-start justify-between gap-3 border-b border-line pb-4">
              <div>
                <h3 id={titleId} className="text-lg font-black tracking-tight text-ink">
                  Link external wallet
                </h3>
                <p className="mt-0.5 text-xs text-muted">
                  Connect an EVM or Starknet address to receive settlements.
                </p>
              </div>
              <button
                type="button"
                onClick={closeDialog}
                disabled={isLinking}
                aria-label="Close"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line bg-fog text-muted transition-colors hover:bg-spring hover:text-ink disabled:pointer-events-none disabled:opacity-50"
              >
                <Icon d={ICONS.close} className="h-3.5 w-3.5" />
              </button>
            </div>

            <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4" noValidate>
              <div>
                <FieldLabel>Network</FieldLabel>
                <Select
                  value={extFamily}
                  onChange={(v) => {
                    setExtFamily(v as 'evm' | 'starknet')
                    setFormError(null)
                  }}
                  options={[
                    { value: 'evm', label: 'Base / EVM', icon: '/tokens/eth.svg' },
                    { value: 'starknet', label: 'Starknet', icon: '/tokens/starknet.svg' },
                  ]}
                />
              </div>

              <div>
                <FieldLabel>Wallet address</FieldLabel>
                <TextInput
                  autoFocus
                  value={extAddress}
                  onChange={(e) => {
                    setExtAddress(e.target.value)
                    if (formError) setFormError(null)
                  }}
                  placeholder="0x..."
                  className="font-mono text-xs"
                />
                {formError && (
                  <p role="alert" className="mt-1.5 text-xs font-medium text-danger">
                    {formError}
                  </p>
                )}
              </div>

              <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-ink">
                <input
                  type="checkbox"
                  checked={extPrimary}
                  onChange={(e) => setExtPrimary(e.target.checked)}
                />
                Set as primary wallet
              </label>

              <p className="rounded-2xl border border-line bg-fog/60 px-3.5 py-2.5 text-[11px] leading-relaxed text-muted">
                Linked wallets cannot be edited or removed later — double-check your address before
                saving.
              </p>

              <div className="flex flex-wrap justify-end gap-2.5 pt-1">
                <PillButton
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={closeDialog}
                  disabled={isLinking}
                >
                  Cancel
                </PillButton>
                <PillButton type="submit" size="sm" disabled={isLinking}>
                  {isLinking ? 'Linking…' : 'Link wallet'}
                </PillButton>
              </div>
            </form>
          </div>
        </div>
      )}
    </SectionCard>
  )
}
