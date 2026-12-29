# F&L Backend API Reference

FastAPI backend powering **F&L** onboarding (Individual KYC & Business KYB), external wallets, USD & Named EUR virtual accounts, cross-border recipients/transfers, Ed25519 webhooks, background reconciliation & drift checking, and sandbox testing tools.

- **Local Base URL:** `http://127.0.0.1:8000`
- **Interactive Docs:** `GET /docs` (Swagger UI) and `GET /openapi.json` (OpenAPI schema)
- **Database:** Native PostgreSQL 15+ (`backend/alembic/versions/`) with SQLAlchemy 2.0 asyncpg
- **Total Routes:** **41**

---

## Quick Start

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Run linter and automated tests from `backend/`:

```powershell
.\.venv\Scripts\ruff.exe check app scripts tests
.\.venv\Scripts\pytest.exe -v
```

### Required Environment Variables (`backend/.env`)

Never commit `backend/.env` or secrets to git.

| Variable | Description | Example / Default |
|---|---|---|
| `APP_ENV` | Runtime environment | `development` |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins | `http://localhost:5173,http://localhost:4173` |
| `DATABASE_URL` | Async PostgreSQL connection string (`asyncpg`) | `postgresql+asyncpg://fandl_app:...@127.0.0.1:5432/fandl` |
| `JWT_SECRET_KEY` | HS256 signing secret (≥ 32 chars in live mode) | `<random-32+-char-secret>` |
| `DUE_API_URL` | Due API base URL | `https://api.sandbox.due.network` |
| `DUE_APP_URL` | Due hosted UI base URL (for ToS/KYC links) | `https://app.sandbox.due.network` |
| `DUE_FX_URL` | Public Due FX rates base URL | `https://api.due.network/fx` |
| `DUE_API_KEY` | Due platform API key | `<due-api-key>` |
| `DUE_VAULT_CREDENTIAL_ID` | Approved Due MPC Vault key credential ID | `<vault-credential-id>` |
| `DUE_VAULT_PRIVATE_KEY_PEM` | EC P-256 PKCS8 private key PEM (`\n`-escaped) | `"-----BEGIN PRIVATE KEY-----\n..."` |
| `DUE_WEBHOOK_PUBLIC_KEY_PEM` | Due Ed25519 webhook verification public key | `"-----BEGIN PUBLIC KEY-----\n..."` |
| `DUE_WEBHOOK_PUBLIC_URL` | Public HTTPS URL receiving `POST /api/webhooks/due` | `https://api.yourdomain.com/api/webhooks/due` |
| `DEFAULT_SETTLEMENT_RAIL` | Default blockchain settlement rail | `base-sepolia` (sandbox) / `base` (prod) |
| `DEFAULT_APP_FEE_BPS` | Default platform fee in basis points | `0` |
| `DEFAULT_APP_FEE_AMOUNT` | Default flat platform fee | `0` |
| `MAX_TRANSFER_USD` | Max USD-equivalent per outbound transfer (`0` disables) | `10000` |
| `DAILY_TRANSFER_LIMIT_USD` | Rolling 24h outbound USD limit per user (`0` disables) | `25000` |
| `ENABLE_SANDBOX_TOOLS` | Enables `/api/dev/*` (requires sandbox URL too) | `true` |

---

## Authentication, Guards & Error Format

### Authentication

Protected endpoints require a FastAPI-issued HS256 Bearer JWT in the `Authorization` header:

```http
Authorization: Bearer <access_token>
```

### Unified Error Payload

All `DueAPIError` and auth guard errors return a consistent JSON shape:

```json
{
  "detail": {
    "code": "kyc_not_approved",
    "message": "Identity verification is not approved yet.",
    "fields": null
  }
}
```

### Guard & Platform Error Codes

