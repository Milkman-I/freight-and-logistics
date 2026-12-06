/* ============================================================
   kyc/components/WalletsSection — Due MPC Vault & external wallet setup.
   ============================================================ */

import { useState } from 'react'
import { PillButton, SectionCard, Select, StatusPill, TextInput } from '../../../components/ui'
import { useCopy } from '../../../hooks/useCopy'
import type { WalletRow } from '../../../types/money'

export function WalletsSection({
  wallets,
  busyAction,
  onProvisionVault,
  onLinkExternal,
}: {
  wallets: WalletRow[]
  busyAction: string | null
  onProvisionVault: () => void
  onLinkExternal: (payload: {
    address: string
    network_family: 'evm' | 'starknet'
    set_primary: boolean
  }) => Promise<boolean>
}) {
  const [showExternal, setShowExternal] = useState(false)
  const [extAddress, setExtAddress] = useState('')
  const [extFamily, setExtFamily] = useState<'evm' | 'starknet'>('evm')
  const [extPrimary, setExtPrimary] = useState(false)
  const { isCopied, copy } = useCopy()

  const hasVault = wallets.some((w) => w.kind === 'due_vault')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const ok = await onLinkExternal({
      address: extAddress,
      network_family: extFamily,
      set_primary: extPrimary,
    })
    if (ok) {
      setExtAddress('')
      setShowExternal(false)
    }
  }

  return (
    <SectionCard
      title="Settlement Wallets"
      subtitle="Auto-sign 1-click payouts via Due MPC Vault or settle to your external EVM / Starknet address."
      action={
        <div className="flex flex-wrap gap-2">
          {!hasVault && (
            <PillButton size="sm" onClick={onProvisionVault} disabled={busyAction !== null}>
              {busyAction === 'vault' ? 'Provisioning…' : '+ Create MPC Vault'}
            </PillButton>
          )}
          <PillButton variant="secondary" size="sm" onClick={() => setShowExternal((s) => !s)}>
            {showExternal ? 'Cancel' : '+ Link external wallet'}
          </PillButton>
        </div>
      }
    >
      {showExternal && (
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="mt-5 space-y-3 rounded-2xl border border-line bg-fog p-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-[170px_1fr]">
            <Select
              value={extFamily}
              onChange={(v) => setExtFamily(v as 'evm' | 'starknet')}
              options={[
                { value: 'evm', label: 'Base / EVM' },
                { value: 'starknet', label: 'Starknet' },
              ]}
            />
            <TextInput
              value={extAddress}
              onChange={(e) => setExtAddress(e.target.value)}
              placeholder="0x..."
              className="bg-paper font-mono text-xs"
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs font-semibold text-muted">
              <input
                type="checkbox"
                checked={extPrimary}
                onChange={(e) => setExtPrimary(e.target.checked)}
              />
              Set as primary wallet
            </label>
            <PillButton type="submit" size="sm" disabled={busyAction !== null}>
              {busyAction === 'ext-wallet' ? 'Linking…' : 'Save external wallet'}
            </PillButton>
          </div>
          <p className="text-[11px] text-muted">
            Wallets cannot be edited or unlinked after creation — double-check the address before
            saving.
          </p>
        </form>
      )}

      <div className="mt-5 space-y-2.5">
        {wallets.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line bg-fog/60 p-4 text-sm text-muted">
            No wallets yet — create an MPC Vault or link an external wallet above.
          </p>
        ) : (
          wallets.map((w) => (
            <div
              key={w.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-fog/50 px-4 py-3.5"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <p className="text-xs font-bold uppercase text-ink">
                    {w.kind === 'due_vault' ? 'Due MPC Vault' : `External (${w.network_family})`}
                  </p>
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
    </SectionCard>
  )
}
