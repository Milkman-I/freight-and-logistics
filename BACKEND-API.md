# F&L Backend API Reference

FastAPI backend powering **F&L** authentication, onboarding (Individual KYC & Business KYB), external wallets, USD & Named EUR virtual accounts, cross-border recipients/transfers, Ed25519 webhooks, background reconciliation & drift checking, admin operations, and sandbox testing tools.

- **Local Base URL:** `http://127.0.0.1:8000`
- **Interactive Docs (non-live only):** `GET /docs` (Swagger UI), `GET /redoc`, and `GET /openapi.json` (disabled when `APP_ENV=live`)
- **Database:** Native PostgreSQL 15+ (`backend/alembic/versions/`) with SQLAlchemy 2.0 `asyncpg`
- **Total Routes:** **59**

---

## Quick Start

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Run formatter, linter, type-checker, and automated tests from `backend/`:

```powershell
.\.venv\Scripts\ruff.exe format --check app tests alembic
.\.venv\Scripts\ruff.exe check app tests alembic
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -q
```

### Environment Variables (`backend/.env`)

Never commit `backend/.env` or secrets to git.

| Variable | Description | Example / Default |
|---|---|---|
| `APP_ENV` | Runtime environment (`dev`, `test`, `live`) | `dev` |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins (also redirect allowlist in live) | `http://localhost:5173,http://localhost:4173` |
| `DATABASE_URL` | Async PostgreSQL connection string (`asyncpg`) — required in `live` | `postgresql+asyncpg://fandl_app:...@127.0.0.1:5432/fandl` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | SQLAlchemy async pool size & overflow | `10` / `10` |
| `DB_COMMAND_TIMEOUT_SECONDS` | `asyncpg` per-command timeout in seconds | `30` |
| `JWT_SECRET_KEY` | HS256 signing secret (≥ 32 chars required in `live`) | `<random-32+-char-secret>` |
| `JWT_ACCESS_TOKEN_TTL_MINUTES` | Access JWT lifetime | `15` |
| `JWT_REFRESH_TOKEN_TTL_DAYS` | Rotating refresh token lifetime | `30` |
| `PASSWORD_RESET_TOKEN_TTL_MINUTES` | Single-use reset token lifetime | `60` |
| `FRONTEND_BASE_URL` | Base URL for password reset links | `http://localhost:5173` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` | Async SMTP settings for password resets | `smtp.example.com` / `587` |
| `DUE_API_URL` / `DUE_APP_URL` / `DUE_FX_URL` | Due API, hosted UI, and public FX URLs | Auto-defaulted per `APP_ENV` |
| `DUE_API_KEY` (`DUE_DEV_API_KEY` / `DUE_LIVE_API_KEY`) | Due platform API key — required in `live` | `dk_...` |
| `DUE_WEBHOOK_PUBLIC_KEY_PEM` (`DUE_DEV_*` / `DUE_LIVE_*`) | Ed25519 public key PEM for webhook verification — required in `live` | `"-----BEGIN PUBLIC KEY-----\n..."` |
| `DUE_WEBHOOK_ENDPOINT_ID` (`DUE_DEV_*` / `DUE_LIVE_*`) | Due webhook endpoint ID for failed-delivery retry catch-up | `whk_...` |
| `RECONCILIATION_INTERVAL_SECONDS` | Background webhook-retry, expiry-sweep & pruning interval (`0` disables) | `300` (`0` in `test`) |
| `DRIFT_CHECK_INTERVAL_SECONDS` | Background DB-vs-Due drift audit interval (`0` disables) | `1800` (`0` in `test`) |
| `DEFAULT_SETTLEMENT_RAIL` / `DEFAULT_SETTLEMENT_CURRENCY` | Default VA settlement rail & token | `base-sepolia`/`USDC` (`avalanche`/`USDC` in live) |
| `DEFAULT_PAYOUT_RAIL` / `DEFAULT_PAYOUT_CURRENCY` | Default outbound payout rail & token | `base-sepolia`/`USDC` (`bnb`/`USDT` in live) |
| `DEFAULT_APP_FEE_BPS` | Default platform fee in basis points (`-1000..10000`) | `250` |
| `MAX_TRANSFER_USD` | Max USD-equivalent per outbound transfer (`0` disables) | `0` |
| `DAILY_TRANSFER_LIMIT_USD` | Rolling 24h outbound USD limit per user (`0` disables) | `0` |
| `ENABLE_SANDBOX_TOOLS` | Enables `/api/dev/*` (forced `false` in `live`) | `false` |
| `ADMIN_API_KEY` | Shared secret for `X-Admin-Key` (≥ 16 chars required in `live`) | `<admin-secret>` |

---

## Authentication, Guards & Unified Error Format

### Authentication
- **User routes:** `Authorization: Bearer <access_token>` (HS256 JWT minted by `/api/auth/signup`, `/api/auth/login`, `/api/auth/refresh`, `/api/auth/change-password`).
- **Admin routes:** `X-Admin-Key: <ADMIN_API_KEY>` (constant-time comparison).
- **Webhooks:** `X-Webhook-Signature: <hex Ed25519 signature>` verified over raw request body bytes.

### Unified Error Payload
Every `AppError`, `SQLAlchemyError`, `RequestValidationError` (`422`), and `HTTPException` renders in the same JSON envelope:

```json
{
  "detail": {
    "code": "kyc_not_approved",
    "message": "Identity verification is not approved yet.",
    "fields": null
  }
}
```

Every response also includes `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: no-referrer`.

### Common Error Codes

| HTTP Status | `detail.code` | Cause |
|---|---|---|
| `400` | `endorsement_required` | Virtual account requires missing approved endorsement(s) (`detail.fields.missing_endorsements`) |
| `400` | `transfer_exceeds_per_tx_limit` | Transfer exceeds `MAX_TRANSFER_USD` |
| `400` | `invalid_or_expired_reset_token` | Password reset token is invalid, used, or expired |
| `401` | `missing_bearer_token` / `invalid_token` | Missing, expired, or invalid access JWT |
| `401` | `invalid_credentials` / `invalid_refresh_token` | Invalid login credentials or revoked/expired refresh token |
| `401` | `invalid_webhook_signature` | Invalid or missing `X-Webhook-Signature` on `/api/webhooks/due` |
| `403` | `account_blocked` | User account status is `deactivated` |
| `403` | `password_reset_required` | Migrated account must complete password reset before login/refresh |
| `403` | `kyc_not_approved` / `tos_not_accepted` | Base KYC/KYB not approved or ToS not accepted |
| `403` | `onboarding_profile_locked` | Attempted to change `account_type`/`country`/`category` after Due account creation |
| `403` | `admin_required` | Invalid or missing `X-Admin-Key` |
| `404` | `profile_not_found` / `*_not_found` | Resource does not exist or is not owned by the caller |
| `409` | `email_already_registered` / `onboarding_not_started` / `kyc_already_approved` / `wallet_not_linked` | Resource conflict or prerequisite not met |
| `413` | `webhook_payload_too_large` | Webhook body exceeds 1 MiB limit |
| `422` | `validation_error` | Pydantic/FastAPI schema or bank rail validation failed |
| `429` | `rate_limit_exceeded` / `daily_transfer_limit_exceeded` | Auth rate limit or rolling 24h outbound USD limit exceeded |
| `503` | `database_unavailable` / `due_not_configured` / `auth_not_configured` / `webhook_key_not_configured` / `admin_not_configured` | Server dependency or secret unavailable |

---

## Endpoint Reference (59 Routes)

### 1. Health & Readiness (`2` routes)
- `GET /health` — Public liveness probe (`{"status": "ok"}`).
- `GET /ready` — Public readiness probe verifying PostgreSQL connectivity via `SELECT 1` (`200 {"status": "ready"}` or `503`).

### 2. Auth & Profile (`10` routes)
- `POST /api/auth/signup` — Register user (Argon2id, canonical Gmail dedupe) and return `AuthTokenResponse` (`201`). Rate-limited.
- `POST /api/auth/login` — Email/password login returning `AuthTokenResponse`. Password verified before revealing account status. Rate-limited.
- `POST /api/auth/refresh` — Rotate refresh token; revokes entire token family on reuse detection. Rate-limited.
- `POST /api/auth/logout` — Idempotently revoke a single refresh token. Rate-limited.
- `POST /api/auth/logout-all` — Authenticated; revokes all active refresh tokens for the user.
- `POST /api/auth/change-password` — Authenticated; verifies `current_password`, updates Argon2id hash, revokes all prior refresh tokens, and issues a fresh session. Rate-limited.
- `POST /api/auth/forgot-password` — Invalidates prior unused reset tokens and sends a single-use reset link without enumerating users. Rate-limited.
- `POST /api/auth/reset-password` — Consumes single-use reset token, updates password, and revokes all refresh tokens. Rate-limited.
- `GET /api/auth/me` — Return active authenticated user's public profile.
- `PATCH /api/auth/me` — Update `full_name` (and `account_type`/`country`/`category` prior to onboarding).

### 3. Meta & Public FX (`11` routes)
- `GET /api/meta/config` — Public runtime defaults (`default_settlement_*`, `default_payout_*`, `is_sandbox`, `enable_sandbox_tools`).
- `GET /api/meta/categories` — Onboarding categories (`account_type=individual|business`, `next`). TTL-cached.
- `GET /api/meta/countries` — Supported countries. TTL-cached.
- `GET /api/meta/countries/{country}/subdivisions` — States/provinces for 2-letter ISO code. TTL-cached.
- `GET /api/meta/channels` — Payment channels (`only_available=false` default; optional Bearer JWT injects `Due-Account-Id`; public catalog TTL-cached).
- `GET /api/meta/schemas` — Supported recipient schemas (requires active authenticated user; TTL-cached).
- `GET /api/meta/banks` — All 11 canonical bank rail specs & compliance notes.
- `GET /api/meta/banks/{schema}` — Single bank rail spec by schema identifier.
- `GET /api/meta/institutions/{country}/{schema}` — Financial institutions scoped to user's Due account (`require_due_account`).
- `GET /api/fx/markets` — Public FX markets and ask rates. TTL-cached (30s).
- `POST /api/fx/quote` — Create 30-second executable FX quote (`currency_in`, `currency_out`, exactly one of `amount_in` / `amount_out`).

### 4. Onboarding — Individual KYC & Business KYB (`4` routes)
- `GET /api/onboarding/status` — Pure PostgreSQL read of onboarding, KYC, ToS, `tos_url`, and open compliance task count.
- `POST /api/onboarding/account` — Idempotently create/resume Due account (`externalId = user.id`), persist profile, and return `tos_url` + `kyc_url`. Redirect URLs validated against allowed origins in `live` mode.
- `POST /api/onboarding/tos/link` — Return hosted ToS URL (syncing from Due if missing locally; redirect origin validated in `live` mode).
- `POST /api/onboarding/kyc/link` — Mint a fresh hosted Sumsub KYC link (`409 kyc_already_approved` if approved).

### 5. Compliance — Endorsements, Tasks, Submissions & RFIs (`5` routes)
- `GET /api/compliance/tasks` — Pure PostgreSQL read of open compliance submissions/RFIs and endorsements.
- `GET /api/compliance/endorsements` — Pure PostgreSQL read of stored endorsements.
- `POST /api/compliance/endorsements/{code}` — Request a Due channel endorsement (requires approved base KYC) and persist returned RFIs/submissions.
- `POST /api/compliance/submissions/{submission_id}/link` — Mint hosted submission or `sumsub_video_id` link for an owned submission.
- `POST /api/compliance/rfi/{rfi_id}/link` — Mint hosted session link for an owned Information Request.

### 6. Wallets — External Self-Custody (`5` routes)
- `GET /api/wallets` — Pure PostgreSQL list of owned external wallets (enforces active profile).
- `POST /api/wallets/external` — Idempotently link an EVM or Starknet wallet to Due (`require_verified_user`), optionally promoting to primary.
- `GET /api/wallets/{wallet_id}/balance` — Live on-chain balances via Due `/v1/wallets/{due_wallet_id}/balance`.
- `PATCH /api/wallets/{wallet_id}/primary` — Atomically promote an existing owned wallet to primary.
- `DELETE /api/wallets/{wallet_id}` — Remove an owned wallet and auto-promote the oldest remaining wallet if it was primary.

### 7. Virtual Accounts (`4` routes)
- `GET /api/virtual-accounts` — Pure PostgreSQL list of user virtual accounts (`require_due_account`).
- `POST /api/virtual-accounts` — Idempotently provision a static fiat virtual account linked to a wallet (`require_verified_user`), enforcing rail eligibility, channel availability, and endorsements.
- `GET /api/virtual-accounts/{account_id}` — Pure PostgreSQL lookup of a single owned virtual account.
- `GET /api/virtual-accounts/{account_id}/micro-deposits` — Live micro-deposit transactions via Due `/v1/transactions?virtualAccountId=...`.

### 8. Recipients (`4` routes)
- `GET /api/recipients` — Pure PostgreSQL list of active recipients.
- `POST /api/recipients` — Validate bank rail fields, create recipient on Due, and persist locally (`require_verified_user`).
- `GET /api/recipients/{recipient_id}` — Pure PostgreSQL lookup of an owned recipient.
- `DELETE /api/recipients/{recipient_id}` — Delete recipient on Due and soft-deactivate (`is_active=false`) locally.

### 9. Transfers (`7` routes)
- `POST /api/transfers/estimate` — Non-binding fee/rate estimate (`require_due_account`, injects per-user `app_fee_bps`).
- `POST /api/transfers/quote` — Executable signed quote JWT (`require_verified_user`, injects per-user `app_fee_bps`).
- `POST /api/transfers` — Serialized per-user idempotent transfer execution (`external_id` deduplicated, `MAX_TRANSFER_USD` & 24h rolling `DAILY_TRANSFER_LIMIT_USD` enforced under advisory lock). Execution modes: `funding_address`, `fiat_instructions`, `idempotent_replay`. Returns `201`.
- `GET /api/transfers` — Pure PostgreSQL list with optional query params: `limit` (`1..500`, default `200`), `offset` (`>=0`), `direction` (`in|out`), `status`.
- `GET /api/transfers/{transfer_id}` — Pure PostgreSQL lookup of an owned transfer.
- `POST /api/transfers/{transfer_id}/funding-address` — Fetch one-time crypto funding address (re-enforces limits).
- `GET /api/transfers/{transfer_id}/information-requests` — Fetch and persist compliance RFIs attached to a transfer.

### 10. Webhooks (`1` route)
- `POST /api/webhooks/due` — Ed25519 verified over raw body (max 1 MiB), atomically deduplicated on `event.id` via `webhook_events`, newer-wins timestamp guards, handles all 8 official Due events (`bp.kyc.status_changed`, `bp.tos_accepted`, `transfers.kyc.submission.status_changed`, `information_request.updated`, `endorsement.status_changed`, `virtual_account.updated`, `transfer.status_changed`, `transaction.confirmed` including standalone `txn_*` deposits).

### 11. Sandbox Tools (`3` routes — Non-live Sandbox Only)
Returns `404` unless `ENABLE_SANDBOX_TOOLS=true` and `DUE_API_URL` points to sandbox (always disabled in `live`):
- `POST /api/dev/kyc/approve`
- `POST /api/dev/kyc/reject`
- `POST /api/dev/payin`

### 12. Admin (`3` routes — `X-Admin-Key`)
- `GET /api/admin/users` — List/search users (`search`, `limit`, `offset`) with `defaults.app_fee_bps` and per-user `effective_app_fee_bps`.
- `PATCH /api/admin/users/{user_id}/fees` — Set or reset (`null`) per-user `app_fee_bps`.
- `PATCH /api/admin/users/{user_id}/status` — Set `status` to `active` or `deactivated` (revokes all active refresh tokens immediately on deactivation).
