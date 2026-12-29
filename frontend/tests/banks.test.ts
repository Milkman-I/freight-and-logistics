import { describe, it, expect } from 'vitest'
import { getBankRail } from '../src/banks'
import { ADDRESS_REQUIRED_MSG, extractIbanSwiftDepositFields, normalizeIban } from '../src/banks/helpers'
import type { RecipientInput } from '../src/banks/types'
import type { VirtualAccountRow } from '../src/types/money'
import { bankRailInfo } from '../src/utils/accounts'

const makeAccount = (overrides: Partial<VirtualAccountRow> = {}): VirtualAccountRow => ({
  id: 'va-1',
  user_id: 'u-1',
  wallet_id: 'w-1',
  due_va_id: 'dva-1',
  due_va_key: 'key-1',
  schema_in: 'bank_sepa',
  currency_in: 'EUR',
  rail_out: 'base',
  currency_out: 'EURC',
  reference: null,
  routing_number: null,
  account_number: null,
  iban: null,
  bank_name: 'Test Bank',
  beneficiary_name: 'Alice',
  details: null,
  is_named: true,
  status: 'active',
  created_at: '2026-01-01T00:00:00Z',
  ...overrides,
})

const makeRecipientInput = (overrides: Partial<RecipientInput> = {}): RecipientInput => ({
  schema: 'bank_sepa',
  ownerFields: { accountHolderType: 'individual', firstName: 'Alice', lastName: 'Smith' },
  displayName: 'Alice Smith',
  routing: '',
  account: '',
  iban: '',
  swiftCode: '',
  currency: 'EUR',
  addressPayload: { country: 'US', city: 'New York' },
  addressComplete: true,
  ...overrides,
})

describe('banks registry and helpers', () => {
  it('normalizes IBANs by trimming, stripping whitespace, and uppercasing', () => {
    expect(normalizeIban('  de89 3704 0044 0532 0130 00  ')).toBe('DE89370400440532013000')
    expect(normalizeIban('ch93\t0076\n2011 6238 5295 7')).toBe('CH9300762011623852957')
  })

  it('extracts IBAN and SWIFT fields with fallbacks and custom labels', () => {
    const fromTopLevel = extractIbanSwiftDepositFields(
      makeAccount({
        iban: 'DE89370400440532013000',
        details: { swiftCode: 'DEUTDEFF' },
      }),
    )
    expect(fromTopLevel).toEqual([
      { key: 'iban', label: 'IBAN', value: 'DE89370400440532013000', mask: true },
      { key: 'swiftCode', label: 'SWIFT / BIC', value: 'DEUTDEFF' },
    ])

    const fromDetailsLower = extractIbanSwiftDepositFields(
      makeAccount({
        iban: null,
        details: { iban: '  AE070331234567890123456  ', swiftCode: '   ' },
      }),
      { iban: 'Account IBAN', swift: 'BIC' },
    )
    expect(fromDetailsLower).toEqual([
      { key: 'iban', label: 'Account IBAN', value: 'AE070331234567890123456', mask: true },
    ])
  })

  it.each([
    { schema: 'bank_sepa', currencies: ['EUR'], endorsements: ['eur_va_named_v1'] },
    { schema: '  BANK_CH ', currencies: ['CHF'], endorsements: ['chf_bank_v1'] },
    { schema: 'bank_mena', currencies: ['AED'], endorsements: ['aed_bank_v1'] },
    { schema: 'bank_us', currencies: ['USD'], endorsements: ['usd_pr_bank_v1'] },
    { schema: 'bank_uk', currencies: ['GBP'], endorsements: ['gbp_bank_v1'] },
    { schema: 'bank_africa', currencies: ['NGN'], endorsements: [] },
  ])(
    'looks up canonical rail "$schema" case-insensitively',
    ({ schema, currencies, endorsements }) => {
      const rail = getBankRail(schema)
      expect(rail.isGeneric).toBeFalsy()
      expect(rail.currencies).toEqual(currencies)
      expect(rail.knownEndorsements).toEqual(endorsements)
    },
  )

  it('creates a generic rail definition for unknown schemas', () => {
    const rail = getBankRail('bank_ca_eft')
    expect(rail.isGeneric).toBe(true)
    expect(rail.display.title).toBe('CA EFT Bank Account')
    expect(rail.validateRecipient(makeRecipientInput({ account: '  ' }))).toBe(
      'Enter the recipient account number or IBAN.',
    )
    expect(rail.validateRecipient(makeRecipientInput({ account: '123456' }))).toBeNull()
  })
})

