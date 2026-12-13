# F&L Bank Rails Reference (11 Supported Banks)

> Verified against `backend/app/banks/` (`GET /api/meta/banks` and `GET /api/meta/banks/{schema}`) and `DUE-API-GUIDE.md`.

---

## Summary Table

| # | Schema | Aliases | Currency | Endorsement | Async VA | 1st-Party Only | Institution Lookup |
|---|---|---|---|---|---|---|---|
| 1 | `bank_us` | — | `USD` | `usd_pr_bank_v1` | Yes | No | No |
| 2 | `bank_sepa` | — | `EUR` | `eur_va_named_v1` *(optional)* | No | No | No |
| 3 | `bank_uk` | — | `GBP` | `gbp_bank_v1` | No | Yes | No |
| 4 | `bank_mena` | `bank_ae` | `AED` | `aed_bank_v1` | Yes | No | No |
| 5 | `bank_au` | — | `AUD` | `aud_bank_v1` | No | Yes | No |
| 6 | `bank_mexico` | — | `MXN` | — | No | No | No |
| 7 | `bank_br_pix` | `bank_brazil` | `BRL` | `brl_bank_v1` | No | BR: Yes / Non-BR: No | No |
| 8 | `bank_co_breb` | — | `COP` | — | Yes | No | Yes |
| 9 | `bank_africa` | `bank_ng` | `NGN` | — | No | No | Yes |
| 10 | `bank_swift` | — | `USD` | `usd_pr_bank_v1` | Yes | No | No |
| 11 | `bank_ch` | — | `CHF` | `chf_bank_v1` | No | Yes | No |

---

## 1. `bank_us` — US Checking (USD)

- **Endpoint:** `GET /api/meta/banks/bank_us`
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `routingNumber` (or `routingNumberACH`, `routingNumberWire`, `routingNumberRTP`), `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `routing_number`, `account_number`, `bank_name`
- **Notes:** Provisions asynchronously (`details: null` initially -> poll `GET /api/virtual-accounts/{id}` or wait for `virtual_account.updated`). Unavailable to accounts in Pakistan (`PK`).

```json
{
  "schema": "bank_us",
  "aliases": [],
  "currencies": ["USD"],
  "async_provisioning": true,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": true,
  "known_endorsements": ["usd_pr_bank_v1"],
  "compliance_notes": [
    "Requires usd_pr_bank_v1 endorsement (up to 5,000,000 USD).",
    "Virtual accounts provision asynchronously and may start pending.",
    "Unavailable to accounts in Pakistan (PK)."
  ],
  "display": {
    "symbol": "$",
    "short_title": "US Checking",
    "title": "US Checking (USD)",
    "rail_label": "ACH · Wire",
    "subtitle": "ACH & Wire · settles to Base USDC",
    "rails": ["ACH", "Wire"]
  },
  "recipient_fields": [
    { "name": "routingNumber", "label": "ABA Routing Number", "required": true, "placeholder": "9-digit routing", "kind": "text" },
    { "name": "accountNumber", "label": "Account Number", "required": true, "placeholder": "Account number", "kind": "text" },
    { "name": "beneficiaryAddress", "label": "Beneficiary Address", "required": true, "placeholder": "", "kind": "address" }
  ]
}
```

---

## 2. `bank_sepa` — European IBAN (EUR)

- **Endpoint:** `GET /api/meta/banks/bank_sepa`
- **Virtual Account `details` (Due response):** `bankName`, `accountName` / `companyName`, `IBAN` / `iban`, `swiftCode`, `accountType`
- **Normalized DB columns (`virtual_accounts`):** `iban`, `routing_number` (`swiftCode`), `account_number`, `bank_name`

```json
{
  "schema": "bank_sepa",
  "aliases": [],
  "currencies": ["EUR"],
  "async_provisioning": false,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": ["eur_va_named_v1"],
  "compliance_notes": [
    "Optional eur_va_named_v1 endorsement unlocks named EUR IBANs (otherwise Due-named).",
    "Supports 1st-party and 3rd-party SEPA & SEPA Instant pay-ins."
  ],
  "display": {
    "symbol": "€",
    "short_title": "European IBAN",
    "title": "European IBAN (EUR)",
    "rail_label": "SEPA Instant",
    "subtitle": "SEPA & SEPA Instant · settles to Base EURC",
    "rails": ["SEPA"]
  },
  "recipient_fields": [
    { "name": "IBAN", "label": "IBAN", "required": true, "placeholder": "DE89 3704 ...", "kind": "text" }
  ]
}
```

---

## 3. `bank_uk` — UK Account (GBP)

- **Endpoint:** `GET /api/meta/banks/bank_uk`
- **Virtual Account `details` (Due response):** `bankName`, `accountName` / `companyName`, `sortCode`, `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `routing_number` (`sortCode`), `account_number`, `bank_name`

