/* ============================================================
   RecipientForm — inline recipient builder for SendModal.
   ============================================================ */

import { useEffect, useState } from 'react'
import { getBankRail } from '../../../banks'
import { type Notice, PillButton, Select, TextInput } from '../../../components/ui'
import { createRecipient, getMetaInstitutions } from '../../../services/api'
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
  const [instCountry, setInstCountry] = useState('')
  const [instState, setInstState] = useState<{
    key: string
    items: { value: string; label: string }[]
  }>({ key: '', items: [] })

  const effectiveSchema =
    selectedSchema && schemaOptions.some((s) => s.value === selectedSchema)
      ? selectedSchema
      : (schemaOptions[0]?.value ?? '')

  const activeBankRail = getBankRail(effectiveSchema)
  const effectiveInstCountry =
    instCountry &&
    (activeBankRail.institutionCountryOptions?.some((c) => c.value === instCountry) ?? true)
      ? instCountry
      : (activeBankRail.defaultInstitutionCountry ?? '')
  const instLookupKey =
    effectiveSchema &&
    !CRYPTO_SCHEMAS.has(effectiveSchema) &&
    activeBankRail.requiresInstitutionLookup &&
    effectiveInstCountry
      ? `${effectiveSchema}:${effectiveInstCountry}`
      : ''
  const institutions = instState.key === instLookupKey ? instState.items : []

  useEffect(() => {
    if (!instLookupKey) return
    let cancelled = false
    getMetaInstitutions(effectiveInstCountry, effectiveSchema)
      .then((list) => {
        if (!cancelled) setInstState({ key: instLookupKey, items: list })
      })
      .catch(() => {
        if (!cancelled) setInstState({ key: instLookupKey, items: [] })
      })
    return () => {
      cancelled = true
    }
  }, [instLookupKey, effectiveInstCountry, effectiveSchema])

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

    const addressComplete = Boolean(
      street.trim() && city.trim() && stateCode.trim() && postalCode.trim() && country.trim(),
    )

    const bankRail = activeBankRail
    const effectiveRouting =
      bankRail.requiresInstitutionLookup && institutions.length > 0 && !routing.trim()
        ? (institutions[0]?.value ?? '')
        : routing
    const recipientInput = {
      schema: effectiveSchema,
      ownerFields,
      displayName,
      routing: effectiveRouting,
      account,
      iban,
      swiftCode,
      currency,
      addressPayload,
      addressComplete,
    }

    const validationError = bankRail.validateRecipient(recipientInput)
    if (validationError) {
      setNotice({ kind: 'error', message: validationError })
      return
    }

    const details = bankRail.buildRecipientDetails(recipientInput)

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
            schemaOptions.length > 0 ? schemaOptions : [{ value: '', label: 'Loading schemas…' }]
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
          {(() => {
            const bankRail = activeBankRail
            const fieldValues = {
              routing,
              account,
              iban,
              swiftCode,
              currency,
            }
            const fieldSetters = {
              routing: setRouting,
              account: setAccount,
              iban: setIban,
              swiftCode: setSwiftCode,
              currency: setCurrency,
            }
            const gridCols =
              bankRail.recipientFields.length >= 3
                ? 'sm:grid-cols-3'
                : bankRail.recipientFields.length === 2
                  ? 'sm:grid-cols-2'
                  : 'grid-cols-1'
            return (
              <>
                {bankRail.requiresInstitutionLookup &&
                  bankRail.institutionCountryOptions &&
                  bankRail.institutionCountryOptions.length > 1 && (
                    <Select
                      value={effectiveInstCountry}
                      onChange={(v) => {
                        setInstCountry(v)
                        setRouting('')
                      }}
                      options={bankRail.institutionCountryOptions}
                    />
                  )}
                <div className={`grid grid-cols-1 gap-2.5 ${gridCols}`}>
                  {bankRail.recipientFields.map((spec) => {
                    if (
                      spec.key === 'routing' &&
                      bankRail.requiresInstitutionLookup &&
                      institutions.length > 0
                    ) {
                      return (
                        <Select
                          key={spec.key}
                          value={routing || institutions[0]?.value || ''}
                          onChange={setRouting}
                          options={institutions}
                        />
                      )
                    }
                    return spec.options ? (
                      <Select
                        key={spec.key}
                        value={fieldValues[spec.key]}
                        onChange={fieldSetters[spec.key]}
                        options={spec.options.map((opt) => ({ value: opt, label: opt }))}
                      />
                    ) : (
                      <TextInput
                        key={spec.key}
                        value={fieldValues[spec.key]}
                        onChange={(e) => fieldSetters[spec.key](e.target.value)}
                        placeholder={spec.placeholder}
                        className={spec.mono ? 'bg-paper font-mono' : 'bg-paper'}
                      />
                    )
                  })}
                </div>
                {bankRail.needsBeneficiaryAddress && (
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
            )
          })()}
        </>
      )}
      <PillButton type="submit" size="sm" disabled={busy}>
        Save recipient
      </PillButton>
    </form>
  )
}
