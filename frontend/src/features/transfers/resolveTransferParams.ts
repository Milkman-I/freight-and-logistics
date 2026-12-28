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
import { currencyFlagUrl } from '../../utils/accounts'
import { formatWalletLabel } from '../../utils/format'

type OptionItem = { value: string; label: string; icon?: string }

function formatRailShort(rail: string): string {
  return rail
    .replace(/_local$/i, '')
    .replace(/_/g, ' ')
    .trim()
    .toUpperCase()
}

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
  cryptoTokenOptions: OptionItem[]
  effectiveCryptoToken: string
  payFromOptions: OptionItem[]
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
  const cryptoTokenOptions: OptionItem[] = Array.from(
    new Set(
      quoteRails
        .filter((r) => (isCryptoRecipient ? r.rail === targetRail : !bankRailSet.has(r.rail)))
        .map((r) => r.currency),
    ),
  ).map((t) => ({ value: t, label: t, icon: currencyFlagUrl(t) ?? undefined }))

  const preferredCurrency = settlementCurrency.toUpperCase()
  const effectiveCryptoToken =
    cryptoToken && cryptoTokenOptions.some((o) => o.value === cryptoToken)
      ? cryptoToken
      : (cryptoTokenOptions.find((o) => o.value === preferredCurrency)?.value ??
        cryptoTokenOptions[0]?.value ??
        preferredCurrency)

  const walletIcon = currencyFlagUrl(settlementCurrency) ?? undefined
  const walletOpts: OptionItem[] = wallets.map((w) => ({
    value: w.id,
    label: formatWalletLabel(w, { includeAddress: true }),
    icon: walletIcon,
  }))
  const bankSources = sourceRails.filter((r) => bankRailSet.has(r.rail))
  const currencyCounts = new Map<string, number>()
  for (const r of bankSources) {
    currencyCounts.set(r.currency, (currencyCounts.get(r.currency) ?? 0) + 1)
  }
  const fiatOpts: OptionItem[] = bankSources.map((r) => {
    const duplicate = (currencyCounts.get(r.currency) ?? 0) > 1
    return {
      value: `__fiat__:${r.rail}:${r.currency}`,
      label: duplicate ? `${r.currency} · ${formatRailShort(r.rail)}` : r.currency,
      icon: currencyFlagUrl(r.currency) ?? undefined,
    }
  })
  const payFromOptions: OptionItem[] = [...walletOpts, ...fiatOpts]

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