```json
{
  "schema": "bank_uk",
  "aliases": [],
  "currencies": ["GBP"],
  "async_provisioning": false,
  "first_party_only": true,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": ["gbp_bank_v1"],
  "compliance_notes": [
    "Requires gbp_bank_v1 endorsement (34-country allowlist).",
    "First-party pay-ins only (sender name must match account holder)."
  ],
  "display": {
    "symbol": "£",
    "short_title": "UK Account",
    "title": "UK Account (GBP)",
    "rail_label": "Faster Payments",
    "subtitle": "Faster Payments · settles to Base USDC",
    "rails": ["Faster Payments"]
  },
  "recipient_fields": [
    { "name": "sortCode", "label": "Sort Code", "required": true, "placeholder": "6-digit sort code", "kind": "text" },
    { "name": "accountNumber", "label": "Account Number", "required": true, "placeholder": "8-digit account number", "kind": "text" }
  ]
}
```

---

## 4. `bank_mena` (`bank_ae`) — UAE Account (AED)

- **Endpoint:** `GET /api/meta/banks/bank_mena` (or `/api/meta/banks/bank_ae`)
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `IBAN` / `iban`, `swiftCode`, `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `iban`, `routing_number` (`swiftCode`), `account_number`, `bank_name`

```json
{
  "schema": "bank_mena",
  "aliases": ["bank_ae"],
  "currencies": ["AED"],
  "async_provisioning": true,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": true,
  "known_endorsements": ["aed_bank_v1"],
  "compliance_notes": [
    "Requires aed_bank_v1 endorsement.",
    "UAE-resident individuals & UAE mainland companies are ineligible.",
    "UAE free-zone entities (FZE, FZCO, FZ LLC, DIFC, ADGM) require LICENSE + aeBusinessTradeLicenseV1.",
    "Virtual accounts provision asynchronously."
  ],
  "display": {
    "symbol": "د.إ",
    "short_title": "UAE Account",
    "title": "UAE Account (AED)",
    "rail_label": "UAE Local",
    "subtitle": "Local AED bank rail · settles to Base USDC",
    "rails": ["UAE Local"]
  },
  "recipient_fields": [
    { "name": "IBAN", "label": "IBAN", "required": true, "placeholder": "AE07 ...", "kind": "text" },
    { "name": "beneficiaryAddress", "label": "Beneficiary Address", "required": true, "placeholder": "", "kind": "address" }
  ]
}
```

---

## 5. `bank_au` — Australian Account (AUD)

- **Endpoint:** `GET /api/meta/banks/bank_au`
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `bsb`, `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `routing_number` (`bsb`), `account_number`, `bank_name`

```json
{
  "schema": "bank_au",
  "aliases": [],
  "currencies": ["AUD"],
  "async_provisioning": false,
  "first_party_only": true,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": ["aud_bank_v1"],
  "compliance_notes": [
    "Requires aud_bank_v1 endorsement (34-country allowlist).",
    "First-party pay-ins only (Due-named virtual accounts)."
  ],
  "display": {
    "symbol": "A$",
    "short_title": "Australia",
    "title": "Australian Account (AUD)",
    "rail_label": "BSB · NPP",
    "subtitle": "BSB & NPP · settles to Base USDC",
    "rails": ["AUD Local"]
  },
  "recipient_fields": [
    { "name": "bsb", "label": "BSB", "required": true, "placeholder": "6-digit BSB", "kind": "text" },
    { "name": "accountNumber", "label": "Account Number", "required": true, "placeholder": "Account number", "kind": "text" }
  ]
}
```

---