| HTTP Status | `detail.code` | Cause |
|---|---|---|
| `401` | `missing_bearer_token` | Missing `Authorization: Bearer ...` header |
| `401` | `invalid_token` | Expired, malformed, or invalid access JWT |
| `401` | `invalid_webhook_signature` | Invalid `X-Webhook-Signature` on `/api/webhooks/due` |
| `404` | `profile_not_found` | Auth user has no row in `public.profiles` |
| `409` | `onboarding_not_started` | User has no `due_account_id` yet (`POST /api/onboarding/account` needed) |
| `409` | `kyc_already_approved` | Requested a new KYC link when already `approved` |
| `409` | `wallet_not_linked` | Local wallet row lacks `due_wallet_id` |
| `409` | `vault_key_missing` | `due_vault` wallet lacks `due_vault_key_id` |
| `403` | `kyc_not_approved` | Base KYC/KYB is not yet `approved` |
| `403` | `tos_not_accepted` | Terms of Service are not yet `accepted` |
| `400` | `endorsement_required` | Virtual account requires missing approved endorsement(s) (`detail.fields.missing_endorsements`) |
| `400` | `transfer_exceeds_per_tx_limit` | Transfer exceeds `MAX_TRANSFER_USD` |
| `429` | `daily_transfer_limit_exceeded` | Rolling 24h outbound volume + transfer exceeds `DAILY_TRANSFER_LIMIT_USD` |
| `422` | *(FastAPI validation)* | Request schema validation failed |
| `502` | `vault_challenge_malformed` | Due 403 challenge payload missing `challengeIdentifier` or `clientData` |
| `503` | `due_not_configured` / `auth_not_configured` / `webhook_key_not_configured` | Missing server env secret |

---

## Endpoint Reference (41 Routes)

### 1. Health (`1` route)

#### `GET /health`
- **Auth:** Public
- **Response `200`:** `{"status": "ok"}`

---

### 2. Meta & Public FX (`8` routes)

#### `GET /api/meta/categories`
Proxy to Due `GET /v1/account_categories/` for onboarding category selection.
- **Auth:** Public
- **Query Params:**
  - `account_type`: `"individual"` (default) or `"business"`
  - `next`: optional pagination cursor
- **Response `200`:** Due categories object/list.

#### `GET /api/meta/countries`
Proxy to Due `GET /v1/countries`.
- **Auth:** Public
- **Response `200`:** List of supported countries.

#### `GET /api/meta/countries/{country}/subdivisions`
Proxy to Due `GET /v1/countries/subdivisions/{COUNTRY}` (`country` is automatically uppercased).
- **Auth:** Public
- **Path Params:** `country` (ISO 3166-1 alpha-2, e.g., `US`)
- **Response `200`:** List of country states/subdivisions.

#### `GET /api/meta/channels`
Proxy to Due `GET /v1/channels`.
- **Auth:** Optional Bearer JWT. When a valid token is passed and the user has a `due_account_id`, injects `Due-Account-Id` and passes `?onlyAvailable=true` (when `only_available=true`). Invalid/missing tokens fall back gracefully to the unauthenticated catalog.
- **Query Params:** `only_available` (`boolean`, default `true`)
- **Response `200`:** List of Due payment channels (schemas, currency codes, required endorsements, rail settings).

#### `GET /api/meta/schemas`
Proxy to Due `GET /v1/schemas` (field schemas required to create recipients).
- **Auth:** Bearer JWT
- **Response `200`:** Supported recipient/payment schemas.

#### `GET /api/meta/institutions/{country}/{schema}`
Proxy to Due `GET /v1/financial_institutions/{COUNTRY}/{schema}` (`country` is uppercased).
- **Auth:** Bearer JWT
- **Path Params:** `country` (`US`, `GB`, ...), `schema` (`bank_us`, `bank_uk`, ...)
- **Response `200`:** Supported banks/institutions.

#### `GET /api/fx/markets`
Proxy to public Due FX `GET /markets` (no Due Bearer auth).
- **Auth:** Public
- **Response `200`:** Supported currency pairs.

#### `POST /api/fx/quote`
Proxy to public Due FX `POST /quote`.
- **Auth:** Public
- **Request Body:**
  ```json
  {
    "currency_in": "EUR",
    "currency_out": "USD",
    "amount_in": "100",
    "amount_out": null
  }
  ```
