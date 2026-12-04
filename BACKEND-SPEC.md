# F&L Backend Design Specification (FastAPI + Supabase + Due Network)

> **Status:** Draft for review (no backend code written yet)  
> **Scope:** Python (FastAPI) backend API in `backend/` paired with Supabase (Auth + Postgres) and Due Network (`/v1` & `/fx`) for end-to-end KYC/KYB onboarding, virtual accounts, MPC vault & external wallets, and inbound/outbound transactions.

---

## Table of Contents

1. [Architecture & Design Decisions Summary](#1-architecture--design-decisions-summary)
2. [End-to-End Lifecycle & Sequence Flows](#2-end-to-end-lifecycle--sequence-flows)
3. [Complete FastAPI Backend Endpoint Contract](#3-complete-fastapi-backend-endpoint-contract)
4. [Supabase Database Schema & Migration Design](#4-supabase-database-schema--migration-design)
5. [Security, Limits, Error Handling & Idempotency](#5-security-limits-error-handling--idempotency)
6. [Proposed `backend/` Module Layout & Implementation Phases](#6-proposed-backend-module-layout--implementation-phases)

---

## 1. Architecture & Design Decisions Summary

```text
┌──────────────────────┐       HTTPS + Supabase JWT       ┌──────────────────────────────┐
│  React SPA           │ ───────────────────────────────▶ │  FastAPI Backend (backend/)  │
│  (frontend/)         │ ◀─────────────────────────────── │  • Verifies Supabase JWT     │
│  • Supabase Auth     │                                  │  • Enforces limits & scoping │
│  • Hosted links      │                                  │  • Signs MPC Vault intents   │
└──────────────────────┘                                  │  • Receives Due webhooks     │
          │                                               └───────┬──────────────┬───────┘
          │ Auth (email/password)                                 │              │
          ▼                                    Service-role DB    │              │ HTTPS + dk_ Key
┌──────────────────────┐                       & JWT lookup       │              │ + Due-Account-Id
│  Supabase            │ ◀────────────────────────────────────────┘              ▼
│  • Auth              │                                  ┌──────────────────────────────┐
│  • Postgres + RLS    │                                  │  Due Network API             │
└──────────────────────┘                                  │  • /v1 (Accounts, KYC, VAs,  │
                                                          │    Wallets, Transfers, Vault)│
                                                          │  • /fx (Public FX rates)     │
                                                          └──────────────────────────────┘
```

### Agreed Design Decisions

| # | Area | Decision |
| --- | --- | --- |
| 1 | **Backend Stack** | Python 3.12+ with **FastAPI** inside `backend/`, keeping **Supabase** strictly for Auth and Postgres storage. |
| 2 | **Customer Types** | Support both **Individual (KYC)** and **Business (KYB)** from day one; user chooses `individual` / `business`, `country`, and `category` before verification. |
| 3 | **KYC/KYB & ToS UX** | **Fully hosted flows** — Due-hosted ToS acceptance page, Sumsub hosted KYC/KYB link (`POST /v1/kyc/session`), and Due-hosted submission links (`POST /v1/kyc/sessions`) for endorsements, EDDs, and RFIs. |
| 4 | **Transactions Scope** | **Receive + Send** — Virtual accounts to collect fiat deposits into Base stablecoins, plus outbound transfers/payouts (fiat bank accounts & crypto wallets) via Recipients, live Quotes, and Transfers. |
| 5 | **Wallet Architecture** | **Dual model** — Auto-provision a **Due MPC Vault** (`POST /v1/vaults` + `POST /v1/wallets`) for in-app balance and 1-click Send, **and** allow linking an **external `0x` Base wallet** (`POST /v1/wallets`) for self-custody VA sweeps or external-funded transfers (`funding_address`). |
| 6 | **Virtual Account Rails** | Target **USD (`ach` / `wire` / `swift` via `usd_pr_bank_v1`)** and **Named EUR (`sepa` via `eur_va_named_v1`)** settling to Base `USDC`/`EURC`, designed generically so GBP, AUD, AED, BRL, MXN, etc. require zero API schema changes. |
| 7 | **Fees & Markup** | **Pass-through Due fees (0 markup)** initially, driven by configurable `DEFAULT_APP_FEE_BPS=0` and `DEFAULT_APP_FEE_AMOUNT=0` env vars. |
| 8 | **Vault Signing Keys** | **Server-managed platform EC P-256 signing key** stored in backend secrets; backend verifies the caller's Supabase JWT and signs Due MPC Vault challenges (`POST /v1/vaults` and `POST /v1/vaults/sign`). |
| 9 | **Send Safeguards** | Require valid **Supabase JWT** + **idempotency key (`externalId`)** + configurable **per-transfer (`MAX_TRANSFER_USD`)** and **24h rolling daily (`DAILY_TRANSFER_LIMIT_USD`)** caps. |

### Environment Variables (`backend/.env`)

| Variable | Required | Example / Default | Purpose |
| --- | --- | --- | --- |
| `APP_ENV` | Yes | `development` / `production` | Controls logging & sandbox safety checks |
| `ALLOWED_ORIGINS` | Yes | `http://localhost:5173,http://localhost:4173` | CORS allowlist for the frontend SPA |
| `SUPABASE_URL` | Yes | `https://nkpoijxwcowyrzcmvwjw.supabase.co` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | `sb_secret_...` | Service-role key for Auth verification & Postgres writes |
| `DUE_API_URL` | Yes | `https://api.sandbox.due.network` | Due API base (`https://api.due.network` in prod) |
| `DUE_APP_URL` | Yes | `https://app.sandbox.due.network` | Due hosted UI base (`https://app.due.network` in prod) |
| `DUE_API_KEY` | Yes | `dk_...` | Platform API key |
| `DUE_VAULT_CREDENTIAL_ID` | Yes* | `passkey_...` | Registered platform EC P-256 credential ID (*for MPC vaults) |
| `DUE_VAULT_PRIVATE_KEY_PEM` | Yes* | `-----BEGIN PRIVATE KEY-----...` | Platform EC P-256 private key for Pattern 2 vault signing |
| `DUE_WEBHOOK_PUBLIC_KEY_PEM` | Opt | `-----BEGIN PUBLIC KEY-----...` | Ed25519 PEM key (auto-persisted to `provider_config` on registration) |
| `DUE_WEBHOOK_PUBLIC_URL` | Opt | `https://api.yourdomain.com/api/webhooks/due` | Public HTTPS URL for auto-registering the webhook endpoint |
| `DEFAULT_APP_FEE_BPS` | No | `0` | Default platform fee markup in bps on quotes & VAs |
| `DEFAULT_APP_FEE_AMOUNT` | No | `0` | Default fixed platform fee on quotes & VAs |
| `MAX_TRANSFER_USD` | No | `10000` | Max USD-equivalent amount per outbound transfer (`0` = disabled) |
| `DAILY_TRANSFER_LIMIT_USD` | No | `25000` | Rolling 24h outbound transfer cap per user (`0` = disabled) |
| `ENABLE_SANDBOX_TOOLS` | No | `false` | Enables `/api/dev/*` routes **only** when `DUE_API_URL` is sandbox |

---

## 2. End-to-End Lifecycle & Sequence Flows

> **Important Due Sequencing Rule:** In Due, creating the customer account record (`POST /v1/accounts`) happens **first** under the hood so Due can generate the ToS link and KYC/KYB verification link. Only after `kyc_status == "approved"` and `tos_status == "accepted"` can wallets, endorsements, virtual accounts, and transfers be executed.

### Flow A — Onboarding (Account Creation, ToS & Base KYC/KYB)

```mermaid
sequenceDiagram
    actor User
    participant FE as "React Frontend"
    participant API as "FastAPI Backend"
    participant DB as "Supabase Postgres"
    participant Due as "Due API + Hosted UI"

    User->>FE: "Choose individual/business, country, category"
    FE->>API: "POST /api/onboarding/account (Supabase JWT)"
    API->>DB: "Check user_profiles for existing due_account_id"
    alt "No due_account_id yet"
        API->>Due: "POST /v1/accounts (externalId=user.id)"
        Due-->>API: "acct_..., tos {status, link, token}, kyc {status, link}"
        API->>DB: "Save due_account_id, account_type, country, category, tos_*"
    end
    API->>Due: "POST /v1/kyc/session (Due-Account-Id)"
    Due-->>API: "{ link: Sumsub/Sandbox URL }"
    API-->>FE: "{ tos_status, tos_url, kyc_status, kyc_url }"

    User->>FE: "Click Accept Terms"
    FE->>Due: "Open tos_url -> User accepts"
    Due-->>API: "POST /api/webhooks/due (bp.tos_accepted)"
    API->>DB: "Set tos_status = accepted, tos_accepted_at"

    User->>FE: "Click Verify Identity"
    FE->>Due: "Open kyc_url -> Complete KYC/KYB"
    Due-->>API: "POST /api/webhooks/due (bp.kyc.status_changed)"
    API->>DB: "Update user_profiles.kyc_status"
```

### Flow B — Endorsements & Compliance Tasks (RFIs / Video-ID EDD)

```mermaid
sequenceDiagram
    actor User
    participant FE as "React Frontend"
    participant API as "FastAPI Backend"
    participant DB as "Supabase Postgres"
    participant Due as "Due API"

    FE->>API: "POST /api/compliance/endorsements/usd_pr_bank_v1"
    API->>Due: "POST /v1/kyc/endorsements/usd_pr_bank_v1 (Due-Account-Id)"
    Due-->>API: "{ status, submission, informationRequests[] }"
    Note over API,DB: "Due sends NO webhook on endorsement creation!"
    API->>DB: "Upsert endorsements, information_requests, compliance_submissions"
    API-->>FE: "{ endorsement, open_tasks[] }"

    opt "User has an open submission task"
        User->>FE: "Click Complete requirement"
        FE->>API: "POST /api/compliance/submissions/{id}/link"
        API->>Due: "POST /v1/kyc/sessions { submissionId }"
        Due-->>API: "{ token }"
        API-->>FE: "{ url: DUE_APP_URL/kyc_submissions/{id}?token={token} }"
        User->>Due: "Complete hosted form (or Sumsub video_id)"
    end

    Due-->>API: "POST /api/webhooks/due (information_request.updated)"
    API->>DB: "Sync RFI & submission status"
    Due-->>API: "POST /api/webhooks/due (endorsement.status_changed: approved)"
    API->>DB: "Set endorsement.status = approved"
```

### Flow C — Wallet & Virtual Account Provisioning

```mermaid
sequenceDiagram
    participant FE as "React Frontend"
    participant API as "FastAPI Backend"
    participant DB as "Supabase Postgres"
    participant Due as "Due API"

    FE->>API: "POST /api/wallets/vault"
    API->>Due: "POST /v1/vaults (Pattern 2: 403 challenge -> sign w/ P-256 key -> retry)"
    Due-->>API: "{ id: key_..., address: 0x... }"
    API->>Due: "POST /v1/wallets { address: evm:0x... } (Due-Account-Id)"
    Due-->>API: "{ id: wlt_... }"
    API->>DB: "Insert wallets (kind=due_vault, due_wallet_id, due_vault_key_id)"

    opt "User links an external Base wallet for sweeps"
        FE->>API: "POST /api/wallets/external { address: 0x... }"
        API->>Due: "POST /v1/wallets { address: evm:0x... } (Due-Account-Id)"
        Due-->>API: "{ id: wlt_ext_... }"
        API->>DB: "Insert wallets (kind=external) & update deposit_destination"
    end

    FE->>API: "POST /api/virtual-accounts { currency_in: USD, schema_in: bank_us, ... }"
    API->>Due: "POST /v1/virtual_accounts (destination=wlt_..., railOut=base, currencyOut=USDC)"
    Due-->>API: "{ id: va_..., key, details: null (if async) | {...} }"
    API->>DB: "Upsert money_accounts"
    Due-->>API: "Webhook virtual_account.updated (populated details)"
    API->>DB: "Update money_accounts.details, routing_number, account_number, iban"
```

### Flow D — Inbound Deposit (Receive) & Outbound Transfer (Send)

```mermaid
sequenceDiagram
    actor User
    participant FE as "React Frontend"
    participant API as "FastAPI Backend"
    participant DB as "Supabase Postgres"
    participant Due as "Due API"

    Note over Due,DB: "Inbound Fiat Deposit -> Base USDC/EURC"
    Due-->>API: "Webhook transfer.status_changed / transaction.confirmed"
    API->>DB: "Upsert transactions (direction=in, status, amount_minor)"

    Note over User,Due: "Outbound Send (e.g. Base USDC -> External Bank / Wallet)"
    User->>FE: "Choose recipient + source wallet + amount"
    FE->>API: "POST /api/transfers/quote"
    API->>Due: "POST /v1/transfers/quote (with DEFAULT_APP_FEE_*)"
    Due-->>API: "{ token (2 min TTL), fxRate, source, destination }"
    API-->>FE: "Quote preview"

    User->>FE: "Confirm Send"
    FE->>API: "POST /api/transfers { quote_token, recipient_id, wallet_id, external_id }"
    API->>DB: "Check kyc/tos, wallet ownership, per-tx & 24h rolling limits"
    API->>Due: "POST /v1/transfers (Due-Account-Id)"
    Due-->>API: "{ id: tf_..., status: awaiting_funds }"

    alt "Source is Due MPC Vault (1-click Send)"
        API->>Due: "POST /v1/transfers/{id}/transfer_intent"
        Due-->>API: "{ signables: [Permit, PayoutIntent], ... }"
        loop "For each signable.hash"
            API->>Due: "POST /v1/vaults/sign (Pattern 2 challenge -> EC P-256 sign)"
            Due-->>API: "{ signature }"
        end
        API->>Due: "POST /v1/transfer_intents/submit (signed intent)"
        Due-->>API: "{ status: payment_submitted }"
    else "Source is External Wallet"
        API->>Due: "POST /v1/transfers/{id}/funding_address"
        Due-->>API: "{ details: { address, schema } }"
        API-->>FE: "Return deposit address for user to send exact amount"
    end

    API->>DB: "Upsert transactions (direction=out, due_transfer_id=tf_...)"
    Due-->>API: "Webhook transfer.status_changed (payment_processed)"
    API->>DB: "Update transactions.status = payment_processed"
```

---

## 3. Complete FastAPI Backend Endpoint Contract

Unless marked **Public** or **Ed25519 Webhook**, every endpoint requires `Authorization: Bearer <supabase_access_token>`. The backend resolves `due_account_id` strictly from `public.user_profiles` for `auth.uid()` — **the frontend never passes `Due-Account-Id` directly**.

### 3.1 Health & Reference Data

| Method & Path | Auth | Underlying Due API | Purpose |
| --- | --- | --- | --- |
| `GET /health` | Public | — | Liveness check (`{"status": "ok"}`) |
| `GET /api/meta/categories` | Public | `GET /v1/account_categories/` | Query `account_type=individual\|business` (+ `next`) |
| `GET /api/meta/countries` | Public | `GET /v1/countries` | Allowed onboarding countries (and `/subdivisions/{country}`) |
| `GET /api/meta/channels` | JWT (optional) | `GET /v1/channels?onlyAvailable=true` | Account-scoped if user has `due_account_id`, else platform channels |
| `GET /api/meta/schemas` | JWT | `GET /v1/schemas` | Recipient form field schemas & validation rules |
| `GET /api/meta/institutions/{country}/{schema}` | JWT | `GET /v1/financial_institutions/{country}/{schema}` | Banks / mobile money providers for recipient forms |
| `GET /api/fx/markets` | Public | `GET /fx/markets` | Live indicative FX pairs & rates |
| `POST /api/fx/quote` | Public | `POST /fx/quote` | 30s indicative FX conversion (`currencyIn`, `currencyOut`, `amountIn`\|`amountOut`) |

---

### 3.2 Onboarding, KYC/KYB & ToS

#### `GET /api/onboarding/status`
- **Auth**: Supabase JWT
- **Behavior**: Reads `user_profiles`, `endorsements`, and open `compliance_submissions` / `information_requests`. If `due_account_id` exists and `kyc_status != "approved"` or `tos_status != "accepted"`, optionally reconciles live state from `GET /v1/accounts/{due_account_id}`.
- **Response `200`**:
  ```json
  {
    "due_account_id": "acct_...",
    "account_type": "individual",
    "country": "GB",
    "category": "employed",
    "kyc_status": "not_started",
    "tos_status": "pending",
    "tos_url": "https://app.sandbox.due.network/tos/ta_...",
    "open_tasks_count": 0
  }
  ```

#### `POST /api/onboarding/account`
- **Auth**: Supabase JWT
- **Request**:
  ```json
  {
    "type": "individual",
    "name": "Jane Doe",
    "country": "GB",
    "category": "employed",
    "kyc_return_url": "https://app.example.com/kyc"
  }
  ```
- **Behavior (Idempotent)**:
  1. If `user_profiles.due_account_id` is already set, returns existing onboarding state + fresh hosted links without creating a duplicate Due account.
  2. Otherwise calls `POST /v1/accounts` with `externalId = user.id`, `email = user.email`, `type`, `name`, `country`, `category`, `kycReturnUrl`.
  3. Persists `due_account_id`, `account_type`, `country`, `category`, `tos_status`, `tos_token`, `tos_link` in `user_profiles`.
  4. Calls `POST /v1/kyc/session` (`Due-Account-Id`) to obtain the hosted Sumsub/Sandbox verification link.
- **Response `200`**:
  ```json
  {
    "due_account_id": "acct_...",
    "kyc_status": "not_started",
    "tos_status": "pending",
    "tos_url": "https://app.sandbox.due.network/tos/ta_...",
    "kyc_url": "https://..."
  }
  ```
- **Errors**: `422 invalid_onboarding_input`, `409 account_conflict`, `502 provider_error`.

#### `POST /api/onboarding/tos/link`
- **Auth**: Supabase JWT
- **Request**: `{ "redirect_url": "https://app.example.com/kyc" }` *(optional)*
- **Behavior**: Reads `tos_token` / `tos_link` from `user_profiles` (refreshes via `GET /v1/accounts/{id}` if needed) and builds `{DUE_APP_URL}{tos_link}?redirect=...`.
- **Response `200`**: `{ "tos_status": "pending", "tos_url": "https://..." }`

#### `POST /api/onboarding/kyc/link`
- **Auth**: Supabase JWT
- **Request**: `{ "force": false }`
- **Behavior**: Calls `POST /v1/kyc/session` (with `Due-Account-Id` and optional `force: true` if expired). In sandbox, returns Due's sandbox KYC URL; in production, returns Sumsub hosted URL + `accessToken`.
- **Response `200`**: `{ "kyc_status": "not_started", "kyc_url": "https://..." }`
- **Errors**: `409 onboarding_not_started` (if no `due_account_id`), `409 kyc_already_approved`.

---

### 3.3 Endorsements & Compliance Tasks (RFIs / Video-ID EDD)

#### `GET /api/compliance/tasks`
- **Auth**: Supabase JWT
- **Behavior**: Queries `compliance_submissions` + `information_requests` + `user_profiles` using Due's task rule:
  - Submission `status == "open"` AND (`information_request.status == "requested"` OR base-KYC while `kyc_status in ("not_started", "incomplete")`).
  - Also supports `?sync=true` to reconcile from `GET /v1/information_requests`, `GET /v1/kyc/submissions`, and `GET /v1/kyc/endorsements`.
- **Response `200`**:
  ```json
  {
    "tasks": [
      {
        "submission_id": "ksub_...",
        "information_request_id": "ir_...",
        "kind": "endorsement",
        "preset_code": "usd_pr_bank_v1",
        "subject_kind": "applicant",
        "is_video_id": false,
        "attempt_number": 1,
        "status": "open"
      }
    ],
    "endorsements": [
      { "code": "usd_pr_bank_v1", "status": "requested" },
      { "code": "eur_va_named_v1", "status": "approved" }
    ]
  }
  ```

#### `GET /api/compliance/endorsements`
- **Auth**: Supabase JWT
- **Behavior**: Calls `GET /v1/kyc/endorsements` (`Due-Account-Id`), syncs local `endorsements` table, and returns the list.

#### `POST /api/compliance/endorsements/{code}`
- **Auth**: Supabase JWT
- **Guards**: Requires `kyc_status == "approved"` (`403 kyc_not_approved`).
- **Behavior**:
  1. Calls `POST /v1/kyc/endorsements/{code}` (`Due-Account-Id`).
  2. Immediately persists `endorsements`, any `informationRequests[]`, and any `submission` / `submissions[]` returned in the response (**Due emits no webhook on creation**).
- **Response `200`**: `{ "code": "usd_pr_bank_v1", "status": "requested", "open_submission_id": "ksub_..." }`
- **Errors**: `403 kyc_not_approved`, `409 endorsement_already_exists`, `422 endorsement_not_available`.

#### `POST /api/compliance/submissions/{submission_id}/link`
- **Auth**: Supabase JWT
- **Behavior**:
  1. Verifies `submission_id` belongs to `user.id`.
  2. Checks if the submission contains `externalChecks[].type == "sumsub_video_id"`; if so, calls `POST /v1/kyc/submissions/{id}/external_checks/{checkId}/link` (returns Sumsub Video-ID URL valid ~30 days).
  3. Otherwise calls `POST /v1/kyc/sessions` (`{"submissionId": submission_id}`) and returns `{DUE_APP_URL}/kyc_submissions/{submission_id}?token={token}` (7-day TTL).
- **Response `200`**: `{ "url": "https://...", "kind": "hosted_submission" | "sumsub_video_id" }`
- **Errors**: `404 submission_not_found`, `409 submission_already_completed` (maps Due `422 err_kyc_submission_finalized` and refreshes DB state).

#### `POST /api/compliance/rfi/{rfi_id}/link`
- **Auth**: Supabase JWT
- **Behavior**: Calls `POST /v1/information_requests/{rfi_id}/session` and returns `{ "url": "https://..." }`.

---

### 3.4 Wallets & Balances

#### `GET /api/wallets`
- **Auth**: Supabase JWT
- **Behavior**: Lists the user's `wallets` rows from Supabase (`due_vault` and `external`).

#### `POST /api/wallets/vault`
- **Auth**: Supabase JWT
- **Guards**: Requires `kyc_status == "approved"` and `tos_status == "accepted"`.
- **Behavior (Idempotent)**:
  1. If user already has a `kind = "due_vault"` wallet in `wallets`, returns it.
  2. Otherwise creates a Due MPC Vault via Pattern 2 (`POST /v1/vaults` → catch `403 ACTION_SIGNATURE_REQUIRED` → sign `clientData` with `DUE_VAULT_PRIVATE_KEY_PEM` → retry → `{ id: "key_...", address: "0x..." }`).
  3. Links that address to the user's Due account: `POST /v1/wallets` (`{"address": f"evm:{address}"}`, `Due-Account-Id`).
  4. Persists `wallets` row (`kind="due_vault"`, `due_wallet_id="wlt_..."`, `due_vault_key_id="key_..."`, `address`, `is_primary=true`).
- **Response `200`**: `{ "id": "uuid", "kind": "due_vault", "due_wallet_id": "wlt_...", "address": "0x...", "is_primary": true }`

#### `POST /api/wallets/external`
- **Auth**: Supabase JWT
- **Guards**: Requires `kyc_status == "approved"` and `tos_status == "accepted"`.
- **Request**: `{ "address": "0x...", "network_family": "evm", "set_primary": false }`
- **Behavior**:
  1. Validates EVM `^0x[a-fA-F0-9]{40}$` (or Starknet if supported).
  2. Calls `POST /v1/wallets` (`{"address": "evm:0x..."}`, `Due-Account-Id`).
  3. Inserts into `wallets` (`kind="external"`, `due_wallet_id="wlt_..."`) and updates `user_profiles.deposit_destination` if primary/requested.
- **Response `200`**: `{ "id": "uuid", "kind": "external", "due_wallet_id": "wlt_...", "address": "0x..." }`
- **Errors**: `400 invalid_wallet_address`, `409 wallet_already_linked` (`err_user_address_taken`).

#### `GET /api/wallets/{wallet_id}/balance`
- **Auth**: Supabase JWT
- **Behavior**: Verifies ownership in `wallets`, calls `GET /v1/wallets/{due_wallet_id}/balance` (`Due-Account-Id`), and returns live on-chain balances per network & token (`USDC`, `EURC`, etc.).

---

### 3.5 Virtual Accounts

#### `GET /api/virtual-accounts`
- **Auth**: Supabase JWT
- **Behavior**: Returns `money_accounts` from Supabase (and with `?sync=true`, refreshes from `GET /v1/virtual_accounts/list`).

#### `POST /api/virtual-accounts`
- **Auth**: Supabase JWT
- **Guards**: Requires `kyc_status == "approved"`, `tos_status == "accepted"`, and all `endorsementsRequired` for the selected channel `approved` (checked via `GET /v1/channels?onlyAvailable=true`).
- **Request**:
  ```json
  {
    "wallet_id": "uuid-from-wallets-table",
    "schema_in": "bank_us",
    "currency_in": "USD",
    "rail_out": "base",
    "currency_out": "USDC",
    "reference": "primary-usd-base",
    "destination_purpose_code": null,
    "destination_memo": null
  }
  ```
- **Behavior (Idempotent by `(user_id, schema_in, currency_in, rail_out, currency_out, wallet_id)`)**:
  1. Resolves `destination = wallets.due_wallet_id` (verifying user ownership).
  2. Calls `POST /v1/virtual_accounts` with `DEFAULT_APP_FEE_BPS` / `DEFAULT_APP_FEE_AMOUNT` (omitted if `0`).
  3. Upserts `money_accounts` (`status = "pending"` if `details` is `null` — e.g. async USD provisioning — or `"active"` when `details` is populated).
- **Response `200` / `201`**: Full `money_accounts` row including `due_va_id`, `due_va_key`, `details`, `status`, `is_named`.
- **Errors**: `400 endorsement_required` (`err_endorsement_required`), `400 channel_restricted` (`err_channel_restricted`), `403 kyc_or_tos_incomplete`.

#### `GET /api/virtual-accounts/{id}`
- **Auth**: Supabase JWT
- **Behavior**: Looks up `money_accounts` by `id` + `user_id`; if `details` is still `null` or `?refresh=true`, fetches `GET /v1/virtual_accounts/{due_va_key}` and updates Supabase.

#### `DELETE /api/virtual-accounts/{id}`
- **Auth**: Supabase JWT
- **Behavior**: Calls `DELETE /v1/virtual_accounts/{due_va_key}`; updates `money_accounts.status = "failed"` (or deactivated). Maps `err_channel_virtual_account_closure_unsupported` to `400`.

#### `GET /api/virtual-accounts/{id}/micro-deposits`
- **Auth**: Supabase JWT
- **Behavior**: Calls `GET /v1/transactions?virtualAccountId={due_va_id}` to verify test micro-deposits.

---

### 3.6 Recipients

| Method & Path | Auth | Request / Behavior | Underlying Due API |
| --- | --- | --- | --- |
| `GET /api/recipients` | JWT | Lists active `recipients` from Supabase (optional `?sync=true`) | `GET /v1/recipients` |
| `POST /api/recipients` | JWT | Body: `{"name": "...", "is_external": true, "details": {"schema": "bank_us", ...}}`; stores `due_recipient_id` (`rcp_...`) | `POST /v1/recipients` |
| `GET /api/recipients/{id}` | JWT | Returns recipient details | `GET /v1/recipients/{due_recipient_id}` |
| `DELETE /api/recipients/{id}` | JWT | Deletes recipient in Due & marks `is_active = false` locally | `DELETE /v1/recipients/{due_recipient_id}` |

---

### 3.7 Quotes, Estimates & Transfers (Send & Receive)

#### `POST /api/transfers/estimate`
- **Auth**: Supabase JWT
- **Request**: `{ "source": { "rail": "base", "currency": "USDC", "amount": "100", "channel_type": "deposit" }, "destination": { "rail": "ach", "currency": "USD" } }`
- **Behavior**: Proxies `POST /v1/transfers/estimate` injecting `DEFAULT_APP_FEE_BPS` / `DEFAULT_APP_FEE_AMOUNT` (on `source` for pay-ins or `destination` for payouts when non-zero).

#### `POST /api/transfers/quote`
- **Auth**: Supabase JWT
- **Request**: `{ "source": { "rail": "base", "currency": "USDC", "amount": "250.00" }, "destination": { "rail": "ach", "currency": "USD", "amount": "0" } }`
- **Behavior**: Proxies `POST /v1/transfers/quote` (`Due-Account-Id`) with platform fee config. Returns `token` (2-min TTL), `source`, `destination`, `fxRate`, `fxMarkup`, `expiresAt`.

#### `POST /api/transfers`
- **Auth**: Supabase JWT
- **Guards**:
  1. `kyc_status == "approved"` and `tos_status == "accepted"`.
  2. `external_id` required (UUID / client idempotency key). If `transactions` already has `(user_id, external_id)`, return existing transfer (`200`) or `409` per idempotency policy.
  3. **Limit Checks**: Estimate USD value of the transfer (using quote/FX rate) and verify:
     - `amount_usd <= MAX_TRANSFER_USD` → else `400 transfer_exceeds_per_tx_limit`
     - `rolling_24h_outbound_usd + amount_usd <= DAILY_TRANSFER_LIMIT_USD` → else `429 daily_transfer_limit_exceeded`
- **Request**:
  ```json
  {
    "quote_token": "eyJ...",
    "recipient_id": "uuid-from-recipients-table",
    "source_wallet_id": "uuid-from-wallets-table",
    "memo": "Invoice #1042",
    "purpose_code": "SUPPLIER",
    "external_id": "send-1042-001"
  }
  ```
- **Behavior**:
  1. Creates transfer in Due: `POST /v1/transfers` with `quote`, `recipient = due_recipient_id`, `sender = due_wallet_id` (for crypto source), `memo`, `purposeCode`, `externalId`.
  2. **Branch by `source_wallet.kind`**:
     - If `due_vault`:
       - Calls `POST /v1/transfers/{due_tf_id}/transfer_intent`.
       - For every item in `signables[]`, signs `signable.hash` via `POST /v1/vaults/sign` using Pattern 2 (`DUE_VAULT_KEY_ID = wallets.due_vault_key_id`, signed by `DUE_VAULT_PRIVATE_KEY_PEM` / `DUE_VAULT_CREDENTIAL_ID`).
       - Attaches each signature and calls `POST /v1/transfer_intents/submit`.
     - If `external` wallet:
       - Calls `POST /v1/transfers/{due_tf_id}/funding_address` and returns `funding_address` + `expires_at` so the user sends from their own wallet.
     - If fiat-funded (`source_wallet_id` omitted):
       - Returns `transfer_instructions` (`details` + `memo` or `url`).
  3. Persists row in `transactions` (`direction="out"`, `due_transfer_id`, `external_id`, `status`).
- **Response `201`**: Transfer record + `execution_mode` (`"vault_submitted"` | `"funding_address"` | `"fiat_instructions"`) + instructions if applicable.

#### `GET /api/transfers` & `GET /api/transfers/{id}`
- **Auth**: Supabase JWT
- **Behavior**: Lists/gets transfers from `transactions` (with `?sync=true` pulling `GET /v1/transfers` / `GET /v1/transfers/{due_tf_id}` to catch silent `expired` transitions where Due sends no webhook).

#### `POST /api/transfers/{id}/funding-address`
- **Auth**: Supabase JWT
- **Behavior**: Generates/returns a one-time funding address for an `awaiting_funds` external-wallet transfer via `POST /v1/transfers/{due_tf_id}/funding_address`.

---

### 3.8 Webhooks

#### `POST /api/webhooks/due`
- **Auth**: None (JWT disabled); verified strictly by **Ed25519 signature** (`X-Webhook-Signature`).
- **Behavior**:
  1. Read exact raw bytes (`await request.body()`).
  2. Load Ed25519 PEM public key (`provider_config.webhook_public_key` or `DUE_WEBHOOK_PUBLIC_KEY_PEM`).
  3. Verify `X-Webhook-Signature` (hex-decoded Ed25519 signature over raw bytes). Return `401` on missing/invalid signature.
  4. Parse JSON envelope `{ id, type, data, occurredAt, attemptedAt }`.
  5. Deduplicate on `webhook_events.provider_event_id == id` (if already `processed=true`, return `200 {"received": true, "duplicate": true}`).
  6. Process quickly (< 5s, no redirects, `200 OK`):
     - `bp.tos_accepted` → update `user_profiles.tos_status`, `tos_accepted_at`.
     - `bp.kyc.status_changed` → map `data.kyc.status` (`pending`→`not_started` or `under_review`, `manual_review`→`under_review`, `resubmission_required`→`incomplete`, `passed`→`approved`, `failed`→`rejected`) & update `user_profiles.kyc_status`.
     - `transfers.kyc.submission.status_changed` → upsert `compliance_submissions` (monotonic status: `open` → `processing` → `completed`).
     - `information_request.updated` → upsert `information_requests` + nested `submission` (guarding against out-of-order `occurredAt`).
     - `endorsement.status_changed` → update `endorsements` by `(ownerId, code)`.
     - `virtual_account.updated` → upsert `money_accounts` (`details`, `routing_number`, `account_number`, `iban`, `status`, `is_named`).
     - `transfer.status_changed` → upsert `transactions` by `due_transfer_id` (set `direction` from VA/wallet match; if VA deposit to external wallet, tag `category="external_sweep"`).
     - `transaction.confirmed` → record/confirm `transactions` & micro-deposit visibility.
  7. Insert audit row into `webhook_events`.

---

### 3.9 Sandbox Utilities (Disabled in Production)

Guarded by `if not settings.enable_sandbox_tools or "sandbox" not in settings.due_api_url: return 404`:

| Method & Path | Purpose | Underlying Due Sandbox Endpoint |
| --- | --- | --- |
| `POST /api/dev/kyc/approve` | Auto-approve current user's KYC/KYB | `POST /dev/sumsub/applicants/{due_account_id}/approve` |
| `POST /api/dev/kyc/reject` | Simulate `FINAL` (`failed`) or `RETRY` (`resubmission_required`) | `POST /dev/sumsub/applicants/{due_account_id}/applicantReviewed/RED` |
| `POST /api/dev/payin` | Simulate fiat deposit to one of the user's VAs | `POST /dev/payin` |

---

## 4. Supabase Database Schema & Migration Design

Building on the cleaned schema (after `20261204061500_remove_bridge.sql`), a single forward Supabase migration will add Due-compatible columns/tables and relax the old receive-only check constraints (`20261027180000_constrain_receive_only.sql`) to support outbound transfers, MPC vaults, endorsements, RFIs, and recipients.

> **RLS Principle:** Users can `SELECT` their own rows across all user-facing tables via Supabase RLS. **All** provider-managed writes (`user_profiles` protected fields, `wallets`, `endorsements`, `compliance_submissions`, `information_requests`, `money_accounts`, `recipients`, `transactions`, `webhook_events`, `provider_config`) are executed by the FastAPI backend using the Supabase `service_role` key.

### 4.1 Schema Changes & Proposed DDL

```sql
-- 1) Extend user_profiles with Due account, onboarding metadata, and ToS tracking
alter table public.user_profiles
  add column if not exists due_account_id text unique,
  add column if not exists account_type text check (account_type in ('individual', 'business')),
  add column if not exists country text,
  add column if not exists category text,
  add column if not exists tos_status text not null default 'pending'
    check (tos_status in ('pending', 'accepted')),
  add column if not exists tos_token text,
  add column if not exists tos_link text,
  add column if not exists tos_accepted_at timestamptz;

-- Rebuild guard_profile_columns() so non-service callers cannot modify Due/KYC/ToS/email fields
create or replace function public.guard_profile_columns()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if auth.role() <> 'service_role' then
    if (new.due_account_id is distinct from old.due_account_id)
       or (new.account_type is distinct from old.account_type)
       or (new.kyc_status is distinct from old.kyc_status)
       or (new.tos_status is distinct from old.tos_status)
       or (new.tos_token is distinct from old.tos_token)
       or (new.tos_link is distinct from old.tos_link)
       or (new.tos_accepted_at is distinct from old.tos_accepted_at)
       or (new.email is distinct from old.email) then
      raise exception 'provider, kyc, tos and email columns are service-managed';
    end if;
  end if;
  new.updated_at = now();
  return new;
end;
$$;

-- 2) Wallets (Dual model: Due MPC Vault + optional external self-custody wallet)
create table public.wallets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  kind text not null check (kind in ('due_vault', 'external')),
  due_wallet_id text unique,
  due_vault_key_id text,
  address text not null,
  network_family text not null default 'evm' check (network_family in ('evm', 'starknet')),
  is_primary boolean not null default false,
  created_at timestamptz not null default now(),
  unique (user_id, address)
);

alter table public.wallets enable row level security;
create policy wallets_select_own on public.wallets
  for select to authenticated using (auth.uid() = user_id);
create index wallets_user_id_idx on public.wallets (user_id);

-- 3) Endorsements (usd_pr_bank_v1, eur_va_named_v1, gbp_bank_v1, etc.)
create table public.endorsements (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  code text not null,
  status text not null check (status in ('requested', 'processing', 'awaiting_approval', 'approved', 'processing_error')),
  last_event_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, code)
);

alter table public.endorsements enable row level security;
create policy endorsements_select_own on public.endorsements
  for select to authenticated using (auth.uid() = user_id);

-- 4) Information Requests (RFIs / EDDs / Endorsement requirements) & Submissions
create table public.information_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  due_rfi_id text not null unique,
  kind text not null check (kind in ('endorsement', 'due_diligence')),
  preset_code text,
  subject_kind text,
  subject_id text,
  active_submission_id text,
  attempt_count int not null default 1,
  status text not null check (status in ('requested', 'on_review', 'approved', 'rejected', 'expired')),
  last_event_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.information_requests enable row level security;
create policy information_requests_select_own on public.information_requests
  for select to authenticated using (auth.uid() = user_id);
create index information_requests_user_status_idx on public.information_requests (user_id, status);

create table public.compliance_submissions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  due_submission_id text not null unique,
  due_rfi_id text,
  preset_code text,
  subject_kind text,
  is_video_id boolean not null default false,
  status text not null check (status in ('open', 'processing', 'completed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.compliance_submissions enable row level security;
create policy compliance_submissions_select_own on public.compliance_submissions
  for select to authenticated using (auth.uid() = user_id);
create index compliance_submissions_user_status_idx on public.compliance_submissions (user_id, status);

-- 5) Extend money_accounts for Due Virtual Accounts (generic across USD, EUR, GBP, etc.)
alter table public.money_accounts drop constraint if exists money_accounts_currency_check;
alter table public.money_accounts drop constraint if exists money_accounts_kind_check;

alter table public.money_accounts
  add column if not exists due_va_id text unique,
  add column if not exists due_va_key text unique,
  add column if not exists wallet_id uuid references public.wallets (id) on delete set null,
  add column if not exists schema_in text,
  add column if not exists currency_in text,
  add column if not exists rail_out text,
  add column if not exists currency_out text,
  add column if not exists reference text,
  add column if not exists details jsonb,
  add column if not exists is_named boolean not null default false;

-- 6) Recipients (outbound payout destinations)
create table public.recipients (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  due_recipient_id text not null unique,
  label text not null,
  schema text not null,
  is_external boolean not null default true,
  is_active boolean not null default true,
  details jsonb not null,
  created_at timestamptz not null default now()
);

alter table public.recipients enable row level security;
create policy recipients_select_own on public.recipients
  for select to authenticated using (auth.uid() = user_id);
create index recipients_user_active_idx on public.recipients (user_id, is_active);

-- 7) Extend transactions for Receive + Send, Due statuses, rails, and daily limit queries
alter table public.transactions drop constraint if exists transactions_currency_check;
alter table public.transactions drop constraint if exists transactions_rail_check;
alter table public.transactions drop constraint if exists transactions_status_check;

alter table public.transactions
  add column if not exists due_transfer_id text unique,
  add column if not exists external_id text,
  add column if not exists wallet_id uuid references public.wallets (id) on delete set null,
  add column if not exists recipient_id uuid references public.recipients (id) on delete set null,
  add column if not exists source_currency text,
  add column if not exists destination_currency text,
  add column if not exists fx_rate numeric,
  add column if not exists fee_minor bigint not null default 0,
  add column if not exists app_fee_minor bigint not null default 0,
  add column if not exists usd_equivalent_minor bigint,
  add column if not exists expires_at timestamptz,
  add column if not exists last_event_at timestamptz;

alter table public.transactions
  add constraint transactions_status_check check (
    status in (
      'awaiting_funds', 'funds_arriving', 'pending', 'funds_received',
      'approved', 'manual_review', 'action_required',
      'payment_submitted', 'payment_processed', 'settled',
      'refund_submitted', 'refund_processed', 'failed', 'canceled', 'expired'
    )
  );

create unique index if not exists transactions_user_external_id_key
  on public.transactions (user_id, external_id)
  where external_id is not null;

create index if not exists transactions_user_dir_created_idx
  on public.transactions (user_id, direction, created_at desc);

-- 8) Webhook audit + provider webhook key store (service role only)
alter table public.webhook_events
  add column if not exists provider_event_id text unique,
  add column if not exists occurred_at timestamptz,
  add column if not exists attempted_at timestamptz;

create table public.provider_config (
  id int primary key default 1,
  provider text not null default 'due',
  webhook_endpoint_id text,
  webhook_url text,
  webhook_public_key text,
  updated_at timestamptz not null default now()
);

alter table public.provider_config enable row level security;
revoke all on public.provider_config from anon;
revoke all on public.provider_config from authenticated;
insert into public.provider_config (id) values (1) on conflict (id) do nothing;
```

### 4.2 Balances Strategy
- **MPC Vault Balances (`due_vault`)**: Queried live from Due (`GET /v1/wallets/{due_wallet_id}/balance`) so on-chain USDC/EURC balances on Base always reflect real settled funds and gas/outbound deductions.
- **Ledger / Volume Analytics (`balances` view / `transactions`)**: Update `public.balances` to treat `'payment_processed'`, `'settled'`, and `'funds_received'` as settled inbound/outbound events (while still excluding `'external_sweep'` rows that went directly to a user's external self-custody wallet).

---

## 5. Security, Limits, Error Handling & Idempotency

### 5.1 Tenant Isolation & Authentication
- Every `/api/*` endpoint (except public `/health`, `/api/meta/*` public subsets, `/api/fx/*`, and `/api/webhooks/due`) uses `Depends(get_current_user)` to validate the Supabase JWT via Supabase Auth.
- `due_account_id` is **always** looked up server-side from `user_profiles.due_account_id` using `user.id`. Clients never supply `Due-Account-Id`.
- All resource lookups (`wallets`, `money_accounts`, `recipients`, `compliance_submissions`, `transactions`) filter explicitly by `user_id == user.id`.

### 5.2 Server-Managed MPC Vault Signing Safeguards
- The EC P-256 private key (`DUE_VAULT_PRIVATE_KEY_PEM`) never leaves the backend environment.
- `POST /v1/vaults/sign` is **only** invoked inside `POST /api/transfers` after:
  1. Verifying the caller's Supabase JWT.
  2. Verifying `user_profiles.kyc_status == "approved"` and `tos_status == "accepted"`.
  3. Verifying `source_wallet_id` belongs to `user.id` and `kind == "due_vault"`.
  4. Passing both the per-transfer cap (`MAX_TRANSFER_USD`) and 24-hour rolling daily cap (`DAILY_TRANSFER_LIMIT_USD`).
  5. Checking idempotency (`external_id`) so retries never double-sign or double-submit.

### 5.3 Outbound Transfer Limits & Idempotency
- **Per-transfer cap**: Compare `usd_equivalent_minor` against `MAX_TRANSFER_USD * 100` (computed using the quote's `source.amount` converted via Due's `/fx` rate if source is non-USD). Reject with `400 transfer_exceeds_per_tx_limit` before calling `POST /v1/transfers`.
- **24h rolling daily cap**: Sum `usd_equivalent_minor` across `transactions` where `user_id = :uid`, `direction = 'out'`, `status NOT IN ('failed', 'canceled', 'expired', 'refund_processed')`, and `created_at >= now() - interval '24 hours'`. If `used + requested > DAILY_TRANSFER_LIMIT_USD * 100`, reject with `429 daily_transfer_limit_exceeded`.
- **Idempotency (`external_id`)**: Enforced both locally (`UNIQUE (user_id, external_id)`) and upstream on Due (`POST /v1/transfers` `externalId`). On network timeout, retrying with the same `external_id` safely reconciles via `GET /v1/transfers?externalId=...`.

### 5.4 Webhook Verification & Out-of-Order Protection
- Verify `X-Webhook-Signature` using `cryptography` Ed25519 against the **raw request body bytes** before JSON parsing.
- Deduplicate on `webhook_events.provider_event_id` (`id` from envelope).
- Protect against out-of-order manual retries:
  - Submissions only advance forward (`open` → `processing` → `completed`).
  - Endorsements, RFIs, and transfers ignore events with `occurredAt < row.last_event_at`.
  - When `transfer.status_changed` or `information_request.updated` arrives, optionally re-fetch via `GET` as recommended by Due.

### 5.5 Error Normalization
Every Due error (`code`, `dueCode`, `data`, `requestId`) is logged server-side with `requestId` and mapped to a clean JSON error for the frontend:
```json
{
  "detail": {
    "code": "endorsement_required",
    "message": "USD bank verification is required before opening a USD virtual account.",
    "fields": null
  }
}
```
- `422 err_validation` preserves Due's `data` field-error map in `fields` so forms can highlight exact invalid inputs.

---

## 6. Proposed `backend/` Module Layout & Implementation Phases

### 6.1 Directory Layout (for Phase 1 implementation)

```text
backend/
├── pyproject.toml
├── .env.example
├── scripts/
│   └── init_vault_credential.py    # One-time CLI to generate EC P-256 key & register Pattern 1 credential
├── app/
│   ├── main.py                     # FastAPI factory, CORS, lifespan (optional webhook registration), routers
│   ├── config.py                   # Pydantic Settings (Supabase, Due, Fees, Limits, Sandbox flag)
│   ├── core/
│   │   ├── auth.py                 # Supabase JWT verification -> CurrentUser
│   │   ├── supabase.py             # Service-role Supabase client
│   │   ├── security.py             # Ed25519 webhook signature verifier + Pattern 2 ECDSA P-256 signer
│   │   └── errors.py               # DueAPIError + HTTP exception mapper
│   ├── clients/
│   │   ├── due.py                  # Async httpx client for Due /v1, /fx, and /dev endpoints
│   │   └── vault.py                # Pattern 1 & Pattern 2 challenge-response helper (/v1/vaults*)
│   ├── services/
│   │   ├── onboarding.py           # Account creation, ToS, base KYC session
│   │   ├── compliance.py           # Endorsements, RFIs, submissions, Video-ID link resolution
│   │   ├── wallets.py              # MPC Vault provisioning, external wallet linking, balances
│   │   ├── virtual_accounts.py     # VA CRUD, micro-deposits, channel/endorsement checks
│   │   ├── recipients.py           # Recipient CRUD + institution/schema validation
│   │   ├── transfers.py            # Estimates, quotes, limits, intent signing, funding address
│   │   └── webhooks.py             # Ed25519 verification, idempotency, state machine handlers
│   ├── schemas/                    # Pydantic v2 request & response models
│   └── routers/
│       ├── health.py
│       ├── meta.py                 # /api/meta/* and /api/fx/*
│       ├── onboarding.py           # /api/onboarding/*
│       ├── compliance.py           # /api/compliance/*
│       ├── wallets.py              # /api/wallets/*
│       ├── virtual_accounts.py     # /api/virtual-accounts/*
│       ├── recipients.py           # /api/recipients/*
│       ├── transfers.py            # /api/transfers/*
│       ├── webhooks.py             # /api/webhooks/due
│       └── sandbox.py              # /api/dev/* (sandbox only)
└── tests/
    ├── test_auth_and_limits.py
    ├── test_webhooks_ed25519.py
    ├── test_vault_signing.py
    └── test_end_to_end_flows.py    # Mocked Due API + Supabase integration tests
```

### 6.2 Phased Rollout

- **Phase 1 — Database & Backend (`supabase/migrations/` + `backend/`)**:
  1. Write & apply the new Supabase schema migration (`wallets`, `endorsements`, `information_requests`, `compliance_submissions`, `recipients`, `provider_config`, and extended `user_profiles`/`money_accounts`/`transactions`).
  2. Build the FastAPI backend (`app/`), one-time vault credential setup script (`scripts/init_vault_credential.py`), and comprehensive `pytest` test suite.
  3. Smoke-test end-to-end against Due Sandbox (`https://api.sandbox.due.network`): create individual & business accounts → approve KYC → complete ToS → create MPC Vault + link external wallet → create EUR & USD VAs → `/dev/payin` → webhook → quote & 1-click Send.
- **Phase 2 — Frontend Integration (`frontend/`)**:
  1. Update `/kyc` to support Individual vs Business selection (country + category), ToS + Sumsub hosted links, and live Compliance Tasks / Endorsement cards (`usd_pr_bank_v1`, `eur_va_named_v1`).
  2. Update `/app` dashboard to show MPC Vault live Base USDC/EURC balances, USD & EUR virtual accounts (plus optional external wallet sweeps), Recipients manager, and a **Send** flow (quote preview, 1-click Vault send or external funding-address instructions).