## 6. `bank_mexico` — Mexico Account (MXN)

- **Endpoint:** `GET /api/meta/banks/bank_mexico`
- **Virtual Account `details` (Due response):** `bankName`, `beneficiaryName`, `clabe`
- **Normalized DB columns (`virtual_accounts`):** `account_number` (`clabe`), `bank_name`

```json
{
  "schema": "bank_mexico",
  "aliases": [],
  "currencies": ["MXN"],
  "async_provisioning": false,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": [],
  "compliance_notes": [
    "No additional endorsement required beyond base KYC.",
    "Supports 1st-party and 3rd-party SPEI CLABE transfers."
  ],
  "display": {
    "symbol": "MX$",
    "short_title": "Mexico",
    "title": "Mexico Account (MXN)",
    "rail_label": "SPEI",
    "subtitle": "SPEI CLABE · settles to Base USDC",
    "rails": ["SPEI"]
  },
  "recipient_fields": [
    { "name": "clabe", "label": "SPEI CLABE (18 digits)", "required": true, "placeholder": "18-digit CLABE", "kind": "text" },
    { "name": "beneficiaryName", "label": "Beneficiary Name", "required": true, "placeholder": "Full legal name", "kind": "text" }
  ]
}
```

---

## 7. `bank_br_pix` (`bank_brazil`) — Brazil PIX (BRL)

- **Endpoint:** `GET /api/meta/banks/bank_br_pix` (or `/api/meta/banks/bank_brazil`)
- **Virtual Account `details` (Due response):** `bankName`, `beneficiaryName`, `pixKey`, `qrCode`
- **Normalized DB columns (`virtual_accounts`):** `account_number` (`pixKey` / `accountNumber`), `bank_name`

```json
{
  "schema": "bank_br_pix",
  "aliases": ["bank_brazil"],
  "currencies": ["BRL"],
  "async_provisioning": false,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": ["brl_bank_v1"],
  "compliance_notes": [
    "Requires brl_bank_v1 endorsement (limit 1,200,000 BRL).",
    "Brazil residents require CPF (named VAs, 1st-party only); non-BR residents get Due-named details (1st/3rd party).",
    "Businesses require INCORPORATION_CERT, TAX_ID_NUMBER (CNPJ/NIPC), kybQuestionnaireBrV1, and UBO checks."
  ],
  "display": {
    "symbol": "R$",
    "short_title": "Brazil PIX",
    "title": "Brazil PIX (BRL)",
    "rail_label": "PIX",
    "subtitle": "Instant PIX key · settles to Base USDC",
    "rails": ["PIX"]
  },
  "recipient_fields": [
    { "name": "pixKey", "label": "PIX Key (CPF / email / phone / EVP)", "required": true, "placeholder": "PIX key", "kind": "text" }
  ]
}
```

---

## 8. `bank_co_breb` — Colombia Account (COP)