- **Response `200`:** Quoted FX rate and converted amounts.

---

### 3. Onboarding — Individual KYC & Business KYB (`4` routes)

#### `GET /api/onboarding/status`
Return current profile onboarding, KYC/KYB, ToS status, hosted `tos_url`, and open compliance task count.
- **Auth:** Bearer JWT
- **Reads:** Pure PostgreSQL read (updated in real time via Due `bp.kyc.status_changed` and `bp.tos_accepted` webhooks).
- **Response `200`:**
  ```json
  {
    "due_account_id": "acct_...",
    "account_type": "individual",
    "country": "US",
    "category": "employed",
    "kyc_status": "not_started",
    "tos_status": "pending",
    "tos_url": "https://app.sandbox.due.network/tos/...",
    "open_tasks_count": 0
  }
  ```

#### `POST /api/onboarding/account`
Idempotently create the user's Due account (`individual` or `business`) if not yet created, persist it to `public.profiles`, and mint a hosted Sumsub KYC/KYB link if KYC is not yet `approved`.
- **Auth:** Bearer JWT
- **Request Body:**
  ```json
  {
    "type": "individual",
    "name": "Jane Doe",
    "country": "GB",
    "category": "employed",
    "kyc_return_url": "https://app.example.com/onboarding/done"
  }
  ```
  (`type`: `"individual"` | `"business"`; `country`: 2-letter ISO code)
- **Response `200`:**
  ```json
  {
    "due_account_id": "acct_...",
    "kyc_status": "not_started",
    "tos_status": "pending",
    "tos_url": "https://app.sandbox.due.network/tos/...",
    "kyc_url": "https://app.sandbox.due.network/kyc/..."
  }
  ```

#### `POST /api/onboarding/tos/link`
Get the hosted Due Terms of Service URL (syncing from Due if `tos_link` is missing locally).
- **Auth:** Bearer JWT (`require_due_account`)
- **Request Body (optional):** `{"redirect_url": "https://app.example.com/dashboard"}`
- **Response `200`:**
  ```json
  {
    "tos_status": "pending",
    "tos_url": "https://app.sandbox.due.network/tos/...?redirect=..."
  }
  ```

#### `POST /api/onboarding/kyc/link`
Mint a fresh hosted KYC/KYB verification link (`409 kyc_already_approved` if already approved).
- **Auth:** Bearer JWT (`require_due_account`)
- **Request Body (optional):** `{"force": false}`
- **Response `200`:**
  ```json
  {
    "kyc_status": "incomplete",
    "kyc_url": "https://app.sandbox.due.network/kyc/..."
  }
  ```

---

### 4. Compliance — Endorsements, Tasks, Submissions & RFIs (`5` routes)

#### `GET /api/compliance/tasks`
Return open compliance submissions/RFIs and current endorsements. Returns `tasks: []` when profile is `rejected` or `deactivated`.
- **Auth:** Bearer JWT (`require_due_account`)
- **Reads:** Pure PostgreSQL read (updated in real time via Due `information_request.updated`, `transfers.kyc.submission.status_changed`, and `endorsement.status_changed` webhooks).
- **Response `200`:**
  ```json
  {
    "tasks": [
      {
        "submission_id": "ksub_...",
        "information_request_id": "ir_...",
        "kind": "endorsement",
        "preset_code": "usd_pr_bank_v1",
        "subject_kind": "individual",
        "is_video_id": false,
        "attempt_number": 1,
        "status": "open"
      }
    ],
    "endorsements": [
      {"code": "usd_pr_bank_v1", "status": "requested"}
    ]
  }
  ```

#### `GET /api/compliance/endorsements`
List stored endorsement statuses for the account from PostgreSQL.
- **Auth:** Bearer JWT (`require_due_account`)
- **Response `200`:** `[{"code": "usd_pr_bank_v1", "status": "approved"}]`

