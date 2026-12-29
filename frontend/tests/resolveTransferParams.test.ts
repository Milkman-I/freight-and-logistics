import { describe, it, expect } from 'vitest'
import { resolveTransferParams } from '../src/features/transfers/resolveTransferParams'
import type {
  AvailableBankChannel,
  QuoteRailOption,
  RecipientRow,
  WalletRow,
} from '../src/types/money'

const makeWallet = (overrides: Partial<WalletRow> = {}): WalletRow => ({
  id: 'w-evm',
  user_id: 'u-1',
  kind: 'external',
  due_wallet_id: 'dw-1',
  address: '0x1234567890abcdef',
  network_family: 'evm',
  is_primary: true,
  created_at: '2026-01-01T00:00:00Z',
  ...overrides,
})

const makeRecipient = (overrides: Partial<RecipientRow> = {}): RecipientRow => ({
  id: 'rec-1',
  user_id: 'u-1',
  due_recipient_id: 'dr-1',
  label: 'Recipient',
  schema: 'evm',
  is_external: true,
  is_active: true,
  details: {},
  created_at: '2026-01-01T00:00:00Z',
  ...overrides,
})

const baseQuoteRails: QuoteRailOption[] = [
  { id: 'base:USDC', rail: 'base', currency: 'USDC', label: 'Base USDC', schemas: ['evm'] },
  { id: 'base:USDT', rail: 'base', currency: 'USDT', label: 'Base USDT', schemas: ['evm'] },
  {
    id: 'solana:USDC',
    rail: 'solana',
    currency: 'USDC',
    label: 'Solana USDC',
    schemas: ['solana'],
  },
  {
    id: 'starknet:USDC',
    rail: 'starknet',
    currency: 'USDC',
    label: 'Starknet USDC',
    schemas: ['starknet'],
  },
  { id: 'tron:USDT', rail: 'tron', currency: 'USDT', label: 'Tron USDT', schemas: ['tron'] },
  {
    id: 'sepa:EUR',
    rail: 'sepa',
    currency: 'EUR',
    label: 'SEPA EUR',
    schemas: ['bank_sepa'],
    purposeCodes: ['invoice', 'payroll'],
  },
  {
    id: 'ach:USD',
    rail: 'ach',
    currency: 'USD',
    label: 'ACH USD',
    schemas: ['bank_us'],
    purposeCodes: ['vendor_payment'],
  },
]

const baseSourceRails: QuoteRailOption[] = [
  { id: 'base:USDC', rail: 'base', currency: 'USDC', label: 'Base USDC', schemas: ['evm'] },
  { id: 'sepa:EUR', rail: 'sepa', currency: 'EUR', label: 'SEPA EUR', schemas: ['bank_sepa'] },
  { id: 'ach:USD', rail: 'ach', currency: 'USD', label: 'ACH USD', schemas: ['bank_us'] },
]

const baseBankChannels: AvailableBankChannel[] = [
  {
    schema_in: 'bank_sepa',
    currency_in: 'EUR',
    currency_out: 'EURC',
    rail: 'sepa',
    endorsements_required: [],
  },
  {
    schema_in: 'bank_uk',
    currency_in: 'GBP',
    currency_out: 'USDC',
    rail: 'faster_payments',
    endorsements_required: [],
  },
]