- **Endpoint:** `GET /api/meta/banks/bank_co_breb`
- **Virtual Account `details` (Due response):** `bankName`, `beneficiaryName`, `brebKey`, `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `account_number`, `bank_name`

```json
{
  "schema": "bank_co_breb",
  "aliases": [],
  "currencies": ["COP"],
  "async_provisioning": true,
  "first_party_only": false,
  "requires_institution_lookup": true,
  "needs_beneficiary_address": false,
  "known_endorsements": [],
  "compliance_notes": [
    "Virtual accounts provision asynchronously; check GET /v1/channels for COP availability.",
    "Institution IDs can be discovered via /api/meta/institutions/CO/bank_co_breb."
  ],
  "display": {
    "symbol": "COL$",
    "short_title": "Colombia",
    "title": "Colombia Account (COP)",
    "rail_label": "Bre-B",
    "subtitle": "Bre-B local rail · settles to Base USDC",
    "rails": ["Bre-B"]
  },
  "recipient_fields": [
    { "name": "accountNumber", "label": "Account Number / Bre-B Key", "required": true, "placeholder": "", "kind": "text" },
    { "name": "bankCode", "label": "Bank / Institution Code", "required": false, "placeholder": "", "kind": "text" }
  ]
}
```

---

## 9. `bank_africa` (`bank_ng`) — Nigeria Account (NGN)

- **Endpoint:** `GET /api/meta/banks/bank_africa` (or `/api/meta/banks/bank_ng`)
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `bankCode`, `accountNumber`
- **Normalized DB columns (`virtual_accounts`):** `routing_number` (`bankCode`), `account_number`, `bank_name`

```json
{
  "schema": "bank_africa",
  "aliases": ["bank_ng"],
  "currencies": ["NGN"],
  "async_provisioning": false,
  "first_party_only": false,
  "requires_institution_lookup": true,
  "needs_beneficiary_address": false,
  "known_endorsements": [],
  "compliance_notes": [
    "No additional endorsement required beyond base KYC.",
    "Requires bank/institution lookup via /api/meta/institutions/{country}/bank_africa."
  ],
  "display": {
    "symbol": "₦",
    "short_title": "Nigeria",
    "title": "Nigeria Account (NGN)",
    "rail_label": "NGN Local",
    "subtitle": "Local NGN rail · settles to Base USDC",
    "rails": ["NGN Local"]
  },
  "recipient_fields": [
    { "name": "accountNumber", "label": "Account Number", "required": true, "placeholder": "", "kind": "text" },
    { "name": "bankCode", "label": "Bank / Institution Code", "required": false, "placeholder": "", "kind": "text" }
  ]
}
```

---

## 10. `bank_swift` — International SWIFT (USD)

- **Endpoint:** `GET /api/meta/banks/bank_swift`
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `swiftCode`, `swiftAccountNumber` / `accountNumber`, `IBAN`
- **Normalized DB columns (`virtual_accounts`):** `routing_number` (`swiftCode`), `account_number` (`swiftAccountNumber` / `accountNumber`), `iban`, `bank_name`

```json
{
  "schema": "bank_swift",
  "aliases": [],
  "currencies": ["USD"],
  "async_provisioning": true,
  "first_party_only": false,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": true,
  "known_endorsements": ["usd_pr_bank_v1"],
  "compliance_notes": [
    "Requires usd_pr_bank_v1 endorsement.",
    "Supports 1st-party and 3rd-party international SWIFT wires."
  ],
  "display": {
    "symbol": "$",
    "short_title": "International SWIFT",
    "title": "International SWIFT (USD)",
    "rail_label": "SWIFT",
    "subtitle": "Global SWIFT wire",
    "rails": ["SWIFT"]
  },
  "recipient_fields": [
    { "name": "swiftCode", "label": "SWIFT / BIC Code", "required": true, "placeholder": "BOFAUS3N", "kind": "text" },
    { "name": "swiftAccountNumber", "label": "Account Number / IBAN", "required": true, "placeholder": "", "kind": "text" },
    { "name": "currency", "label": "Currency", "required": true, "placeholder": "USD", "kind": "text" },
    { "name": "beneficiaryAddress", "label": "Beneficiary Address", "required": true, "placeholder": "", "kind": "address" }
  ]
}
```

---

## 11. `bank_ch` — Swiss Account (CHF)

- **Endpoint:** `GET /api/meta/banks/bank_ch`
- **Virtual Account `details` (Due response):** `bankName`, `accountName`, `IBAN` / `iban`, `swiftCode`
- **Normalized DB columns (`virtual_accounts`):** `iban`, `routing_number` (`swiftCode`), `account_number`, `bank_name`

```json
{
  "schema": "bank_ch",
  "aliases": [],
  "currencies": ["CHF"],
  "async_provisioning": false,
  "first_party_only": true,
  "requires_institution_lookup": false,
  "needs_beneficiary_address": false,
  "known_endorsements": ["chf_bank_v1"],
  "compliance_notes": [
    "Requires chf_bank_v1 endorsement.",
    "First-party pay-ins only (Due-named virtual accounts)."
  ],
  "display": {
    "symbol": "CHF",
    "short_title": "Switzerland",
    "title": "Swiss Account (CHF)",
    "rail_label": "SIC · ACH",
    "subtitle": "Swiss SIC · settles to Base USDC",
    "rails": ["SIC"]
  },
  "recipient_fields": [
    { "name": "IBAN", "label": "Swiss IBAN", "required": true, "placeholder": "CH93 ...", "kind": "text" }
  ]
}
```