#### `POST /api/compliance/endorsements/{code}`
Request a rail/currency endorsement (e.g. `usd_pr_bank_v1`, `eur_va_named_v1`) and immediately persist any returned RFIs and open submissions.
- **Auth:** Bearer JWT (`require_due_account` + `kyc_status == "approved"`)
- **Path Params:** `code` (endorsement code)
- **Response `200`:**
  ```json
  {
    "code": "usd_pr_bank_v1",
    "status": "requested",
    "open_submission_id": "ksub_...",
    "raw": {}
  }
  ```

#### `POST /api/compliance/submissions/{submission_id}/link`
Generate a hosted completion URL for an owned compliance submission (routes to `sumsub_video_id` external check URL if required, otherwise mints a Due submission session token).
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `submission_id` (`due_submission_id`)
- **Response `200`:**
  ```json
  {
    "url": "https://app.sandbox.due.network/kyc_submissions/ksub_...?token=...",
    "kind": "hosted_submission"
  }
  ```
  (`kind`: `"hosted_submission"` | `"sumsub_video_id"` | `"rfi_session"`)

#### `POST /api/compliance/rfi/{rfi_id}/link`
Generate a hosted session URL for an owned Information Request (RFI).
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `rfi_id` (`due_rfi_id`)
- **Response `200`:**
  ```json
  {
    "url": "https://app.sandbox.due.network/kyc_submissions/ksub_...?token=...",
    "kind": "rfi_session"
  }
  ```

---

### 5. Wallets — MPC Vault & External (`4` routes)

#### `GET /api/wallets`
List the authenticated user's linked wallets ordered by `created_at`.
- **Auth:** Bearer JWT
- **Response `200`:**
  ```json
  {
    "wallets": [
      {
        "id": "uuid",
        "user_id": "uuid",
        "kind": "due_vault",
        "due_wallet_id": "wlt_...",
        "due_vault_key_id": "key_...",
        "address": "0x...",
        "network_family": "evm",
        "is_primary": true
      }
    ]
  }
  ```

#### `POST /api/wallets/vault`
Idempotently provision a server-managed Due MPC Vault (`Pattern 2` 403 challenge signed automatically) and link its `evm:0x...` address to the user's Due account.
- **Auth:** Bearer JWT (`require_verified_user`: KYC `approved` + ToS `accepted`)
- **Response `200`:** Wallet row object (`kind: "due_vault"`).

#### `POST /api/wallets/external`
Idempotently link a user-owned external EVM or Starknet address. Optionally demotes existing primary wallet and promotes this wallet when `set_primary=true`.
- **Auth:** Bearer JWT (`require_verified_user`)
- **Request Body:**
  ```json
  {
    "address": "0x1111111111111111111111111111111111111111",
    "network_family": "evm",
    "set_primary": false
  }
  ```
  (`address` accepts optional `evm:`/`starknet:` prefix and is normalized to lowercase; `network_family`: `"evm"` | `"starknet"`)
- **Response `200`:** Wallet row object (`kind: "external"`).

#### `GET /api/wallets/{wallet_id}/balance`
Fetch live on-chain balances from Due `/v1/wallets/{due_wallet_id}/balance` for an owned wallet.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `wallet_id` (local `wallets.id` UUID)
- **Response `200`:** Due balance payload (`404` if not owned, `409 wallet_not_linked` if unlinked).

---

### 6. Virtual Accounts — USD & Named EUR Receive (`5` routes)

#### `GET /api/virtual-accounts`
List virtual accounts belonging to the authenticated user.
- **Auth:** Bearer JWT (`require_due_account`)
- **Reads:** Pure PostgreSQL read (updated via `virtual_account.updated` webhooks).
- **Response `200`:**
  ```json
  {
    "accounts": [
      {
        "id": "uuid",
        "user_id": "uuid",
        "wallet_id": "uuid",
        "due_va_id": "va_...",
        "due_va_key": "wlt_.../bank_us/USD/base-sepolia/USDC/primary",
        "schema_in": "bank_us",
        "currency_in": "USD",
        "rail_out": "base-sepolia",
        "currency_out": "USDC",
        "routing_number": "021000021",
        "account_number": "987654321",
        "iban": null,
        "bank_name": "Zenus Bank",
        "beneficiary_name": "Jane Doe",
        "details": {},
        "is_named": true,
        "status": "active"
      }
    ]
  }
  ```

