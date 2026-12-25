/* ============================================================
   resolveTransferParams — pure derivation of source/destination rails,
   currencies, token options, and funding options for SendModal.
   ============================================================ */

import { CRYPTO_SCHEMAS } from '../../constants/rails'
import type {
  AvailableBankChannel,
  QuoteRailOption,
  RecipientRow,
  WalletRow,
} from '../../types/money'
import { formatWalletLabel } from '../../utils/format'

export type ResolveTransferParamsInput = {
  wallets: WalletRow[]
  recipients: RecipientRow[]
  sourceRails: QuoteRailOption[]
  quoteRails: QuoteRailOption[]
  bankChannels: AvailableBankChannel[]
  settlementRail: string
  settlementCurrency?: string
  selectedRecipientId: string
  sourceWalletId: string
  cryptoToken: string
  purposeCode: string
}

export type ResolvedTransferParams = {
  recipientId: string
  selectedRecipient: RecipientRow | null
  recSchemaValue: string
  isCryptoRecipient: boolean
  purposeCodeOptions: string[]
  effectivePurposeCode: string
  cryptoTokenOptions: { value: string; label: string }[]
  effectiveCryptoToken: string
  payFromOptions: { value: string; label: string }[]
  effectiveSourceValue: string
  isFiatSource: boolean
  dstRail: string
  dstCurrency: string
  srcRail: string
  srcCurrency: string
}

export function resolveTransferParams({
  wallets,
  recipients,
  sourceRails,
  quoteRails,
  bankChannels,
  settlementRail,
  settlementCurrency = 'USDT',
  selectedRecipientId,
  sourceWalletId,
  cryptoToken,
  purposeCode,
}: ResolveTransferParamsInput): ResolvedTransferParams {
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

  const bankRailSet = new Set(bankChannels.map((b) => b.rail))
  for (const r of [...sourceRails, ...quoteRails]) {
    if (r.schemas?.some((s) => s.startsWith('bank_'))) {
      bankRailSet.add(r.rail)
    }
  }

  const targetRail = recSchemaValue === 'evm' ? settlementRail : recSchemaValue
  const cryptoTokenOptions = Array.from(
    new Set(
      quoteRails
        .filter((r) => (isCryptoRecipient ? r.rail === targetRail : !bankRailSet.has(r.rail)))
        .map((r) => r.currency),
    ),
  ).map((t) => ({ value: t, label: t }))

  const preferredCurrency = settlementCurrency.toUpperCase()
  const effectiveCryptoToken =
    cryptoToken && cryptoTokenOptions.some((o) => o.value === cryptoToken)
      ? cryptoToken
      : (cryptoTokenOptions.find((o) => o.value === preferredCurrency)?.value ??
        cryptoTokenOptions[0]?.value ??
        preferredCurrency)

  const walletOpts = wallets.map((w) => ({
    value: w.id,
    label: formatWalletLabel(w, { includeAddress: true }),
  }))
  const fiatOpts = sourceRails
    .filter((r) => bankRailSet.has(r.rail))
    .map((r) => ({
      value: `__fiat__:${r.rail}:${r.currency}`,
      label: `Bank transfer (${r.label})`,
    }))
  const payFromOptions = [...walletOpts, ...fiatOpts]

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
    ? targetRail
    : (matchedWithdrawal?.rail ?? matchedBank?.rail ?? '')
  const dstCurrency = isCryptoRecipient
    ? effectiveCryptoToken
    : (matchedWithdrawal?.currency ?? matchedBank?.currency_in ?? '')
  const srcRail = isFiatSource ? fiatSrcRail : walletRail
  const srcCurrency = isFiatSource
    ? fiatSrcCurrency
    : isCryptoRecipient
      ? effectiveCryptoToken
      : preferredCurrency

  return {
    recipientId,
    selectedRecipient,
    recSchemaValue,
    isCryptoRecipient,
    purposeCodeOptions,
    effectivePurposeCode,
    cryptoTokenOptions,
    effectiveCryptoToken,
    payFromOptions,
    effectiveSourceValue,
    isFiatSource,
    dstRail,
    dstCurrency,
    srcRail,
    srcCurrency,
  }
}