describe('resolveTransferParams', () => {
  it.each([
    { schema: 'evm', expectedDstRail: 'base', expectedCurrency: 'USDT' },
    { schema: 'solana', expectedDstRail: 'solana', expectedCurrency: 'USDC' },
    { schema: 'starknet', expectedDstRail: 'starknet', expectedCurrency: 'USDC' },
    { schema: 'tron', expectedDstRail: 'tron', expectedCurrency: 'USDT' },
  ])(
    'resolves crypto recipient schema "$schema" to dstRail "$expectedDstRail" (B-03)',
    ({ schema, expectedDstRail, expectedCurrency }) => {
      const recipient = makeRecipient({ id: `rec-${schema}`, schema })
      const res = resolveTransferParams({
        wallets: [makeWallet()],
        recipients: [recipient],
        sourceRails: baseSourceRails,
        quoteRails: baseQuoteRails,
        bankChannels: baseBankChannels,
        settlementRail: 'base',
        selectedRecipientId: recipient.id,
        sourceWalletId: 'w-evm',
        cryptoToken: '',
        purposeCode: '',
      })

      expect(res.isCryptoRecipient).toBe(true)
      expect(res.dstRail).toBe(expectedDstRail)
      expect(res.dstCurrency).toBe(expectedCurrency)
      expect(res.srcRail).toBe('base')
      expect(res.srcCurrency).toBe(expectedCurrency)
    },
  )

  it('filters cryptoTokenOptions for the target crypto rail and honors valid selection', () => {
    const evmRecipient = makeRecipient({ id: 'rec-evm', schema: 'evm' })
    const res = resolveTransferParams({
      wallets: [makeWallet()],
      recipients: [evmRecipient],
      sourceRails: baseSourceRails,
      quoteRails: baseQuoteRails,
      bankChannels: baseBankChannels,
      settlementRail: 'base',
      selectedRecipientId: 'rec-evm',
      sourceWalletId: 'w-evm',
      cryptoToken: 'USDT',
      purposeCode: '',
    })

    expect(res.cryptoTokenOptions).toEqual([
      { value: 'USDC', label: 'USDC', icon: '/tokens/usdc.svg' },
      { value: 'USDT', label: 'USDT', icon: '/tokens/usdt.svg' },
    ])
    expect(res.effectiveCryptoToken).toBe('USDT')
    expect(res.dstCurrency).toBe('USDT')
    expect(res.srcCurrency).toBe('USDT')
  })

  it('falls back to USDT or first crypto token when requested cryptoToken is unavailable', () => {
    const tronRecipient = makeRecipient({ id: 'rec-tron', schema: 'tron' })
    const res = resolveTransferParams({
      wallets: [makeWallet()],
      recipients: [tronRecipient],
      sourceRails: baseSourceRails,
      quoteRails: baseQuoteRails,
      bankChannels: baseBankChannels,
      settlementRail: 'base',
      selectedRecipientId: 'rec-tron',
      sourceWalletId: 'w-evm',
      cryptoToken: 'USDC',
      purposeCode: '',
    })

    expect(res.effectiveCryptoToken).toBe('USDT')

    const emptyRailsRes = resolveTransferParams({
      wallets: [makeWallet()],
      recipients: [tronRecipient],
      sourceRails: [],
      quoteRails: [],
      bankChannels: [],
      settlementRail: 'base',
      selectedRecipientId: 'rec-tron',
      sourceWalletId: 'w-evm',
      cryptoToken: '',
      purposeCode: '',
    })
    expect(emptyRailsRes.cryptoTokenOptions).toEqual([])
    expect(emptyRailsRes.effectiveCryptoToken).toBe('USDT')
  })

  it('matches fiat bank recipients by schema and currency, resolving purpose codes and bank fallback', () => {
    const sepaRecipient = makeRecipient({
      id: 'rec-sepa',
      schema: 'bank_sepa',
      details: { currency: 'eur' },
    })
    const sepaRes = resolveTransferParams({
      wallets: [makeWallet()],
      recipients: [sepaRecipient],
      sourceRails: baseSourceRails,
      quoteRails: baseQuoteRails,
      bankChannels: baseBankChannels,
      settlementRail: 'base',
      selectedRecipientId: 'rec-sepa',
      sourceWalletId: 'w-evm',
      cryptoToken: '',
      purposeCode: 'payroll',
    })

    expect(sepaRes.isCryptoRecipient).toBe(false)
    expect(sepaRes.dstRail).toBe('sepa')
    expect(sepaRes.dstCurrency).toBe('EUR')
    expect(sepaRes.purposeCodeOptions).toEqual(['invoice', 'payroll'])
    expect(sepaRes.effectivePurposeCode).toBe('payroll')
    expect(sepaRes.srcRail).toBe('base')
    expect(sepaRes.srcCurrency).toBe('USDT')

    const ukRecipient = makeRecipient({
      id: 'rec-uk',
      schema: 'bank_uk',
      details: { currency: 'GBP' },
    })
    const ukRes = resolveTransferParams({
      wallets: [makeWallet()],
      recipients: [ukRecipient],
      sourceRails: baseSourceRails,
      quoteRails: baseQuoteRails,
      bankChannels: baseBankChannels,
      settlementRail: 'base',
      selectedRecipientId: 'rec-uk',
      sourceWalletId: 'w-evm',
      cryptoToken: '',
      purposeCode: 'nonexistent',
    })

    expect(ukRes.dstRail).toBe('faster_payments')
    expect(ukRes.dstCurrency).toBe('GBP')
    expect(ukRes.purposeCodeOptions).toEqual([])
    expect(ukRes.effectivePurposeCode).toBe('')
    expect(ukRes.srcCurrency).toBe('USDT')
  })

  it('builds payFromOptions with wallets plus bank sourceRails only, and resolves fiat vs starknet sources', () => {
    const evmWallet = makeWallet({ id: 'w-evm', kind: 'external', network_family: 'evm' })
    const starknetWallet = makeWallet({
      id: 'w-strk',
      kind: 'external',
      network_family: 'starknet',
      address: '0xabcdef1234567890',
    })
    const evmRecipient = makeRecipient({ id: 'rec-evm', schema: 'evm' })

    const baseInput = {
      wallets: [evmWallet, starknetWallet],
      recipients: [evmRecipient],
      sourceRails: baseSourceRails,
      quoteRails: baseQuoteRails,
      bankChannels: baseBankChannels,
      settlementRail: 'base',
      selectedRecipientId: 'rec-evm',
      cryptoToken: 'USDC',
      purposeCode: '',
    }

    const withFiatSource = resolveTransferParams({
      ...baseInput,
      sourceWalletId: '__fiat__:sepa:EUR',
    })
    expect(withFiatSource.payFromOptions.map((o) => o.value)).toEqual([
      'w-evm',
      'w-strk',
      '__fiat__:sepa:EUR',
      '__fiat__:ach:USD',
    ])
    expect(withFiatSource.isFiatSource).toBe(true)
    expect(withFiatSource.srcRail).toBe('sepa')
    expect(withFiatSource.srcCurrency).toBe('EUR')

    const withStarknetWallet = resolveTransferParams({
      ...baseInput,
      sourceWalletId: 'w-strk',
    })
    expect(withStarknetWallet.isFiatSource).toBe(false)
    expect(withStarknetWallet.srcRail).toBe('starknet')
    expect(withStarknetWallet.srcCurrency).toBe('USDC')
  })

  it('falls back to first recipient and first payFromOption when selections are unknown or empty', () => {
    const firstRec = makeRecipient({ id: 'rec-first', schema: 'solana' })
    const firstWallet = makeWallet({ id: 'w-first' })
    const res = resolveTransferParams({
      wallets: [firstWallet],
      recipients: [firstRec],
      sourceRails: [],
      quoteRails: baseQuoteRails,
      bankChannels: [],
      settlementRail: 'base',
      selectedRecipientId: 'missing-rec',
      sourceWalletId: 'missing-wallet',
      cryptoToken: '',
      purposeCode: '',
    })

    expect(res.recipientId).toBe('rec-first')
    expect(res.effectiveSourceValue).toBe('w-first')
    expect(res.dstRail).toBe('solana')
  })
})
