/* ============================================================
   RecipientForm — inline recipient builder for SendModal.
   ============================================================ */

import { useState } from 'react'
import { type Notice, PillButton, Select, TextInput } from '../../../components/ui'
import { createRecipient } from '../../../services/api'
import type { RecipientRow } from '../../../types/money'

const CRYPTO_SCHEMAS = new Set(['evm', 'solana', 'starknet', 'tron'])

export function RecipientForm({
  schemaOptions,
  busy,
  setBusy,
  setNotice,
  onCreated,
}: {
  schemaOptions: { value: string; label: string }[]
  busy: boolean
  setBusy: (b: boolean) => void
  setNotice: (n: Notice | null) => void
  onCreated: (recipient: RecipientRow) => Promise<void>
}) {
  const [accountType, setAccountType] = useState<'individual' | 'business'>('individual')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const [name, setName] = useState('')
  const [selectedSchema, setSelectedSchema] = useState('')
  const [routing, setRouting] = useState('')
  const [account, setAccount] = useState('')
  const [iban, setIban] = useState('')
  const [swiftCode, setSwiftCode] = useState('')
  const [currency, setCurrency] = useState('USD')
  const [address, setAddress] = useState('')
  const [street, setStreet] = useState('')
  const [city, setCity] = useState('')
  const [stateCode, setStateCode] = useState('')
  const [postalCode, setPostalCode] = useState('')
  const [country, setCountry] = useState('USA')

  const effectiveSchema =
    selectedSchema && schemaOptions.some((s) => s.value === selectedSchema)
      ? selectedSchema
      : (schemaOptions[0]?.value ?? '')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setNotice(null)
    if (!effectiveSchema) {
      setNotice({ kind: 'error', message: 'Select a recipient type.' })
      return
    }
    const isCryptoSchema = CRYPTO_SCHEMAS.has(effectiveSchema)

    if (isCryptoSchema) {
      const label = name.trim()
      const addr = address.trim()
      if (!label) {
        setNotice({ kind: 'error', message: 'Enter a label for the crypto wallet recipient.' })
        return
      }
      if (!addr) {
        setNotice({ kind: 'error', message: 'Enter the recipient wallet address.' })
        return
      }
      if (effectiveSchema === 'evm' && !/^0x[a-fA-F0-9]{40}$/.test(addr)) {
        setNotice({
          kind: 'error',
          message: 'Enter a valid EVM address starting with 0x (42 characters).',
        })
        return
      }
      setBusy(true)
      try {
        const created = await createRecipient({
          name: label,
          is_external: true,
          details: { schema: effectiveSchema, address: addr },
        })
        await onCreated(created)
      } catch (err) {
        setNotice({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Failed to create recipient.',
        })
      } finally {
        setBusy(false)
      }
      return
    }

    const displayName =
      accountType === 'individual' ? `${firstName.trim()} ${lastName.trim()}`.trim() : name.trim()

    if (accountType === 'individual' && (!firstName.trim() || !lastName.trim())) {
      setNotice({
        kind: 'error',
        message: 'Enter first and last name for an individual recipient.',
      })
      return
    }
    if (accountType === 'business' && !name.trim()) {
      setNotice({ kind: 'error', message: 'Enter the recipient company name.' })
      return
    }
    const needsAddress =
      effectiveSchema === 'bank_us' ||
      effectiveSchema === 'bank_swift' ||
      effectiveSchema === 'bank_mena'

    if (needsAddress) {
      if (
        !street.trim() ||
        !city.trim() ||
        !stateCode.trim() ||
        !postalCode.trim() ||
        !country.trim()
      ) {
        setNotice({
          kind: 'error',
          message: 'Enter full beneficiary address (street, city, state, postal code, country).',
        })
        return
      }
    }

    if (effectiveSchema === 'bank_us' && (!routing.trim() || !account.trim())) {
      setNotice({ kind: 'error', message: 'Enter routing and account number for US ACH.' })
      return
    } else if (effectiveSchema === 'bank_swift' && (!swiftCode.trim() || !account.trim())) {
      setNotice({
        kind: 'error',
        message: 'Enter SWIFT / BIC code and account number for SWIFT wire.',
      })
      return
    } else if (
      (effectiveSchema === 'bank_sepa' ||
        effectiveSchema === 'bank_ae' ||
        effectiveSchema === 'bank_mena') &&
      !iban.trim()
    ) {
      setNotice({ kind: 'error', message: 'Enter a valid IBAN.' })
      return
    } else if (effectiveSchema === 'bank_mexico') {
      if (!account.trim()) {
        setNotice({ kind: 'error', message: 'Enter a valid SPEI CLABE.' })
        return
      }
    } else if (effectiveSchema === 'bank_br_pix' || effectiveSchema === 'bank_brazil') {
      if (!account.trim()) {
        setNotice({ kind: 'error', message: 'Enter a valid PIX key.' })
        return
      }
    } else if (effectiveSchema === 'bank_uk' && (!account.trim() || !routing.trim())) {
      setNotice({ kind: 'error', message: 'Enter sort code and account number for UK Faster Payments.' })
      return
    } else if (effectiveSchema === 'bank_au' && (!account.trim() || !routing.trim())) {
      setNotice({ kind: 'error', message: 'Enter BSB and account number for Australian NPP.' })
      return
    } else if (!needsAddress && effectiveSchema !== 'bank_sepa' && effectiveSchema !== 'bank_ae' && !account.trim()) {
      setNotice({ kind: 'error', message: 'Enter the recipient account number or IBAN.' })
      return
    }

    const ownerFields =
      accountType === 'individual'
        ? { accountType: 'individual', firstName: firstName.trim(), lastName: lastName.trim() }
        : { accountType: 'business', companyName: name.trim() }

    const addressPayload = {
      street_line_1: street.trim(),
      city: city.trim(),
      state: stateCode.trim().toUpperCase(),
      postal_code: postalCode.trim(),
      country: country.trim().toUpperCase(),
    }

    const details: Record<string, unknown> =
      effectiveSchema === 'bank_us'
        ? {
            schema: 'bank_us',
            ...ownerFields,
            routingNumber: routing.trim(),
            accountNumber: account.trim(),
            beneficiaryAddress: addressPayload,
          }
        : effectiveSchema === 'bank_swift'
          ? {
              schema: 'bank_swift',
              ...ownerFields,
              swiftCode: swiftCode.trim().toUpperCase(),
              swiftAccountNumber: account.trim(),
              currency: currency.trim().toUpperCase(),
              beneficiaryAddress: addressPayload,
            }
          : effectiveSchema === 'bank_mena'
            ? {
                schema: 'bank_mena',
                ...ownerFields,
                IBAN: iban.trim().replace(/\s+/g, '').toUpperCase(),
                beneficiaryAddress: addressPayload,
              }
            : effectiveSchema === 'bank_sepa' || effectiveSchema === 'bank_ae'
              ? {
                  schema: effectiveSchema,
                  ...ownerFields,
                  IBAN: iban.trim().replace(/\s+/g, '').toUpperCase(),
                }
              : effectiveSchema === 'bank_uk'
                ? {
                    schema: 'bank_uk',
                    ...ownerFields,
                    sortCode: routing.trim(),
                    accountNumber: account.trim(),
                  }
                : effectiveSchema === 'bank_au'
                  ? {
                      schema: 'bank_au',
                      ...ownerFields,
                      bsb: routing.trim(),
                      accountNumber: account.trim(),
                    }
                  : effectiveSchema === 'bank_mexico'
                    ? {
                        schema: 'bank_mexico',
                        clabe: account.trim(),
                        beneficiaryName: displayName,
                      }
                    : effectiveSchema === 'bank_br_pix' || effectiveSchema === 'bank_brazil'
                      ? {
                          schema: effectiveSchema,
                          ...ownerFields,
                          pixKey: account.trim(),
                        }
                      : {
                          schema: effectiveSchema,
                          ...ownerFields,
                          accountNumber: account.trim(),
                          ...(routing.trim() ? { bankCode: routing.trim() } : {}),
                        }

    setBusy(true)
    try {
      const created = await createRecipient({
        name: displayName,
        is_external: true,
        details,
      })
      await onCreated(created)
    } catch (err) {
      setNotice({
        kind: 'error',
        message: err instanceof Error ? err.message : 'Failed to create recipient.',
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-2xl border border-line bg-fog p-4">
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <Select
          value={accountType}
          onChange={(v) => setAccountType(v as 'individual' | 'business')}
          options={[
            { value: 'individual', label: 'Individual' },
            { value: 'business', label: 'Business' },
          ]}
        />
        <Select
          value={effectiveSchema}
          onChange={setSelectedSchema}
          options={
            schemaOptions.length > 0
              ? schemaOptions
              : [{ value: '', label: 'Loading schemas…' }]
          }
        />
      </div>
      {effectiveSchema && CRYPTO_SCHEMAS.has(effectiveSchema) ? (
        <div className="space-y-2.5">
          <TextInput
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Wallet label (e.g. Treasury Wallet)"
            className="bg-paper"
          />
          <TextInput
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder={
              effectiveSchema === 'evm'
                ? '0x… EVM wallet address'
                : `${effectiveSchema.toUpperCase()} wallet address`
            }
            className="bg-paper font-mono"
          />
        </div>
      ) : (
        <>
          {accountType === 'individual' ? (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <TextInput
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="First name"
                className="bg-paper"
              />
              <TextInput
                value={lastName}
                onChange={(e) => setLastName(e.target.value)}
                placeholder="Last name"
                className="bg-paper"
              />
            </div>
          ) : (
            <TextInput
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Company legal name"
              className="bg-paper"
            />
          )}
          {effectiveSchema === 'bank_us' ? (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <TextInput
                value={routing}
                onChange={(e) => setRouting(e.target.value)}
                placeholder="Routing number (9 digits)"
                className="bg-paper"
              />
              <TextInput
                value={account}
                onChange={(e) => setAccount(e.target.value)}
                placeholder="Account number"
                className="bg-paper"
              />
            </div>
          ) : effectiveSchema === 'bank_swift' ? (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              <TextInput
                value={swiftCode}
                onChange={(e) => setSwiftCode(e.target.value)}
                placeholder="SWIFT / BIC code"
                className="bg-paper font-mono"
              />
              <TextInput
                value={account}
                onChange={(e) => setAccount(e.target.value)}
                placeholder="Account number / IBAN"
                className="bg-paper"
              />
              <Select
                value={currency}
                onChange={setCurrency}
                options={[
                  { value: 'USD', label: 'USD' },
                  { value: 'EUR', label: 'EUR' },
                  { value: 'GBP', label: 'GBP' },
                ]}
              />
            </div>
          ) : effectiveSchema === 'bank_sepa' ||
            effectiveSchema === 'bank_ae' ||
            effectiveSchema === 'bank_mena' ? (
            <TextInput
              value={iban}
              onChange={(e) => setIban(e.target.value)}
              placeholder="IBAN (e.g. DE89370400440532013000)"
              className="bg-paper"
            />
          ) : effectiveSchema === 'bank_uk' || effectiveSchema === 'bank_au' ? (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <TextInput
                value={routing}
                onChange={(e) => setRouting(e.target.value)}
                placeholder={effectiveSchema === 'bank_uk' ? 'Sort code (6 digits)' : 'BSB (6 digits)'}
                className="bg-paper"
              />
              <TextInput
                value={account}
                onChange={(e) => setAccount(e.target.value)}
                placeholder="Account number"
                className="bg-paper"
              />
            </div>
          ) : effectiveSchema === 'bank_mexico' ||
            effectiveSchema === 'bank_br_pix' ||
            effectiveSchema === 'bank_brazil' ? (
            <TextInput
              value={account}
              onChange={(e) => setAccount(e.target.value)}
              placeholder={
                effectiveSchema === 'bank_mexico' ? 'SPEI CLABE (18 digits)' : 'PIX Key (CPF / email / EVP)'
              }
              className="bg-paper"
            />
          ) : (
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <TextInput
                value={account}
                onChange={(e) => setAccount(e.target.value)}
                placeholder="Account number / IBAN"
                className="bg-paper"
              />
              <TextInput
                value={routing}
                onChange={(e) => setRouting(e.target.value)}
                placeholder="Bank / Sort / Routing code (optional)"
                className="bg-paper"
              />
            </div>
          )}
          {(effectiveSchema === 'bank_us' ||
            effectiveSchema === 'bank_swift' ||
            effectiveSchema === 'bank_mena') && (
            <div className="space-y-2.5">
              <TextInput
                value={street}
                onChange={(e) => setStreet(e.target.value)}
                placeholder="Street address (e.g. 123 Main St)"
                className="bg-paper"
              />
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <TextInput
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="City"
                  className="bg-paper"
                />
                <TextInput
                  value={stateCode}
                  onChange={(e) => setStateCode(e.target.value)}
                  placeholder="State (e.g. US-NY)"
                  className="bg-paper"
                />
                <TextInput
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                  placeholder="ZIP / Postal"
                  className="bg-paper"
                />
                <TextInput
                  value={country}
                  onChange={(e) => setCountry(e.target.value)}
                  placeholder="Country (USA)"
                  className="bg-paper"
                />
              </div>
            </div>
          )}
        </>
      )}
      <PillButton type="submit" size="sm" disabled={busy}>
        Save recipient
      </PillButton>
    </form>
  )
}
