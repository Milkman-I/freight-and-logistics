/* ============================================================
   useInstitutions — institution lookup hook for bank recipient forms.
   ============================================================ */

import { useEffect, useState } from 'react'
import type { BankRailDefinition } from '../../banks/types'
import { CRYPTO_SCHEMAS } from '../../constants/rails'
import { getMetaInstitutions } from '../../services/api'

export function useInstitutions(effectiveSchema: string, activeBankRail: BankRailDefinition) {
  const [instCountry, setInstCountry] = useState('')
  const [instState, setInstState] = useState<{
    key: string
    items: { value: string; label: string }[]
  }>({ key: '', items: [] })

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

  return {
    effectiveInstCountry,
    setInstCountry,
    institutions,
  }
}