#### `POST /api/virtual-accounts`
Idempotently create a virtual bank account linked to one of the user's wallets. Validates channel availability and checks required endorsements before calling Due (`400 endorsement_required` if missing). Initial async provisioning returns `status: "pending"` when `details` is `null`; updates to `"active"` via `virtual_account.updated` webhook or refresh.
- **Auth:** Bearer JWT (`require_verified_user`)
- **Request Body:**
  ```json
  {
    "wallet_id": "uuid",
    "schema_in": "bank_us",
    "currency_in": "USD",
    "rail_out": "base-sepolia",
    "currency_out": "USDC",
    "reference": "optional-ref",
    "destination_purpose_code": null,
    "destination_memo": null
  }
  ```
  (`rail_out` defaults to `DEFAULT_SETTLEMENT_RAIL`; `currency_out` defaults to `"USDC"`)
- **Response `200`:** Virtual account row object.

#### `GET /api/virtual-accounts/{account_id}`
Get a single owned virtual account from PostgreSQL.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `account_id` (local `virtual_accounts.id` UUID)
- **Reads:** Pure PostgreSQL read.
- **Response `200`:** Virtual account row object (`404` if not found/owned).

#### `DELETE /api/virtual-accounts/{account_id}`
Deactivate a virtual account in Due (`DELETE /v1/virtual_accounts/{due_va_key}`) and mark its local row `status: "failed"`.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `account_id`
- **Response `200`:** Updated virtual account row object.

#### `GET /api/virtual-accounts/{account_id}/micro-deposits`
Retrieve micro-deposit verification transactions for the virtual account (`GET /v1/transactions?virtualAccountId=...`).
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `account_id`
- **Response `200`:** Due transactions list (`{"items": []}` if `due_va_id` is absent).

---

### 7. Recipients (`4` routes)

#### `GET /api/recipients`
List active recipients (`is_active = true`) ordered newest-first.
- **Auth:** Bearer JWT (`require_due_account`)
- **Reads:** Pure PostgreSQL read.
- **Response `200`:** `{"recipients": [...]}`

#### `POST /api/recipients`
Create a payout recipient in Due (`POST /v1/recipients`) and store locally.
- **Auth:** Bearer JWT (`require_verified_user`)
- **Request Body:**
  ```json
  {
    "name": "Acme Freight Ltd",
    "is_external": true,
    "details": {
      "schema": "bank_us",
      "routingNumber": "021000021",
      "accountNumber": "123456789"
    }
  }
  ```
- **Response `200`:** Recipient row object.

#### `GET /api/recipients/{recipient_id}`
Fetch an owned recipient from PostgreSQL.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `recipient_id` (local `recipients.id` UUID)
- **Response `200`:** Recipient row object (`404` if not found/owned).

#### `DELETE /api/recipients/{recipient_id}`
Delete recipient in Due and soft-deactivate locally (`is_active = false`).
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `recipient_id`
- **Response `200`:** Updated recipient row object.

---

### 8. Transfers — Estimate, Quote, Send & History (`6` routes)

#### `POST /api/transfers/estimate`
Non-binding transfer fee/rate estimate (`POST /v1/transfers/estimate`), injecting configured platform fees if non-zero.
- **Auth:** Bearer JWT (`require_due_account`)
- **Request Body:**
  ```json
  {
    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "500.00", "channel_type": null},
    "destination": {"rail": "ach", "currency": "USD", "amount": null, "channel_type": null}
  }
  ```
- **Response `200`:** Due estimate payload.

#### `POST /api/transfers/quote`
Create a signed Due quote JWT (`POST /v1/transfers/quote`), injecting configured platform fees if non-zero.
- **Auth:** Bearer JWT (`require_verified_user`)
- **Request Body:** Same schema as `/api/transfers/estimate`.
- **Response `200`:** Due quote payload including signed quote JWT (`token` / `quote`).

