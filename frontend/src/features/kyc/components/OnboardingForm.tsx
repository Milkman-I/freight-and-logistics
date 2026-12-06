/* ============================================================
   kyc/components/OnboardingForm — Stage 1 Individual KYC / Business KYB form.
   ============================================================ */

import { useEffect, useRef, useState } from 'react'
import { FieldLabel, PillButton, SectionCard, Select, TextInput } from '../../../components/ui'
import { getCategories, getCountries } from '../../../services/api'
import { readCache, writeCache } from '../../../services/cache'
import type { MetaCategory, MetaCountry } from '../../../types/money'
import type { AccountType } from '../../../types/user'

export function OnboardingForm({
  initialLegalName,
  busy,
  onSubmit,
}: {
  initialLegalName: string
  busy: boolean
  onSubmit: (payload: {
    type: AccountType
    name: string
    country: string
    category: string
  }) => Promise<void>
}) {
  const [accountType, setAccountType] = useState<AccountType>('individual')
  const accountTypeRef = useRef<AccountType>('individual')
  const [legalName, setLegalName] = useState<string | null>(null)
  const effectiveLegalName = legalName ?? initialLegalName
  const [countries, setCountries] = useState<MetaCountry[]>(
    () => readCache<MetaCountry[]>('meta', 'countries') ?? [],
  )
  const [country, setCountry] = useState(() => {
    const cached = readCache<MetaCountry[]>('meta', 'countries') ?? []
    return cached.some((c) => c.code === 'US') ? 'US' : (cached[0]?.code ?? '')
  })
  const [categories, setCategories] = useState<MetaCategory[]>(
    () => readCache<MetaCategory[]>('meta', 'categories:individual') ?? [],
  )
  const [category, setCategory] = useState(() => {
    const cached = readCache<MetaCategory[]>('meta', 'categories:individual') ?? []
    return cached[0]?.code ?? ''
  })
  const [metaError, setMetaError] = useState(false)

  useEffect(() => {
    if (countries.length > 0) return
    void getCountries()
      .then((list) => {
        setCountries(list)
        writeCache('meta', 'countries', list)
        if (list.length > 0) {
          setCountry((prev) =>
            prev && list.some((c) => c.code === prev)
              ? prev
              : list.some((c) => c.code === 'US')
                ? 'US'
                : list[0].code,
          )
        }
      })
      .catch(() => setMetaError(true))
  }, [countries.length])

  useEffect(() => {
    if (categories.length > 0) return
    const targetType = accountType
    void getCategories(targetType)
      .then((list) => {
        if (accountTypeRef.current !== targetType) return
        setCategories(list)
        writeCache('meta', `categories:${targetType}`, list)
        if (list.length > 0) {
          setCategory((prev) => (list.some((c) => c.code === prev) ? prev : list[0].code))
        }
      })
      .catch(() => setMetaError(true))
  }, [accountType, categories.length])

  function handleTypeChange(nextType: AccountType) {
    accountTypeRef.current = nextType
    setAccountType(nextType)
    setMetaError(false)
    const cacheKey = `categories:${nextType}`
    const cached = readCache<MetaCategory[]>('meta', cacheKey)
    if (cached && cached.length > 0) {
      setCategories(cached)
      setCategory((prev) => (cached.some((c) => c.code === prev) ? prev : cached[0].code))
      return
    }
    void getCategories(nextType)
      .then((list) => {
        if (accountTypeRef.current !== nextType) return
        setCategories(list)
        writeCache('meta', cacheKey, list)
        if (list.length > 0) {
          setCategory((prev) => (list.some((c) => c.code === prev) ? prev : list[0].code))
        }
      })
      .catch(() => setMetaError(true))
  }

  const metaReady = countries.length > 0 && categories.length > 0 && Boolean(country && category)

  return (
    <SectionCard
      title="Create verification profile"
      subtitle="Choose personal KYC or company KYB onboarding."
      action={
        <div className="inline-flex rounded-full bg-[#163300] p-1">
          {(['individual', 'business'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => handleTypeChange(t)}
              className={`rounded-full px-4 py-1.5 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors ${
                accountType === t
                  ? 'bg-[#9FE870] text-[#163300]'
                  : 'text-[#E9F5DF] hover:text-[#9FE870]'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void onSubmit({ type: accountType, name: effectiveLegalName, country, category })
        }}
        className="mt-6 space-y-4"
      >
        <div>
          <FieldLabel>
            {accountType === 'business' ? 'Registered legal business name' : 'Full legal name'}
          </FieldLabel>
          <TextInput
            value={effectiveLegalName}
            onChange={(e) => setLegalName(e.target.value)}
            placeholder={accountType === 'business' ? 'Acme Freight LLC' : 'Jane Doe'}
          />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel>Country</FieldLabel>
            <Select
              value={country}
              onChange={setCountry}
              options={
                countries.length > 0
                  ? countries.map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))
                  : [{ value: '', label: metaError ? 'Unavailable' : 'Loading countries…' }]
              }
            />
          </div>
          <div>
            <FieldLabel>Category</FieldLabel>
            <Select
              value={category}
              onChange={setCategory}
              options={
                categories.length > 0
                  ? categories.map((c) => ({ value: c.code, label: c.name }))
                  : [{ value: '', label: metaError ? 'Unavailable' : 'Loading categories…' }]
              }
            />
          </div>
        </div>

        {metaError && !metaReady && (
          <p className="text-xs text-[#9B1C12]">
            Could not load supported countries/categories from the backend. Refresh to retry.
          </p>
        )}

        <PillButton type="submit" disabled={busy || !metaReady} className="!mt-6 h-12 w-full">
          {busy
            ? 'Creating profile…'
            : `Start ${accountType === 'business' ? 'Business KYB' : 'Individual KYC'}`}
        </PillButton>
      </form>
    </SectionCard>
  )
}
