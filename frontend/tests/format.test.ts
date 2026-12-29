import { describe, it, expect } from 'vitest'
import {
  buildMonthlyCashflow,
  fmtDate,
  formatWalletLabel,
  isSettled,
  money,
  sumSettledUsd,
  usdMajor,
} from '../src/utils/format'
import type { TransferRow } from '../src/types/money'

const makeTransfer = (overrides: Partial<TransferRow> = {}): TransferRow => ({
  id: 'tx-1',
  user_id: 'u-1',
  wallet_id: 'w-1',
  recipient_id: null,
  due_transfer_id: 'dt-1',
  external_id: null,
  direction: 'in',
  amount: 100,
  currency: 'USDC',
  source_currency: 'USD',
  destination_currency: 'USDC',
  rail: 'ach',
  status: 'settled',
  fx_rate: null,
  fee: 0,
  app_fee: 0,
  usd_equivalent: 100,
  description: 'Deposit',
  counterparty: 'Acme',
  category: 'transfer',
  created_at: '2026-06-15T12:00:00Z',
  ...overrides,
})

describe('usdMajor and money', () => {
  it('prefers usd_equivalent over amount and handles null/invalid numbers', () => {
    expect(usdMajor(makeTransfer({ amount: 50, usd_equivalent: '75.25' }))).toBe(75.25)
    expect(usdMajor(makeTransfer({ amount: 50, usd_equivalent: 0 }))).toBe(0)
    expect(usdMajor(makeTransfer({ amount: '42.5', usd_equivalent: null }))).toBe(42.5)
    expect(usdMajor(makeTransfer({ amount: 'invalid', usd_equivalent: null }))).toBe(0)
  })

  it('formats fiat currencies, zero-decimal currencies, sub-dollar values, negatives, and crypto tokens', () => {
    expect(money(1234.5, 'USD')).toBe('$1,234.50'.replace('.50', '.5'))
    expect(money(0, 'USD')).toBe('$0.00')
    expect(money(0.0025, 'USD')).toBe('$0.0025')
    expect(money(-50.1234, 'USD')).toBe('-$50.12')
    expect(money(1500.7, 'JPY')).toBe('¥1,501')
    expect(money(1200, 'clp')).toBe('1,200 CLP')
    expect(money(250.5, 'usdc')).toBe('250.5 USDC')
    expect(money(0, 'USDT')).toBe('0.00 USDT')
  })
})

describe('fmtDate (B-12)', () => {
  it.each(['', 'invalid-date', 'not-a-timestamp'])(
    'returns em-dash "—" for empty or invalid date string %j',
    (bad) => {
      expect(fmtDate(bad)).toBe('—')
    },
  )

  it('formats valid ISO dates into a human-readable label', () => {
    const formatted = fmtDate('2026-06-15T14:30:00Z')
    expect(formatted).not.toBe('—')
    expect(formatted).toMatch(/Jun/)
  })
})

describe('isSettled, sumSettledUsd, and buildMonthlyCashflow', () => {
  it('recognizes settled lifecycle statuses only', () => {
    expect(isSettled(makeTransfer({ status: 'settled' }))).toBe(true)
    expect(isSettled(makeTransfer({ status: 'completed' }))).toBe(true)
    expect(isSettled(makeTransfer({ status: 'payment_processed' }))).toBe(true)
    expect(isSettled(makeTransfer({ status: 'pending' }))).toBe(false)
    expect(isSettled(makeTransfer({ status: 'failed' }))).toBe(false)
  })

  it('sums settled USD with optional direction and sinceIso filters', () => {
    const txs: TransferRow[] = [
      makeTransfer({
        id: '1',
        status: 'settled',
        direction: 'in',
        usd_equivalent: 100,
        created_at: '2026-05-01T00:00:00Z',
      }),
      makeTransfer({
        id: '2',
        status: 'completed',
        direction: 'in',
        usd_equivalent: 50,
        created_at: '2026-06-05T00:00:00Z',
      }),
      makeTransfer({
        id: '3',
        status: 'payment_processed',
        direction: 'out',
        usd_equivalent: 30,
        created_at: '2026-06-10T00:00:00Z',
      }),
      makeTransfer({
        id: '4',
        status: 'pending',
        direction: 'in',
        usd_equivalent: 999,
        created_at: '2026-06-12T00:00:00Z',
      }),
    ]

    expect(sumSettledUsd(txs)).toBe(180)
    expect(sumSettledUsd(txs, 'in')).toBe(150)
    expect(sumSettledUsd(txs, 'out')).toBe(30)
    expect(sumSettledUsd(txs, 'in', '2026-06-01T00:00:00Z')).toBe(50)
  })

  it('builds monthly cashflow buckets anchored at anchorTs and ignores invalid/unsettled transfers', () => {
    const anchor = new Date(2026, 5, 20, 12, 0, 0).getTime()
    const txs: TransferRow[] = [
      makeTransfer({
        id: 'apr-in',
        status: 'settled',
        direction: 'in',
        usd_equivalent: 300,
        created_at: new Date(2026, 3, 10, 10, 0, 0).toISOString(),
      }),
      makeTransfer({
        id: 'jun-in',
        status: 'completed',
        direction: 'in',
        usd_equivalent: 100,
        created_at: new Date(2026, 5, 2, 10, 0, 0).toISOString(),
      }),
      makeTransfer({
        id: 'jun-out',
        status: 'payment_processed',
        direction: 'out',
        usd_equivalent: 250,
        created_at: new Date(2026, 5, 12, 10, 0, 0).toISOString(),
      }),
      makeTransfer({
        id: 'bad-date',
        status: 'settled',
        direction: 'in',
        usd_equivalent: 999,
        created_at: 'not-a-date',
      }),
      makeTransfer({
        id: 'unsettled',
        status: 'processing',
        direction: 'in',
        usd_equivalent: 500,
        created_at: new Date(2026, 5, 15, 10, 0, 0).toISOString(),
      }),
    ]

    const { slots, max } = buildMonthlyCashflow(txs, anchor, 3)

    expect(slots).toHaveLength(3)
    expect(slots.map((s) => `${s.year}-${s.major}`)).toEqual(['2026-300', '2026-0', '2026--150'])
    expect(max).toBe(300)
  })
})

describe('formatWalletLabel', () => {
  it('formats standard and compact labels with optional truncated address', () => {
    const evm = {
      kind: 'external' as const,
      network_family: 'evm' as const,
      address: '0x1234567890abcdef',
    }
    const ext = {
      kind: 'external' as const,
      network_family: 'starknet' as const,
      address: '0xabcdef1234567890',
    }

    expect(formatWalletLabel(evm)).toBe('External (evm)')
    expect(formatWalletLabel(evm, { includeAddress: true })).toBe('External (evm) · 0x123456…')
    expect(formatWalletLabel(evm, { compact: true })).toBe('EVM')
    expect(formatWalletLabel(evm, { compact: true, includeAddress: true })).toBe('EVM (0x123456…)')

    expect(formatWalletLabel(ext)).toBe('External (starknet)')
    expect(formatWalletLabel(ext, { compact: true })).toBe('STARKNET')
    expect(formatWalletLabel(ext, { compact: true, includeAddress: true })).toBe(
      'STARKNET (0xabcdef…)',
    )
  })
})