#### `POST /api/transfers`
Idempotently execute a transfer from a quote token (`external_id` deduplicated per user). Enforces `MAX_TRANSFER_USD` (`400`) and 24h rolling `DAILY_TRANSFER_LIMIT_USD` (`429`) using FX quotes for non-USD currencies. Execution mode depends on `source_wallet_id`:
- `due_vault`: creates transfer intent, signs all `signables` via Vault Pattern 2, submits intent → `execution_mode: "vault_submitted"`
- `external`: fetches funding deposit address → `execution_mode: "funding_address"`
- omitted (`null`): returns fiat pay-in `transferInstructions` → `execution_mode: "fiat_instructions"`
- replay on existing `external_id`: returns `execution_mode: "idempotent_replay"`
- **Auth:** Bearer JWT (`require_verified_user`)
- **Request Body:**
  ```json
  {
    "quote_token": "<due-quote-jwt>",
    "recipient_id": "uuid",
    "source_wallet_id": "uuid",
    "memo": "Invoice #104",
    "purpose_code": null,
    "external_id": "client-idempotency-key-1"
  }
  ```
- **Response `201`:**
  ```json
  {
    "transfer": {"id": "uuid", "due_transfer_id": "tf_...", "status": "payment_submitted"},
    "execution_mode": "vault_submitted",
    "funding_address": null,
    "transfer_instructions": null
  }
  ```

#### `GET /api/transfers`
List up to 200 recent transfers for the user (`created_at` descending).
- **Auth:** Bearer JWT (`require_due_account`)
- **Reads:** Pure PostgreSQL read (updated via `transfer.status_changed` / `transaction.confirmed` webhooks and background expired-transfer reconciliation).
- **Response `200`:** `{"transfers": [...]}`

#### `GET /api/transfers/{transfer_id}`
Fetch a single owned transfer from PostgreSQL.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `transfer_id` (local `transfers.id` UUID)
- **Reads:** Pure PostgreSQL read.
- **Response `200`:** Transfer row object (`404` if not found/owned).

#### `POST /api/transfers/{transfer_id}/funding-address`
Fetch or generate the crypto funding address (`POST /v1/transfers/{due_transfer_id}/funding_address`) for a transfer funded from an external wallet.
- **Auth:** Bearer JWT (`require_due_account`)
- **Path Params:** `transfer_id`
- **Response `200`:** Due funding address object.

---

### 9. Webhooks (`1` route)

#### `POST /api/webhooks/due`
Receives Due webhook envelopes, verifies `X-Webhook-Signature` (Ed25519 over exact raw body bytes using `DUE_WEBHOOK_PUBLIC_KEY_PEM`), deduplicates `event.id` via `webhook_events`, ignores stale out-of-order events (`occurredAt < last_event_at` / `source_updated_at`), and updates PostgreSQL state for all 8 official Due events (`bp.kyc.status_changed`, `bp.tos_accepted`, `transfers.kyc.submission.status_changed`, `information_request.updated`, `endorsement.status_changed`, `virtual_account.updated`, `transfer.status_changed`, `transaction.confirmed`).
- **Auth:** Ed25519 signature header `X-Webhook-Signature`
- **Handled Event Types:**
  - `bp.tos_accepted` → updates `profiles.tos_status` / `tos_accepted_at`
  - `bp.kyc.status_changed`, `transfers.kyc.sumsub.status_changed` → updates `profiles.kyc_status`
  - `transfers.kyc.submission.created`, `transfers.kyc.submission.status_changed` → monotonic upsert in `compliance_submissions`
  - `information_request.updated` → monotonic/ordered upsert in `information_requests` + nested submission
  - `endorsement.status_changed` → ordered upsert in `endorsements`
  - `virtual_account.updated` → upserts `virtual_accounts` (`details`, `iban`, `routing_number`, `status`)
  - `transfer.status_changed` → ordered upsert in `transfers` (tags `category="external_sweep"` for VA deposits sweeping to an external wallet)
  - `transaction.confirmed` → standalone on-chain deposits (`due_transfer_id = "txn_<id>"` when `transferId` is absent)
