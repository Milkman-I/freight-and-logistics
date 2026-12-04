# Due Network API — Complete Developer Guide

> Synthesized from all 149 pages of the official Due documentation (`https://due.readme.io/docs/overview`, Guides, OpenAPI Reference, and Changelogs).

---

## Table of Contents

1. [Overview & API Basics](#1-overview--api-basics)
2. [Coverage, Networks, Currencies, Payment Methods & Fees](#2-coverage-networks-currencies-payment-methods--fees)
3. [Account Management & Wallet Linking](#3-account-management--wallet-linking)
4. [Terms of Service (ToS) Acceptance](#4-terms-of-service-tos-acceptance)
5. [KYC / KYB & Compliance Lifecycle](#5-kyc--kyb--compliance-lifecycle)
6. [Virtual Accounts](#6-virtual-accounts)
7. [Moving Money: Transfers, Recipients, Quotes, FX & QR Payments](#7-moving-money-transfers-recipients-quotes-fx--qr-payments)
8. [Webhooks & Ed25519 Signature Verification](#8-webhooks--ed25519-signature-verification)
9. [Due Wallets (MPC Vaults) & Alternative Wallets](#9-due-wallets-mpc-vaults--alternative-wallets)
10. [Sandbox Testing & Simulation](#10-sandbox-testing--simulation)
11. [Complete API Reference Index (All 88 Endpoints)](#11-complete-api-reference-index-all-88-endpoints)
12. [F&L Backend Integration Blueprint (FastAPI + Supabase)](#12-fl-backend-integration-blueprint-fastapi--supabase)

---

## 1. Overview & API Basics

Due provides cross-border payment infrastructure bridging local fiat rails (ACH, Wire, SWIFT, SEPA, Faster Payments, PIX, SPEI, mobile money, etc.) with stablecoins (USDC, USDT, EURC, BRLA) across major blockchains.

### Environments & Base URLs

| Surface | Sandbox | Production |
| --- | --- | --- |
| **Main API (`/v1`)** | `https://api.sandbox.due.network` | `https://api.due.network` |
| **FX API (`/fx`)** | `https://api.sandbox.due.network/fx` *(or prod `/fx`)* | `https://api.due.network/fx` |
| **Dashboard / Hosted Flows** | `https://app.sandbox.due.network` | `https://app.due.network` |
| **Sandbox Stub Tools (`/dev`)** | `https://dev.sandbox.due.network` | *N/A (sandbox only)* |

- **Main API (`/v1`)**: Account management, KYC/KYB, virtual accounts, wallets, recipients, quotes, transfers, webhooks, and MPC vaults. Requires authentication.
- **FX API (`/fx`)**: Read-only market rates, history, and indicative quotes. **No authentication required**, rate-limited per minute.

### Authentication & Scoping Headers

1. **API Key (`Authorization`)**
   - Obtain keys from **Developers > API keys** (platform dashboard) or **Settings > API keys** (business portal), or issue programmatically via `POST /v1/api_keys` (max **10** active keys per account; exceeding returns `err_api_key_limit_reached`).
   - Keys start with `dk_`. Pass in every `/v1` request:
     ```http
     Authorization: Bearer dk_...
     ```
   - API keys do **not** require `Due-Totp-Code` (TOTP applies only to dashboard user sessions).

2. **Sub-Account Scoping (`Due-Account-Id`)**
   - Platforms act on behalf of end-user accounts by passing:
     ```http
     Due-Account-Id: acct_...
     ```
   - **Required** on account-scoped routes: KYC/KYB, endorsements, information requests (except global list), recipients, virtual accounts, wallets, webhook endpoints (when scoped), and transfer creation / quotes / estimates.
   - **Optional** on list endpoints: `GET /v1/transfers`, `GET /v1/channels`, `GET /v1/transactions`, `GET /v1/information_requests`.

3. **Delegated User Scoping (`Due-Delegated-User-Id`)**
   - Required to scope `/v1/vaults` calls to a specific delegated user created via `POST /v1/delegated_users`.

### Rate Limits

- `/v1` uses **fair-use throttling** (no fixed published req/s). On HTTP `429`, use exponential backoff. Repeated failed sign-in, OTP, or TOTP attempts trigger a temporary lock.
- `/fx` has explicit per-minute limits: `GET /fx/markets` (`60/min`), `GET /fx/markets/{base}/{quote}` (`120/min`), `GET /fx/markets/{base}/{quote}/history` (`30/min`), `POST /fx/quote` (`100/min`).

### Error Response Format & Key Codes

```json
{
  "success": false,
  "message": "Quote exceeds limit",
  "httpCode": 400,
  "code": "err_quote_limit_exceeded",
  "dueCode": "err_quote_limit_exceeded",
  "data": { "limit": "10000", "amount": "12000", "currency": "USD" },
  "requestId": "8f1c..."
}
```

- Always match programmatically on `code` (mirrored in `dueCode`).
- Log `requestId` for Due support; HTTP `500` returns a generic message.
- Validation failures (`422 err_validation`) return field-level errors in `data` using dot notation (e.g., `{"routingNumber": "required", "beneficiaryAddress.street_line_1": "required"}`).

| Category | Common Error Codes |
| --- | --- |
| **Auth / Platform** | `err_unauthorized` (401), `err_forbidden` (403), `err_platform_deactivated` (422), `err_api_key_limit_reached` (422) |
| **Accounts / ToS** | `err_account_external_id_conflict` (409), `err_tos_not_accepted` (422), `err_tos_ip_address_required` (400), `err_invalid_feature_flag` (403) |
| **KYC / Endorsements** | `err_kyc_not_passed` (400), `err_kyc_already_passed` (400), `err_endorsement_required` (400), `err_endorsement_already_exists` (409), `err_endorsement_not_available` (422), `err_kyc_submission_finalized` (422), `err_kyc_has_open_submissions` (422) |
| **Channels / VAs** | `err_channel_not_found` (400), `err_channel_restricted` (400), `err_virtual_account_deactivated` (400), `err_channel_virtual_account_closure_unsupported` (400) |
| **Quotes / Transfers** | `err_quote_limit_below_minimum` (400), `err_quote_limit_below_fee` (400), `err_quote_limit_exceeded` (400), `err_transfer_external_id_exists` (409), `err_purpose_required` (400), `err_aml_risk_score_hit` (403) |
| **Webhooks** | `err_webhook_endpoint_invalid_url` (400), `err_webhook_endpoint_already_exists` (409), `err_webhook_endpoint_limit_reached` (422), `err_account_not_verified_business` (403) |

### Recent API Releases (v1.2 & v1.3.0)

- **v1.2**: `GET/POST /v1/feature_flags`, `GET /v1/information_requests`, `GET /v1/transfers/{id}/information_requests`, `GET /v1/kyc/submissions/{id}/beneficiaries`, `DELETE /v1/recipients/{id}`.
- **v1.3.0**: Cursor-paginated `GET /v1/accounts/paginate`, account `featureFlags` via `POST /v1/accounts/{accountId}`, `/v1/delegated_users`, `/v1/employees` + TOTP 2FA, `GET /v1/transactions`, `POST /v1/kyc/submissions/{id}/agreements`, `POST /v1/kyc/update_profile`.

---

## 2. Coverage, Networks, Currencies, Payment Methods & Fees

### Geo-Coverage & Restrictions

- **Prohibited countries**: Afghanistan, Belarus, Central African Republic, China, Cuba, DR Congo, Eritrea, Guinea-Bissau, Iran, Iraq, Lebanon, Libya, Mali, Myanmar, Nicaragua, North Korea, Russian Federation, Somalia, South Sudan, Sudan, Syria, disputed/occupied territories of Ukraine (Donbas, Donetsk, Luhansk, Crimea, Eastern Ukraine), Venezuela, Yemen, Zimbabwe.
- **Prohibited industries**: Arms/defense/military, atomic power, correspondent banks, counterfeit goods, CSAM, human trafficking, illicit drugs, proliferation financing, pyramid/Ponzi schemes, shell companies, unlicensed banks, unlicensed gambling/betting, unlicensed pharmaceuticals, unlicensed remittance agents, wildlife trafficking, and other illicit/unlicensed activities.
- **Virtual account currency restrictions**:
  - **AED**: UAE-resident individuals are ineligible; UAE nationals residing abroad are eligible with foreign proof of address. UAE mainland companies are ineligible; UAE free-zone (`FZE`, `FZCO`, `FZ LLC`) and financial free-zone (`DIFC`, `ADGM`) entities are eligible subject to partner approval.
  - **GBP**: First-party pay-ins only (sender must match account holder).
  - **USD**: Unavailable to accounts in Pakistan (`PK`).
  - **BRL**: Requires `brl_bank_v1`. BR residents get named details and first-party-only pay-ins/payouts (third-party on request); non-BR residents get Due-named details and 1st/3rd-party pay-ins/payouts.

### Supported Blockchains & Tokens

| Network | Tokens | Notes |
| --- | --- | --- |
| **Ethereum** | `USDC`, `USDT`, `EURC`, `BRLA` | `USDG` coming soon |
| **Base** | `USDC`, `EURC`, `BRLA` | Instant settlement; free on-chain payout |
| **Arbitrum** | `USDC`, `USDT` | |
| **Optimism** | `USDC`, `EURC` | |
| **Polygon** | `USDC`, `USDT` | |
| **Solana** | `USDC`, `EURC`, `USDT` | `USDG` coming soon |
| **Avalanche** | `USDC` | |
| **Starknet** | `USDC` | |
| **BNB Chain** | `USDC`, `USDT` | |
| **Tron** | `USDT` | Virtual accounts & payouts only (min 50 USDT on payout) |
| **Tempo** | `USDC` | |
| **Plasma** | `USDT` | |

> **EU restriction**: `USDT` is not available for clients in the EU. Always verify enabled routes via `GET /v1/channels` (an asset in `GET /v1/tokens` without an enabled channel is not tradeable).

### Supported Fiat Virtual Accounts & Rails

Always treat `GET /v1/channels` (with `Due-Account-Id`) as the source of truth. Channel types are `deposit` (quoted pay-in), `static_deposit` (virtual account), and `withdrawal` (payout).

| Currency | Rails (`API rail`) | VA Pay-ins | Account Naming | Endorsement Required |
| --- | --- | --- | --- | --- |
| **USD** | ACH (`ach`), FedWire (`wire`), SWIFT (`swift`), FedNow (`fednow` payout) | 1st/3rd party | Named | `usd_pr_bank_v1` |
| **EUR** | SEPA / SEPA Instant (`sepa`) | 1st/3rd party | Due-named by default; Named with endorsement | Optional `eur_va_named_v1` |
| **GBP** | Faster Payments (`fp`) | 1st party only | Named | `gbp_bank_v1` |
| **AUD** | NPP (`aud_local`) | 1st party only | Due-named | `aud_bank_v1` |
| **CHF** | SIC ACH/RTGS (`chf_sic_ach`, `chf_sic_rtgs`) | 1st party only | Due-named | `chf_bank_v1` |
| **AED** | Local transfer (`mena_local`) | 1st/3rd party | Named | `aed_bank_v1` |
| **BRL** | PIX (`brl_pix`) | BR: 1st only; Non-BR: 1st/3rd | QR / Pix-key (Named for BR) | `brl_bank_v1` |
| **MXN** | SPEI (`spei`) | 1st/3rd party | CLABE | None |
| **NGN** | NIP (`ngn_local`) | 1st/3rd party | Nuban | None |
| **COP** | BRE-B (`cop_breb`) | *(Suspended)* | QR / Bre-B key | — |

Additional **payout-only** and **pay-in** fiat rails exist across Europe (`dkk_local`, `nok_local`, `pln_local`), Americas (`bob_local`, `cad_eft`, `clp_local`, `cop_local`, `crc_local`, `dop_local`, `dop_ewallet`, `gtq_local`, `gtq_ewallet`, `hnl_local`, `jmd_local`, `slv_local`), Africa (`egp_local`, `sle_local`, `tzs_local`, `ugx_local`, `xof_local`, `zmw_local`), and APAC/ME (`cny_wechatpay`, `cny_alipay`, `hkd_fps`, `inr_upi`, `inr_local`, `idr_local`, `idr_ewallet`, `ils_local`, `jpy_local`, `krw_local`, `myr_local`, `php_local`, `php_ewallet`, `pkr_raast`, `pkr_ewallet`, `bdt_local`, `bdt_ewallet`, `sar_local`, `thb_local`, `try_fast`, `vnd_local`).

### Fee Model & Application Fees

Every transaction cost is additive across up to four components:

1. **Source-channel fee**: `feeBps` + `feeFixed` from `GET /v1/channels` (source rail).
2. **Destination-channel fee**: `feeBps` + `feeFixed` from `GET /v1/channels` (on-chain rails are `0` bps + `0` fixed).
3. **FX markup**: `fxMarkup` in basis points, already baked into `fxRate`.
4. **Application fee (platforms only)**: `applicationFeeBps` (positive = markup, negative = subsidy) and/or `applicationFeeAmount`.

```text
Total variable fee (bps) = fxMarkup + source feeBps + destination feeBps + applicationFeeBps
Total fixed fee          = source feeFixed + destination feeFixed + applicationFeeAmount
```

- **Quotes / Estimates**: Place `applicationFeeBps` / `applicationFeeAmount` inside **either** `source` or `destination` (never both → `err_quote_application_fee_one_side_only`; top-level fields are ignored). Subsidies cannot exceed Due's total fee (`err_quote_application_fee_exceeds_internal_fee`). Note that `destination.fee` / `destination.totalFee` in a fiat-to-crypto quote restate the source fee in destination currency — **count each fee once**.
- **Virtual Accounts**: `fxMarkup + source feeBps + destination feeBps + applicationFeeBps >= 0`, and negative `applicationFeeAmount` cannot exceed source `feeFixed`.
- **Billing**: Application fee markups are credited and subsidies are billed on your monthly invoice.

---

## 3. Account Management & Wallet Linking

### Creating & Managing Accounts

Every user or business on your platform maps to a Due account (`acct_...`):

```http
POST /v1/accounts
Authorization: Bearer dk_...
Content-Type: application/json
```

```json
{
  "type": "individual",
  "name": "Jane Doe",
  "email": "jane@example.com",
  "country": "GB",
  "category": "employed",
  "externalId": "supabase-user-uuid",
  "kycReturnUrl": "https://app.example.com/kyc"
}
```

- `type`: `"individual"` or `"business"`.
- `country`: ISO 3166-1 alpha-2 (used as tax residency for KYC rules).
- `category`: Must come from `GET /v1/account_categories/?accountType=individual|business`.
- `externalId`: Your own user ID (conflicts return `409 err_account_external_id_conflict`).
- Response returns `id`, `status` (`onboarding`, `active`, `deactivated`), `kyc: { status, link }`, `tos: { id, entityName, status, link, documentLinks, acceptedAt, token }`, and `featureFlags`.

Other account endpoints:
- `GET /v1/accounts/` (simple list) and `GET /v1/accounts/paginate?next=...&order=...&limit=...` (recommended for platforms).
- `GET /v1/accounts/{accountId}` (full details + `statusLog`, `kyc`, `tos`, `featureFlags`).
- `POST /v1/accounts/{accountId}` (update `featureFlags` map using `"require" | "prefer" | "discourage" | "forbid"`, e.g. `swift-named`, `named`, `erebor`).

### Wallet Linking (`POST /v1/wallets`)

Before an account can settle virtual account deposits or send/receive crypto on-chain, the wallet address must be linked to the Due account for AML screening:

```http
POST /v1/wallets
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json

{
  "address": "evm:0x1b7b5e051497f526ed41d177Bef603d51320322D"
}
```

- Format prefixes shown in guides: `evm:0x...` or `starknet:0x...` (also check `GET /v1/schemas`).
- Returns `{ "id": "wlt_...", "address": "...", "preferences": { "selectedNetworks": ... } }`.
- Store the returned `wlt_...` ID — it is passed as `destination` when creating Virtual Accounts and as `sender` on crypto-funded transfers.
- List linked wallets with `GET /v1/wallets`; check balances with `GET /v1/wallets/{walletId}/balance`.

### Delegated Users & Employees

- **Delegated Users** (`/v1/delegated_users`): Used with `Due-Delegated-User-Id` header when creating/signing MPC Vaults (`POST /v1/delegated_users` with `{"externalId": "..."}`).
- **Employees** (`/v1/employees`): Invite platform dashboard operators and enroll/confirm TOTP 2FA.

---

## 4. Terms of Service (ToS) Acceptance

Before an account can transact, the user must accept Due's Terms of Service and Privacy Policy. Create the account first to obtain the `tos` object (`tos.status` starts as `"pending"`).

| Option | How it works |
| --- | --- |
| **Option A — Due-Hosted** | Redirect user to `https://app.due.network{tos.link}?redirect=<encoded_return_url>` (or `https://app.sandbox.due.network{tos.link}...` in sandbox). Due displays the PDFs, captures IP, and marks `tos.status = "accepted"`. |
| **Option B — Manual (API)** | Display `tos.documentLinks.tos` and `tos.documentLinks.privacyPolicy` PDFs in your own UI, capture the user's **real client IP address** (from `X-Forwarded-For` / `X-Real-IP`, never your server/LB IP), and call `POST /v1/tos/{tos.token}` with `{"ipAddress": "203.0.113.42"}`. |

- Check current state anytime via `GET /v1/tos/{token}`.
- Acceptance emits the `bp.tos_accepted` webhook containing the full account object.

---

## 5. KYC / KYB & Compliance Lifecycle

Due's compliance system centers on four linked concepts:

1. **Account KYC (`kyc.status`)** — Base identity verification outcome (`pending`, `resubmission_required`, `manual_review`, `passed`, `failed`).
2. **Submission (`ksub_...`)** — A form listing `requirements` (`static`, `conditional`, `oneOf` containing `info`, `documents`, `questionnaires`, `externalChecks`, `agreements`). Moves strictly forward: `open` → `processing` → `completed`. Once non-`open`, it is frozen; corrections always open a **new** submission.
3. **Information Request / RFI (`ir_...`)** — A compliance request with a reason (`kind: "endorsement"` or `"due_diligence"`) pointing to the active `submissionId`. Statuses: `requested` → `on_review` → `approved` | `rejected` | `expired` (only `due_diligence` expires). On resubmission, the same RFI keeps its `id`, returns to `requested`, and attaches a **new** `submissionId`. From the **3rd submission onwards**, review routes to manual review (lowest priority).
4. **Endorsement** — Additional channel-gating approval (e.g., USD, named EUR, GBP, AUD, BRL, AED). Statuses: `requested` → `processing` → `awaiting_approval` → `approved` | `processing_error`.

> **Core UX Rule:** Show a task to your user whenever a `submission` has `status == "open"` and either belongs to an `information_request` with `status == "requested"`, or is a base-KYC submission while `kyc.status` is `pending` or `resubmission_required`.

### Base KYC / KYB Flows

#### Option A: Hosted Sumsub Flow (Simplest for Base KYC)
1. Call `POST /v1/kyc/session` (header `Due-Account-Id: acct_...`, optional `{"force": true}` to regenerate an expired link).
2. Returns `{"link": "https://...", "accessToken": "..."}`. Redirect user to `link` (or mount Sumsub WebSDK with `accessToken` in production; in sandbox, always use `link`).
3. Alternatively, read `kyc.link` from `POST /v1/accounts` / `GET /v1/kyc` and prefix with `https://app.due.network` (or `https://app.sandbox.due.network`).

#### Option B: Direct API Submission Flow (Individual KYC & Business KYB)
1. **Initiate**: `POST /v1/kyc` (with `Due-Account-Id`) → returns an `open` submission with `requirements`.
2. **Submit info**: `POST /v1/kyc/submissions/{submissionId}/info` (personal fields for individual; `companyName`, `registrationNumber`, `registrationDate`, `taxId`, `phone`, `website`, `address` for business).
3. **Upload documents** (max 20 MB; IDs >= 100 KB / 300 DPI in JPG/JPEG/PNG/HEIC, PDF only for official digital IDs or company/PoA docs; use `variant: "FRONT_SIDE" | "BACK_SIDE"` for 2-sided IDs):
   - Request upload token: `POST /v1/kyc/submissions/{submissionId}/documents` with `{"type": "PASSPORT", "issuingCountry": "GB", "filename": "passport.jpg"}` → returns `{"token": "..."}`.
   - Upload raw binary: `POST /v1/kyc/submissions/documents/{token}` with `Content-Type: image/jpeg` (or `application/pdf`) and binary file body.
4. **Answer questionnaires**: `POST /v1/kyc/submissions/{submissionId}/questionnaires` with `{"templateId": "kycQuestionnaireV1", "answers": [{"id": "...", "value": ["..."]}]}` (note: every `value` must be an array of strings; for file attachments like `license_required_file`, upload first with `type: "FILE_ATTACHMENT"` and `variant: "questionnaire_answer.kybQuestionnaireV1.license_required_file"`, then pass the exact filename).
5. **Business KYB child applicants & beneficiaries** (every UBO >= 25% and director):
   - Create child applicant: `POST /v1/kyc/submissions/{submissionId}/applicants` (`{"type": "individual", "roles": ["director"]}`).
   - Link relations: `POST /v1/kyc/submissions/{submissionId}/relations` (`[{"applicantId": "ka_...", "roles": ["ubo", "shareholder"], "shareSize": "50"}]`).
   - Refetch `GET /v1/kyc/submissions/{submissionId}` for any newly added associated-party requirements.
6. **Accept agreements (if present)**: `POST /v1/kyc/submissions/{submissionId}/agreements` (`{"documentSetId": "...", "ipAddress": "..."}`).
7. **Complete**: `POST /v1/kyc/submissions/{submissionId}/complete`.

#### Option C: Sumsub KYC / KYB Sharing
- Call `POST /v1/kyc/sharing/sumsub` *(note: one guide example mentions `/v1/kyc/share/sumsub`, but the OpenAPI spec and main docs use `/v1/kyc/sharing/sumsub`)* with `{"shareToken": "...", "applicantInfo": {...}, "questionnaire": {...}}`.
- Returns `{"status": "completed" | "resubmission_pending", "submissionId": "ksub_..."}`.
- If `resubmission_pending`, fetch `GET /v1/kyc/submissions/{submissionId}` and complete missing items. If `422 err_kyc_sharing_not_possible`, fall back to standard KYC.

### Hosted Link for Endorsements, EDDs & RFIs

Do **not** mix Sumsub links with Due-hosted submission links for endorsements/EDDs/RFIs:
1. Obtain token via `POST /v1/kyc/sessions` (`{"submissionId": "ksub_..."}`) or `POST /v1/information_requests/{informationRequestId}/session`.
2. Direct user to:
   ```text
   https://app.due.network/kyc_submissions/{submissionId}?token={token}
   ```
   *(Token is valid for 7 days; if you get `422 err_kyc_submission_finalized`, the submission is already closed.)*

### KYC/KYB Endorsements Reference

Require `kyc.status == "passed"` first. Request via `POST /v1/kyc/endorsements/{code}` (with `Due-Account-Id`). **Important:** Endorsement creation does **not** send a webhook for its initial `informationRequests[]` / `submission` — persist them directly from the `POST` response! Then listen for `endorsement.status_changed` until `status == "approved"`.

| Code | Unlocks | Key Requirements & Notes |
| --- | --- | --- |
| `usd_pr_bank_v1` | USD VAs (`ach`, `wire`, `swift`), up to 5,000,000 USD | **Individual:** `nationality`, full `address` (incl. ISO 3166-2 `state`), ID (`PASSPORT` / `ID_CARD` / `DRIVERS`). **Business:** company info + 9 doc types (`INCORPORATION_CERT`, `DIRECTORS_REGISTRY`, `CORPORATE_RESOLUTION`, `COMPANY_FISCAL_REG_CERT`, `FATCA` W-8/W-9, `FINANCIAL_STATEMENTS`, `PROOF_OF_ADDRESS`, `SOURCE_OF_FUNDS`, `TAX_ID_NUMBER`) + >=1 UBO & >=1 director (combined share >= 1). |
| `eur_va_named_v1` | **Named** EUR SEPA VAs | Optional (unendorsed EUR VAs use Due's name). Request and wait for `approved` **before** creating the EUR VA. Requires `nationality`, `birthCountry`, `phone`, `email`, `address` (individual) or `email`, `phone`, `website`, `registrationNumber`, `address` (business). |
| `gbp_bank_v1` | GBP Faster Payments VAs | Temporary allowlist of 34 low-risk countries (incl. US, UK, EU/EEA, CA, AU, JP, etc.). First-party pay-ins only; Confirmation of Payee returns user's name. |
| `aud_bank_v1` | AUD NPP VAs | Same 34-country eligibility allowlist. |
| `brl_bank_v1` | BRL PIX pay-ins, VAs, payouts (limit 1,200,000 BRL) | Required for all BRL channels. BR residents need `cpf` (and get named VAs, 1st-party only); businesses need `INCORPORATION_CERT`, `TAX_ID_NUMBER` (exact CNPJ/NIPC), `kybQuestionnaireBrV1`, and UBO individual checks. |
| `aed_bank_v1` | AED local VAs | Check `GET /v1/channels?onlyAvailable=true` first. UAE-resident individuals & UAE mainland companies are ineligible; free-zone entities (`FZE`, `FZCO`, `FZ LLC`, `DIFC`, `ADGM`) need `LICENSE` + `aeBusinessTradeLicenseV1`. |

### Video-Identification EDD (`video_id` / `sumsub_video_id`)
Applies to eligible EEA residents when an RFI/submission contains `externalChecks[].type == "sumsub_video_id"`. Cannot be uploaded via API; generate a check link via `POST /v1/kyc/submissions/{submissionId}/external_checks/{checkId}/link` (valid ~30 days) or use `POST /v1/kyc/sessions`. **Do not** call `/complete` manually — completing the Sumsub video check closes it automatically.

---

## 6. Virtual Accounts

Virtual accounts provide static fiat or crypto deposit details that automatically convert and settle incoming funds to a linked wallet (`wlt_...`) or saved recipient (`rcp_...`).

### Endpoints

| Action | Method & Path | Notes |
| --- | --- | --- |
| **Create** | `POST /v1/virtual_accounts` | Requires `Due-Account-Id` |
| **List all** | `GET /v1/virtual_accounts/list` | Filter by `destination`, `schemaIn`, `currencyIn`, `railOut`, `currencyOut`, `isActive` |
| **Lookup single (query)** | `GET /v1/virtual_accounts` | Requires `destination`, `schemaIn`, `railOut`, `currencyOut` (+ optional `currencyIn`, `reference`) |
| **Get by composite key** | `GET /v1/virtual_accounts/{key}` | `{key}` is the full string `dest/schemaIn/currencyIn/railOut/currencyOut/ref` (not just `reference`) |
| **Update** | `POST /v1/virtual_accounts/{key}` | Update `applicationFeeBps`, `applicationFeeAmount`, `destinationPurposeCode`, `destinationMemo` |
| **Deactivate** | `DELETE /v1/virtual_accounts/{key}` | Emits `virtual_account.updated`; unsupported on some rails (`err_channel_virtual_account_closure_unsupported`) |

### Creating a Virtual Account

```http
POST /v1/virtual_accounts
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json

{
  "destination": "wlt_e1NNNZ9HQyd01M0R",
  "schemaIn": "bank_sepa",
  "currencyIn": "EUR",
  "railOut": "base",
  "currencyOut": "USDC",
  "reference": "user_123_eur_base_usdc"
}
```

- **Asynchronous provisioning**: Some virtual accounts (e.g., **USD**, **AED**, **COP**) provision asynchronously and return `"details": null` initially. Poll `GET /v1/virtual_accounts/{key}` or listen for `virtual_account.updated` to retrieve populated `details` once issued.
- **Deposit rendering (`details` by `schemaIn`)**:
  - `bank_sepa`: `IBAN`, `swiftCode`, `bankName`, `accountType`, `companyName` / `accountName`
  - `bank_us`: `routingNumber`, `accountNumber`, `bankName`, `accountName`
  - `bank_uk`: `sortCode`, `accountNumber`, `bankName`, `companyName` / `accountName`
  - `bank_mexico`: `clabe`, `beneficiaryName`, `bankName`
  - `evm` / `tron` / `starknet`: `address`
- **Micro-deposits check**: Query `GET /v1/transactions?virtualAccountId={va_id}` using the VA's `id` (`va_...`), **not** its composite `key`.

---

## 7. Moving Money: Transfers, Recipients, Quotes, FX & QR Payments

### Discovery & Reference Endpoints
- `GET /v1/channels?onlyAvailable=true` — Authoritative list of `deposit`, `static_deposit`, and `withdrawal` channels, fees (`feeBps`, `feeFixed`), limits (`limitMin`, `limitMax`), `endorsementsRequired`, `purposeCodes`, `memoConfig`, and `schemas`.
- `GET /v1/schemas` — Field-level validation definitions (`required`, `requiredIf`, `excludedUnless`, `oneOf`).
- `GET /v1/financial_institutions/{country2}/{schema}` — Bank/e-wallet/mobile-money IDs required for `bank_africa`, `momo_africa`, `bank_colombia`, `bank_bo`, `ewallet_*`. (Note: for mobile wallets except `ewallet_wechatpay` and `ewallet_alipay`, `phoneNumber` must match the institution's `country2`.)
- `GET /v1/countries`, `GET /v1/countries/subdivisions/{country}`, `GET /v1/currencies`, `GET /v1/networks`, `GET /v1/tokens`.

### Recipients (`rcp_...`)
Required for outbound transfers (`POST /v1/transfers`):
- `POST /v1/recipients` with `{"name": "...", "isExternal": true|false, "details": {"schema": "...", ...}}` (cannot be modified after creation — delete and recreate; recipients with pending payments cannot be deleted).
- `GET /v1/recipients?withDeleted=true`, `GET /v1/recipients/{id}`, `DELETE /v1/recipients/{id}`.

### Estimates & Quotes
- **Indicative Estimate**: `POST /v1/transfers/estimate` — Accepts optional `channelType` (`deposit` | `static_deposit` | `withdrawal`) on each leg. Does not return a quote token.
- **Executable Quote**: `POST /v1/transfers/quote` — Always prices `deposit` → `withdrawal`. Specify `amount` on **either** `source` or `destination` (not both; `0` on the other). Returns a signed `token` valid for **2 minutes**, `fxRate` (markup included), `fxMarkup` (bps), and `expiresAt`.

### Standard Transfer Lifecycle
1. `POST /v1/transfers` (`Due-Account-Id` required):
   - Body: `{"quote": "<token>", "recipient": "rcp_...", "sender": "wlt_..." (for crypto), "memo": "...", "purposeCode": "...", "externalId": "<unique_ref>"}`.
   - Always pass a unique `externalId` per account for idempotency; on `409 err_transfer_external_id_exists`, look up via `GET /v1/transfers?externalId=...`.
   - Transfer starts in `awaiting_funds` (valid for **2 hours** for cross-currency, **7 days** for same-currency).
2. **Funding the Transfer**:
   - **Fiat-funded**: Send exact `source.amount` to `transferInstructions.details` with `transferInstructions.memo` (critical for matching; excess < 0.01 tolerated). For `bob_local`, send user to `transferInstructions.url`.
   - **Crypto-funded (Off-ramp or Swap)** — two options:
     - *Option A (Signed Transfer Intent)*: `POST /v1/transfers/{id}/transfer_intent` → sign every item in `signables[]` (e.g., EIP-712 `Permit` + `PayoutIntent`) → submit via `POST /v1/transfer_intents/submit`.
     - *Option B (Funding Address, EVM + Solana USDC/EURC)*: `POST /v1/transfers/{id}/funding_address` → send exact `source.amount` in a **single** transaction from the registered `sender` wallet before `expiresAt`.
3. **Transfer Status Progression**:
   - `awaiting_funds` → `funds_received` → `approved` (or `manual_review` → `action_required` / `refund_submitted`) → `payment_submitted` → **`payment_processed`** (terminal).
   - Other terminal statuses: `refund_processed`, `failed`, `canceled`, `expired` (**note:** no webhook is emitted on `expired` — poll `GET /v1/transfers/{id}`).

### QR Code Payments (BRL)
Pass the QR code string directly as `recipient` in `POST /v1/transfers` (no `POST /v1/recipients`).
- **QR has encoded amount**: Pass inline `quote: {"kind": "instant", "source": {"rail": "...", "currency": "..."}, "destination": {}}` (omit amounts and destination rail/currency).
- **QR has no amount**: Provide `source.amount` or `destination.amount` in the inline quote, or pass a matching quote token.

### Public FX Engine (`/fx`, No Auth)
- `GET /fx/markets` — All pairs with live ask rates (`markupBps` included; direct rates against `USD`, `EUR`, `USDC`, `USDT`, `EURC`, auto cross-rates for other pairs).
- `GET /fx/markets/{base}/{quote}` — Live ask rate for a pair (reverse pair gives bid rate).
- `GET /fx/markets/{base}/{quote}/history?interval=15` — Historical rates (`1`, `5`, `15`, `60`, `1440` min).
- `POST /fx/quote` — Firm executable FX quote (30-second validity) from `currencyIn`, `currencyOut`, and one of `amountIn` / `amountOut`.

---

## 8. Webhooks & Ed25519 Signature Verification

### Registration & Delivery Rules
- **Manage endpoints**: `GET /v1/webhook_endpoints/events`, `POST /v1/webhook_endpoints`, `GET /v1/webhook_endpoints`, `POST /v1/webhook_endpoints/{webhookId}`, `DELETE /v1/webhook_endpoints/{webhookId}`.
- **Requirements**: Public `https://` URL (no private/loopback/reserved IPs, no embedded credentials), no `3xx` redirects, respond `2xx` within **5 seconds**.
- **Limits**: Up to **10** active endpoints; **64** pending deliveries per endpoint. Platforms receive events for all sub-accounts on platform endpoints. Non-platform business accounts must pass KYC first (`err_account_not_verified_business`).
- **No automatic retries**: Due sends each event once. On failures (`Timeout`, `Redirect not followed`, `HTTP Error`, `Address not allowed`, `Invalid URL`, `Connection error`, `webhook endpoint queue full`), inspect `GET /v1/webhook_endpoints/{webhookId}/events/` and retry manually via `POST /v1/webhook_endpoints/{webhookId}/events/{eventId}/retry`.
- **No static source IPs**: Due does not publish source IPs — authenticate strictly via Ed25519 signatures.

### Webhook Envelope & Event Catalog

Every delivery has the envelope:

```json
{
  "id": "whe_...",
  "type": "transfer.status_changed",
  "data": {},
  "occurredAt": "2026-11-19T10:00:00Z",
  "attemptedAt": "2026-11-19T10:00:01Z"
}
```

| Event `type` | `data` Payload | Trigger |
| --- | --- | --- |
| `bp.kyc.status_changed` | Account object (`id`, `status`, `kyc.status`, `kyc.link`, `tos`) | Account `kyc.status` changes |
| `bp.tos_accepted` | Account object including `tos` | Terms of Service accepted |
| `transfers.kyc.submission.status_changed` | Submission object (`id`, `ownerId`, `status`, `requirements`, ...) | Submission moves (`open`, `processing`, `completed`) |
| `information_request.updated` | Information request object (includes `submission`) | RFI created/updated (`requested`, `on_review`, `approved`, `rejected`, `expired`) |
| `endorsement.status_changed` | `{ "endorsement": { "ownerId", "code", "status" } }` | Endorsement changes (`requested`, `processing`, `processing_error`, `awaiting_approval`, `approved`) |
| `virtual_account.updated` | Virtual account object | VA details issued (async) or VA deactivated |
| `transfer.status_changed` | Transfer object (`id`, `ownerId`, `externalId`, `status`, ...) | Transfer status changes (except `expired`) |
| `transaction.confirmed` | Transaction object | Transaction confirmed on-chain/rail |

*(Deprecated: `transfers.kyc.submission.created` → use `transfers.kyc.submission.status_changed`; `transfers.kyc.sumsub.status_changed` → use `bp.kyc.status_changed`.)*

**Idempotency & ordering**: Store and deduplicate by envelope `id` (preserved across retries). Submissions only move forward (`open` → `processing` → `completed`); for other entities, ignore events older than the last applied `occurredAt` (or re-fetch the resource via `GET`).

### Ed25519 Signature Verification (Python)

When creating a webhook endpoint, store the returned `publicKey` (PEM format). Every request includes `X-Webhook-Signature` containing the **hex-encoded** Ed25519 signature over the **exact raw request body bytes**:

```python
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key


def verify_due_webhook(raw_body: bytes, signature_hex: str, public_key_pem: str) -> bool:
    """Verify Due's Ed25519 X-Webhook-Signature against the exact raw request body."""
    try:
        key = load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            return False
        signature = bytes.fromhex(signature_hex.strip())
        key.verify(signature, raw_body)
        return True
    except Exception:
        return False
```

> Never parse/re-serialize JSON before verifying `raw_body`. Track processed `id` + `occurredAt` to reject replays.

---

## 9. Due Wallets (MPC Vaults) & Alternative Wallets

### Due MPC Vaults (`/v1/vaults`)
Powered by DFNS MPC (non-custodial; Due never holds signing material). Use `Due-Delegated-User-Id` if acting for a delegated user.

1. **Create First Credential (Pattern 1 — Direct JSON Signing)**:
   - `POST /v1/vaults/credentials/init` (`{"kind": "Key", "name": "Primary key"}`) → returns `challenge` + `clientDataHash`.
   - Build compact JSON `{"clientDataHash":"...","publicKey":"-----BEGIN PUBLIC KEY-----\n..."}`, sign SHA-256 with EC `secp256r1` (`prime256v1`) private key, **hex-encode** signature.
   - `POST /v1/vaults/credentials` (`kind`, `signature`, `publicKey`, `challenge`) → first credential is auto-approved (`approveUntil: null`).
2. **Pattern 2 — Challenge-Response Flow** (used for all other vault operations):
   - `POST` payload → receives HTTP `403` with `code: "ACTION_SIGNATURE_REQUIRED"`, `challengeIdentifier`, and base64url `clientData`.
   - Decode `clientData` (base64url → raw bytes), sign with ECDSA SHA-256 (do **not** pre-hash), **base64url-encode without `=` padding**.
   - Retry same `POST` with `payload` + `signature: { challengeIdentifier, firstFactor: { kind: "Key", credentialAssertion: { credId, clientData, signature } } }`.
   - Applies to: `POST /v1/vaults` (`{}` → returns `id: "key_..."` + `address`), `POST /v1/vaults/sign` (`{"keyId", "hash"}`), `POST /v1/vaults/credentials/approve`, `POST /v1/vaults/credentials/deactivate`.
3. **Link to Account**: Register the created vault `address` with `POST /v1/wallets` (`Due-Account-Id`).

### Alternative Wallets (Privy & Kernel v3 Smart Accounts)
- **Privy**: Sign each `signable` from `POST /v1/transfers/{id}/transfer_intent` (`Permit` and `PayoutIntent`) via Privy's `POST https://api.privy.io/v1/wallets/{wallet_id}/rpc` (`method: "eth_signTypedData_v4"`), attach `signature` to each signable, and submit to `POST /v1/transfer_intents/submit`.
- **Kernel v3 (ZeroDev / EIP-7702)**: Because smart contract accounts use ERC-1271 `isValidSignature`, sign `Kernel(bytes32 hash)` under domain `{ name: "Kernel", version: "0.3.3", chainId, verifyingContract: kernelAccountAddress }` using `signable.hash` directly (no double-hashing), and prepend 1-byte validation mode (`0x00` for sudo/root ECDSA) → 66-byte signature.

---

## 10. Sandbox Testing & Simulation

Sandbox (`https://api.sandbox.due.network`, dashboard `https://app.sandbox.due.network`) replaces Sumsub and external banking rails with simulation tools (never use `/dev/*` in production):

| Action | Endpoint / Tool | Notes |
| --- | --- | --- |
| **Approve KYC/KYB** | `POST /dev/sumsub/applicants/{accountId}/approve` or `https://dev.sandbox.due.network/commands/sumsub/approve-applicant` | Emits `bp.kyc.status_changed` (`passed`). |
| **Reject / Resubmit KYC** | `POST /dev/sumsub/applicants/{accountId}/applicantReviewed/RED` | Body `{"review":{"reviewStatus":"completed","reviewResult":{"reviewAnswer":"RED","reviewRejectType":"FINAL"}}}` (`FINAL` → `failed`, `RETRY` → `resubmission_required`). Start a KYC session first. |
| **Simulate Fiat Pay-In** | `POST /dev/payin` | Body: `currency`, `rail`, `amount`, `reference`, `sender`, `recipient` (match VA `details` or `transferInstructions.details` + `memo`; for `bob_local` pass `externalLink`). HTTP `200` means sent, not matched — check webhook/GET. |
| **Mint Test Crypto** | `https://dev.sandbox.due.network/commands/crypto/mint-token` | Mint test USDC to your **sender** wallet (never public faucets, never directly to funding address). Discover sandbox chain IDs via `GET /v1/networks`. |

*(Note: There is currently no sandbox tool to simulate `failed` or refund transfer states.)*

---

## 11. Complete API Reference Index (All 88 Endpoints)

`Due-Account-Id` column: **Req** = required for platform sub-account calls; **Opt** = optional filter; **—** = platform/public/resource-scoped.

### Accounts API (16)

| Method | Path | `Due-Account-Id` | Purpose |
| --- | --- | --- | --- |
| `POST` | `/v1/accounts` | — | Create individual or business account |
| `GET` | `/v1/accounts/` | — | List accounts |
| `GET` | `/v1/accounts/paginate` | — | Cursor-paginate accounts (`next`, `order`, `limit`) |
| `GET` | `/v1/accounts/{accountId}` | — | Get account details (`kyc`, `tos`, `featureFlags`) |
| `POST` | `/v1/accounts/{accountId}` | — | Update account settings / `featureFlags` |
| `GET` | `/v1/account_categories/` | — | List allowed `category` values by `accountType` |
| `GET` | `/v1/wallets` | Req | List wallets linked to an account |
| `POST` | `/v1/wallets` | Req | Link an external or Due wallet address to an account |
| `GET` | `/v1/delegated_users` | — | List delegated users |
| `POST` | `/v1/delegated_users` | — | Create delegated user (`externalId`) |
| `GET` | `/v1/delegated_users/{id}` | — | Get delegated user by ID |
| `GET` | `/v1/employees` | — | List platform employees |
| `POST` | `/v1/employees` | — | Invite platform employee |
| `GET` | `/v1/employees/{id}` | — | Get platform employee by ID |
| `POST` | `/v1/employees/totp` | — | Start TOTP 2FA enrollment |
| `POST` | `/v1/employees/totp/confirm` | — | Confirm TOTP 2FA enrollment |

### Transfers, Compliance & Virtual Accounts API (53)

| Area | Method | Path | `Due-Account-Id` | Purpose |
| --- | --- | --- | --- | --- |
| **Channels** | `GET` | `/v1/channels` | Opt | List channels (`onlyAvailable=true`) |
| **Institutions** | `GET` | `/v1/financial_institutions/{country2}/{schema}` | Req | List banks/providers by country & schema |
| **Institutions** | `GET` | `/v1/financial_institutions/{id}` | Req | Get financial institution by ID |
| **KYC** | `POST` | `/v1/kyc` | Req | Initiate standard KYC/KYB submission |
| **KYC** | `GET` | `/v1/kyc` | Req | Get standard KYC/KYB status & link |
| **KYC** | `POST` | `/v1/kyc/session` | Req | Create Sumsub hosted KYC link + SDK token |
| **KYC** | `POST` | `/v1/kyc/sessions` | Req | Create Due-hosted submission token (`submissionId`) |
| **KYC** | `GET` | `/v1/kyc_sessions/{sessionToken}` | — | Get submission by session token |
| **KYC** | `GET` | `/v1/kyc/submissions` | Req | List open KYC submissions |
| **KYC** | `GET` | `/v1/kyc/submissions/{submissionId}` | Req | Get submission & `requirements` |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/info` | Req | Submit applicant / company info |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/documents` | Req | Request document upload token |
| **KYC** | `POST` | `/v1/kyc/submissions/documents/{token}` | Req | Upload raw binary document |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/questionnaires` | Req | Submit questionnaire answers |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/agreements` | Req | Accept submission agreement (`documentSetId`) |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/applicants` | Req | Create KYB child applicant |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/relations` | Req | Link KYB beneficiaries & `shareSize` |
| **KYC** | `GET` | `/v1/kyc/submissions/{submissionId}/beneficiaries` | Req | List submission beneficial owners |
| **KYC** | `POST` | `/v1/kyc/submissions/{submissionId}/complete` | Req | Complete & submit for review |
| **KYC** | `POST` | `/v1/kyc/sharing/sumsub` | Req | Share existing Sumsub KYC/KYB applicant |
| **KYC** | `POST` | `/v1/kyc/update_profile` | Req | Update KYC profile (`externalUserId`, `metadata`) |
| **Endorsements** | `POST` | `/v1/kyc/endorsements/{code}` | Req | Request endorsement (`usd_pr_bank_v1`, `eur_va_named_v1`, etc.) |
| **Endorsements** | `GET` | `/v1/kyc/endorsements/{code}` | Req | Get endorsement status & linked RFIs |
| **Endorsements** | `GET` | `/v1/kyc/endorsements` | Req | List account endorsements |
| **ToS** | `GET` | `/v1/tos/{token}` | — | Get ToS status & PDF links |
| **ToS** | `POST` | `/v1/tos/{token}` | — | Manually accept ToS (`ipAddress`) |
| **Recipients** | `GET` | `/v1/recipients` | Req | List recipients (`withDeleted`, pagination) |
| **Recipients** | `POST` | `/v1/recipients` | Req | Create recipient (`name`, `details`, `isExternal`) |
| **Recipients** | `GET` | `/v1/recipients/{id}` | Req | Get recipient details |
| **Recipients** | `DELETE` | `/v1/recipients/{id}` | Req | Delete recipient |
| **Token Tx** | `GET` | `/v1/token_transfers/{address}` | — | List on-chain token transfers for address |
| **Token Tx** | `GET` | `/v1/token_transfers/{address}/{id}` | — | Get on-chain token transfer by ID |
| **Intents** | `POST` | `/v1/transfer_intents` | Req | Create standalone crypto transfer intent |
| **Intents** | `GET` | `/v1/transfer_intents/{id}` | Req | Get transfer intent by ID |
| **Intents** | `POST` | `/v1/transfer_intents/submit` | Req | Submit signed transfer intent |
| **Transfers** | `POST` | `/v1/transfers/estimate` | Req | Estimate transfer cost (no quote token) |
| **Transfers** | `POST` | `/v1/transfers/quote` | Req | Create executable 2-min quote token |
| **Transfers** | `GET` | `/v1/transfers` | Opt | List transfers (filter by `status`, `accountId`, `externalId`) |
| **Transfers** | `POST` | `/v1/transfers` | Req | Create transfer (`quote`, `recipient`, `externalId`) |
| **Transfers** | `GET` | `/v1/transfers/{id}` | Opt | Get transfer details |
| **Transfers** | `POST` | `/v1/transfers/{id}/transfer_intent` | Req | Create transfer intent for transfer |
| **Transfers** | `POST` | `/v1/transfers/{id}/funding_address` | Req | Create one-time crypto funding address |
| **RFIs** | `GET` | `/v1/information_requests` | Opt | List compliance information requests |
| **RFIs** | `GET` | `/v1/information_requests/{id}` | Opt | Get information request & linked submission |
| **RFIs** | `GET` | `/v1/transfers/{id}/information_requests` | Opt | List RFIs raised on a transfer |
| **Transactions** | `GET` | `/v1/transactions` | Opt | List transactions (`virtualAccountId`, `address`) |
| **Virtual Accts** | `POST` | `/v1/virtual_accounts` | Req | Create virtual account |
| **Virtual Accts** | `GET` | `/v1/virtual_accounts/{key}` | Req | Get virtual account by composite `key` |
| **Virtual Accts** | `POST` | `/v1/virtual_accounts/{key}` | Req | Update VA fees / default purpose & memo |
| **Virtual Accts** | `GET` | `/v1/virtual_accounts` | Req | Query single VA (`destination`, `schemaIn`, `railOut`, `currencyOut`) |
| **Virtual Accts** | `GET` | `/v1/virtual_accounts/list` | Req | List virtual accounts (optional filters) |
| **Usage** | `GET` | `/v1/usage` | Req | Retrieve account usage metrics |
| **Wallets** | `GET` | `/v1/wallets/{walletId}/balance` | Req | Get balances for a linked wallet |

*(Plus documented non-OpenAPI utility routes mentioned in guides: `DELETE /v1/virtual_accounts/{key}`, `POST /v1/information_requests/{id}/session`, `POST /v1/kyc/submissions/{id}/external_checks/{checkId}/link`, `POST /v1/kyc/refresh_token`, `GET /v1/kyc/applicants/{applicantId}/submissions`, `GET/POST/DELETE /v1/kyc/employees`, `GET /v1/countries`, `GET /v1/countries/subdivisions/{country}`, `GET /v1/currencies`, `GET /v1/schemas`, `GET /v1/networks`, `GET /v1/tokens`, `GET/POST/DELETE /v1/api_keys`, `GET/POST /v1/feature_flags`, `GET /v1/webhook_events`.)*

### Vaults API (7)

| Method | Path | Header | Purpose |
| --- | --- | --- | --- |
| `POST` | `/v1/vaults/credentials/init` | `Due-Delegated-User-Id` (opt) | Init first passkey/key credential challenge |
| `POST` | `/v1/vaults/credentials` | `Due-Delegated-User-Id` (opt) | Create credential with signed challenge |
| `GET` | `/v1/vaults/credentials` | `Due-Delegated-User-Id` (opt) | List vault credentials |
| `POST` | `/v1/vaults/credentials/approve` | `Due-Delegated-User-Id` (opt) | Approve additional credential (Pattern 2) |
| `POST` | `/v1/vaults/credentials/deactivate` | `Due-Delegated-User-Id` (opt) | Deactivate credential (Pattern 2) |
| `POST` | `/v1/vaults/sign` | `Due-Delegated-User-Id` (opt) | Sign arbitrary message/hash (Pattern 2) |
| `POST` | `/v1/vaults` | `Due-Delegated-User-Id` (opt) | Create new MPC vault wallet (Pattern 2) |

### FX API (4 — Base `/fx`, No Auth)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/fx/markets` | List all available FX markets & ask rates |
| `GET` | `/fx/markets/{base}/{quote}` | Get live ask rate for a currency pair |
| `GET` | `/fx/markets/{base}/{quote}/history` | Get historical rates (`interval` in minutes) |
| `POST` | `/fx/quote` | Create 30-second executable FX quote |

### Webhooks API (7)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/v1/webhook_endpoints/events` | List subscribable event names |
| `GET` | `/v1/webhook_endpoints` | List registered webhook endpoints |
| `POST` | `/v1/webhook_endpoints` | Create webhook endpoint (`url`, `events`, `description`) |
| `POST` | `/v1/webhook_endpoints/{webhookId}` | Update webhook endpoint (`url`, `events`, `enabled`, `description`) |
| `DELETE` | `/v1/webhook_endpoints/{webhookId}` | Delete webhook endpoint |
| `GET` | `/v1/webhook_endpoints/{webhookId}/events/` | List delivery attempts & failures for endpoint |
| `POST` | `/v1/webhook_endpoints/{webhookId}/events/{eventId}/retry` | Manually retry a failed delivery |

### Sandbox API (1)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/dev/payin` | Simulate an incoming fiat pay-in (sandbox only) |

---

## 12. F&L Backend Integration Blueprint (FastAPI + Supabase)

For F&L's **receive-only** flow (Supabase Auth/Postgres + Python FastAPI `backend/` + Base self-custody sweeps), map Due onto your backend as follows:

1. **Onboarding (`POST /api/kyc/start`)**
   - Verify Supabase JWT → look up user in `user_profiles`.
   - If user has no Due account ID yet, call `POST /v1/accounts` with `type: "individual"` (or `"business"`), `country`, `category` (from `GET /v1/account_categories/`), and `externalId: <supabase_user_id>`. Store `due_account_id` in Supabase.
   - Surface **ToS acceptance** (`tos.link` hosted or `POST /v1/tos/{token}` with real client IP) and **Base KYC** (`POST /v1/kyc/session` → `link` with `Due-Account-Id`).
2. **KYC Approval & Endorsements**
   - Receive `bp.kyc.status_changed` → update `user_profiles.kyc_status` (`passed` → `approved`, `failed` → `rejected`, `manual_review` / `pending` → `under_review`, `resubmission_required` → `incomplete`).
   - Check `GET /v1/channels?onlyAvailable=true` (`Due-Account-Id`) and request required endorsements:
     - **USD VA (`ach` / `wire` / `swift`)**: `POST /v1/kyc/endorsements/usd_pr_bank_v1` (store any returned `submission` immediately; complete via API or hosted link `POST /v1/kyc/sessions`).
     - **Named EUR VA (`sepa`)**: `POST /v1/kyc/endorsements/eur_va_named_v1` (optional — wait for `approved` before creating EUR VA if named IBANs are desired).
3. **Provisioning Virtual Accounts (`POST /api/accounts/provision`)**
   - Validate user's Base address (`^0x[a-fA-F0-9]{40}$`), persist `user_profiles.deposit_destination`.
   - Link wallet to Due account: `POST /v1/wallets` with `{"address": f"evm:{deposit_destination}"}` → store `due_wallet_id` (`wlt_...`).
   - Create **EUR SEPA → Base** VA and **USD (`bank_us`) → Base** VA via `POST /v1/virtual_accounts` using `destination: wlt_...`, `railOut: "base"`, `currencyOut: "USDC"` (confirm exact enabled `currencyOut` via `GET /v1/channels`).
   - Remember **USD VAs provision asynchronously** (`details: null` initially) — mirror `virtual_account.updated` webhooks (or poll `GET /v1/virtual_accounts/{key}`) into `money_accounts`.
4. **Webhooks (`POST /api/webhooks/due`)**
   - Register platform webhook once via `POST /v1/webhook_endpoints` and store `publicKey` (Ed25519 PEM).
   - Verify `X-Webhook-Signature` over exact raw request bytes (`cryptography` Ed25519), deduplicate on envelope `id` in `webhook_events`, return `200` within 5 seconds, and handle:
     - `bp.kyc.status_changed`, `bp.tos_accepted`, `endorsement.status_changed`, `information_request.updated`, `transfers.kyc.submission.status_changed`
     - `virtual_account.updated` → upsert `money_accounts`
     - `transfer.status_changed` / `transaction.confirmed` → upsert `transactions` (categorized `external_sweep` for swept deposits)
5. **Sandbox E2E Test**
   - `POST /v1/accounts` → `POST /dev/sumsub/applicants/{dueAccountId}/approve` → `POST /v1/tos/{token}` → `POST /v1/wallets` → `POST /v1/virtual_accounts` → `POST /dev/payin` → verify Ed25519 webhook delivery into Supabase!