describe('canonical bank rails validation, payload building, and deposit extraction', () => {
  it('validates and builds bank_sepa and bank_ch payloads', () => {
    const sepa = getBankRail('bank_sepa')
    expect(sepa.validateRecipient(makeRecipientInput({ iban: ' ' }))).toBe('Enter a valid IBAN.')
    expect(
      sepa.validateRecipient(makeRecipientInput({ iban: 'de89 3704 0044 0532 0130 00' })),
    ).toBeNull()
    expect(
      sepa.buildRecipientDetails(makeRecipientInput({ iban: 'de89 3704 0044 0532 0130 00' })),
    ).toMatchObject({
      schema: 'bank_sepa',
      IBAN: 'DE89370400440532013000',
    })

    const ch = getBankRail('bank_ch')
    expect(ch.validateRecipient(makeRecipientInput({ iban: '' }))).toBe('Enter a valid Swiss IBAN.')
    expect(ch.buildRecipientDetails(makeRecipientInput({ iban: 'ch93 0076' }))).toMatchObject({
      schema: 'bank_ch',
      IBAN: 'CH930076',
    })
  })

  it('enforces beneficiary address on bank_mena and includes beneficiaryAddress in details', () => {
    const mena = getBankRail('bank_mena')
    expect(mena.needsBeneficiaryAddress).toBe(true)
    expect(
      mena.validateRecipient(makeRecipientInput({ addressComplete: false, iban: 'AE07033' })),
    ).toBe(ADDRESS_REQUIRED_MSG)
    expect(mena.validateRecipient(makeRecipientInput({ addressComplete: true, iban: '' }))).toBe(
      'Enter a valid IBAN.',
    )
    expect(
      mena.buildRecipientDetails(
        makeRecipientInput({ iban: ' ae07 033 ', addressPayload: { country: 'AE' } }),
      ),
    ).toMatchObject({
      schema: 'bank_mena',
      IBAN: 'AE07033',
      beneficiaryAddress: { country: 'AE' },
    })
  })

  it('validates bank_us and handles dedicated vs fallback routing deposit fields', () => {
    const us = getBankRail('bank_us')
    expect(
      us.validateRecipient(
        makeRecipientInput({ addressComplete: false, routing: '123', account: '456' }),
      ),
    ).toBe(ADDRESS_REQUIRED_MSG)
    expect(
      us.validateRecipient(
        makeRecipientInput({ addressComplete: true, routing: '', account: '456' }),
      ),
    ).toBe('Enter routing and account number for US ACH.')

    const dedicated = us.extractDepositFields(
      makeAccount({
        schema_in: 'bank_us',
        routing_number: '999999999',
        account_number: '000111222',
        details: {
          routingNumberACH: '021000021',
          routingNumberWire: '021000021',
          routingNumberRTP: '021000099',
        },
      }),
    )
    expect(dedicated).toEqual([
      { key: 'routingAch', label: 'ACH Routing', value: '021000021', mask: true },
      { key: 'routingWire', label: 'Wire · ABA Routing', value: '021000021', mask: true },
      { key: 'routingRtp', label: 'RTP Routing', value: '021000099', mask: true },
      { key: 'account', label: 'Account', value: '000111222', mask: true },
    ])

    const fallback = us.extractDepositFields(
      makeAccount({
        schema_in: 'bank_us',
        routing_number: '111000025',
        account_number: '777888',
        details: null,
      }),
    )
    expect(fallback).toEqual([
      { key: 'routing', label: 'Routing', value: '111000025', mask: true },
      { key: 'account', label: 'Account', value: '777888', mask: true },
    ])
  })

  it('validates bank_uk and extracts sortCode + account with default fallback', () => {
    const uk = getBankRail('bank_uk')
    expect(uk.validateRecipient(makeRecipientInput({ routing: '040075', account: '' }))).toBe(
      'Enter sort code and account number for UK Faster Payments.',
    )
    expect(
      uk.validateRecipient(makeRecipientInput({ routing: '040075', account: '12345678' })),
    ).toBeNull()
    expect(
      uk.buildRecipientDetails(makeRecipientInput({ routing: ' 040075 ', account: ' 12345678 ' })),
    ).toMatchObject({
      schema: 'bank_uk',
      sortCode: '040075',
      accountNumber: '12345678',
    })

    expect(
      uk.extractDepositFields(
        makeAccount({
          schema_in: 'bank_uk',
          details: { sortCode: '040075', accountNumber: '12345678' },
        }),
      ),
    ).toEqual([
      { key: 'sortCode', label: 'Sort Code', value: '040075', mask: true },
      { key: 'account', label: 'Account', value: '12345678', mask: true },
    ])

    expect(
      uk.extractDepositFields(
        makeAccount({
          schema_in: 'bank_uk',
          iban: 'GB29NWBK60161331926819',
          details: { swiftCode: 'NWBKGB2L' },
        }),
      ),
    ).toEqual([
      { key: 'iban', label: 'IBAN', value: 'GB29NWBK60161331926819', mask: true },
      { key: 'swiftCode', label: 'SWIFT / BIC', value: 'NWBKGB2L' },
    ])
  })

  it('validates bank_africa institution lookup and builds accountName from displayName', () => {
    const africa = getBankRail('bank_africa')
    expect(africa.requiresInstitutionLookup).toBe(true)
    expect(africa.defaultInstitutionCountry).toBe('NG')
    expect(
      africa.validateRecipient(makeRecipientInput({ routing: '', account: '0123456789' })),
    ).toBe('Select or enter a bank / financial institution.')
    expect(africa.validateRecipient(makeRecipientInput({ routing: 'inst-1', account: '' }))).toBe(
      'Enter the recipient account number.',
    )
    expect(
      africa.buildRecipientDetails(
        makeRecipientInput({
          routing: ' inst-1 ',
          account: ' 0123456789 ',
          displayName: 'Chidi Okafor',
        }),
      ),
    ).toEqual({
      schema: 'bank_africa',
      financialInstitutionId: 'inst-1',
      accountNumber: '0123456789',
      accountName: 'Chidi Okafor',
    })
  })
})

describe('bankRailInfo', () => {
  it('returns canonical display metadata for dedicated bank schemas', () => {
    const sepaInfo = bankRailInfo('bank_sepa', 'EUR', 'EURC')
    expect(sepaInfo.title).toBe('European IBAN (EUR)')
    expect(sepaInfo.rails).toEqual(['SEPA'])
  })

  it('customizes generic display metadata with currencyIn and currencyOut for unknown schemas', () => {
    const genericInfo = bankRailInfo('bank_ca', 'cad', 'USDC')
    expect(genericInfo).toMatchObject({
      symbol: 'CAD',
      shortTitle: 'CAD Account',
      title: 'CAD Bank Account',
      railLabel: 'CA',
      subtitle: 'CA · settles to USDC',
    })

    const emptySchema = bankRailInfo('', 'CAD', 'USDC')
    expect(emptySchema.title).toBe('BANK Bank Account')

    const blankSchema = bankRailInfo('   ', 'CAD', 'USDC')
    expect(blankSchema.shortTitle).not.toContain('CAD')
  })
})