- **Response `200`:** `{"received": true}` or `{"received": true, "duplicate": true}`

---

### 10. Sandbox Dev Tools (`3` routes — Sandbox Only)

All `/api/dev/*` routes return `404` unless **both** `ENABLE_SANDBOX_TOOLS=true` and `DUE_API_URL` contains `"sandbox"`.

#### `POST /api/dev/kyc/approve`
Simulate Sumsub KYC approval in Due Sandbox (`/dev/sumsub/applicants/{due_account_id}/approve`).
- **Auth:** Bearer JWT (`require_due_account`)
- **Response `200`:** `{"due_account_id": "acct_...", "result": {...}}`

#### `POST /api/dev/kyc/reject`
Simulate Sumsub KYC rejection in Due Sandbox (`/dev/sumsub/applicants/{due_account_id}/applicantReviewed/RED`).
- **Auth:** Bearer JWT (`require_due_account`)
- **Request Body:** `{"reject_type": "FINAL"}` (`"FINAL"` or `"RETRY"`)
- **Response `200`:** `{"due_account_id": "acct_...", "result": {...}}`

#### `POST /api/dev/payin`
Simulate a fiat bank pay-in in Due Sandbox (`/dev/payin`). If `virtual_account_id` is passed, resolves `recipient` details and `currency` from the user's owned `virtual_accounts` row automatically.
- **Auth:** Bearer JWT (`require_due_account`)
- **Request Body:**
  ```json
  {
    "virtual_account_id": "uuid",
    "currency": "EUR",
    "rail": "sepa",
    "amount": "100.00",
    "reference": "INV-100",
    "sender": null,
    "recipient": null,
    "external_link": null
  }
  ```
- **Response `200`:** Due simulated pay-in payload.

---

## Frontend Integration Flows

### A. User Onboarding (KYC / KYB + ToS)
1. Call `GET /api/meta/categories?account_type=individual` (or `business`) and `GET /api/meta/countries`.
2. Call `POST /api/onboarding/account` → open returned `tos_url` and `kyc_url` in the browser for the user.
3. Poll `GET /api/onboarding/status` (updated in real time by Due `bp.kyc.status_changed` / `bp.tos_accepted` webhooks) until `kyc_status == "approved"` and `tos_status == "accepted"`.
4. Call `GET /api/compliance/tasks`; for any open task, call `POST /api/compliance/submissions/{id}/link` or `POST /api/compliance/rfi/{id}/link`.

### B. Receive USD / Named EUR via Virtual Accounts
1. Provision a wallet: `POST /api/wallets/vault` (and optionally `POST /api/wallets/external`).
2. Check required endorsements via `GET /api/meta/channels`; if `usd_pr_bank_v1` or `eur_va_named_v1` is not approved, call `POST /api/compliance/endorsements/{code}` and complete any returned `open_submission_id` via `POST /api/compliance/submissions/{id}/link`.
3. Call `POST /api/virtual-accounts` with `{wallet_id, schema_in, currency_in, currency_out}`.
4. Wait for `virtual_account.updated` webhook and read `GET /api/virtual-accounts/{id}` until `status == "active"`, then display `iban` or `routing_number` + `account_number`.

### C. Send Funds (1-Click Vault vs External Wallet vs Fiat)
1. Create or pick a recipient (`GET /api/meta/schemas`, `POST /api/recipients`).
2. Preview rates with `POST /api/transfers/estimate`, then lock a quote with `POST /api/transfers/quote`.
3. Execute `POST /api/transfers` with `{quote_token, recipient_id, source_wallet_id, external_id}`:
   - `vault_submitted` → backend already signed & submitted on-chain; track `GET /api/transfers/{id}?sync=true`.
   - `funding_address` → prompt the user's browser wallet (`0x...`) to send tokens to `funding_address`.
   - `fiat_instructions` → display bank wire/SEPA `transfer_instructions` to the user.
