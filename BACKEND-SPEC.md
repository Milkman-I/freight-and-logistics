# F&L Backend Architecture Specification (FastAPI + PostgreSQL + Due Network)

> **Status:** Active production specification
> **Scope:** Python 3.12+ (FastAPI) backend in `backend/` paired with Native PostgreSQL 15+ (SQLAlchemy 2.0 + Alembic) and Due Network (`/v1` & `/fx`) for KYC/KYB onboarding, external wallets, virtual accounts, cross-border transfers, Ed25519 webhooks, and background self-healing.

---

## 1. Architecture Overview

```text
┌──────────────────────┐       HTTPS + HS256 JWT          ┌───────────────────────────────┐
│  React SPA / Mobile  │ ───────────────────────────────▶ │  FastAPI Backend (backend/)   │
│  (frontend/, mobile/)│ ◀─────────────────────────────── │  • Native JWT + Argon2id auth │
│  • Pure DB reads     │                                  │  • Enforces limits & scoping  │
│  • Hosted KYC/ToS    │                                  │  • Receives Ed25519 webhooks  │
└──────────────────────┘                                  │  • Reconciliation & drift job │
                                                          └───────┬───────────────┬───────┘
                                                                  │               │
                                                  SQLAlchemy 2.0  │               │ HTTPS + dk_ Key
                                                  (asyncpg)       │               │ + Due-Account-Id
                                                                  ▼               ▼
                                                          ┌──────────────┐ ┌──────────────────────┐
                                                          │ PostgreSQL   │ │ Due Network API      │
                                                          │ (Alembic)    │ │ • /v1 (Accounts, KYC,│
                                                          │ 11 tables    │ │   VAs, Wallets, Txs) │
                                                          └──────────────┘ │ • /fx (Public FX)    │
                                                                           └──────────────────────┘
```

---

## 2. Core Design Decisions

| Area | Decision |
| --- | --- |
| **Backend Stack** | Python 3.12+, FastAPI, SQLAlchemy 2.0 (`asyncpg`), Alembic migrations (`0001_initial_schema`, `0002_webhooks_event_ts`). |
| **Authentication** | Native email/password auth with Argon2id hashing (`pwdlib`), HS256 access JWTs, rotating refresh tokens with family revocation, and single-use password reset tokens. |
| **Due API Client** | 2-layer client in `backend/app/clients/due/`: `DueHttp` (clean `.get/.post/.put/.patch/.delete/.paginate` verbs, 429 backoff, error mapping) + typed domain namespaces (`accounts`, `kyc`, `wallets`, `virtual_accounts`, `recipients`, `transfers`, `webhooks`, `meta`, `fx`, `sandbox`). |
| **Real-Time Sync** | `POST /api/webhooks/due` verifies Ed25519 `X-Webhook-Signature` over exact raw bytes, deduplicates on envelope `id` in `webhook_events`, enforces newer-wins timestamps, and updates PostgreSQL directly for all 8 official Due events. |
| **Self-Healing** | Background `ReconciliationService` (startup catch-up + every 5m) retries failed Due webhook deliveries and sweeps expired `awaiting_funds` transfers. Background `DriftCheckService` (every 30m) compares all Due-backed entities against Due and auto-heals any drift. |
| **User Reads** | All user `GET` endpoints read purely from PostgreSQL with no `?sync=true` or `?refresh=true` parameters. |
| **Monetary Precision** | All amounts, fees, FX rates, and USD limits use `Decimal` backed by SQL `NUMERIC`. |

---

## 3. PostgreSQL Schema (`backend/app/db/models.py`)

Managed exclusively via Alembic (`alembic upgrade head`):

1. `profiles` — User identity, `canonical_email`, Argon2id `password_hash`, `due_account_id`, `kyc_status`, `tos_status`, `last_kyc_event_at`, `last_tos_event_at`, `app_fee_bps`, `status`.
2. `refresh_tokens` — Rotating SHA-256 hashed refresh tokens with `family_id` reuse detection.
3. `password_reset_tokens` — Single-use hashed password reset tokens.
4. `wallets` — User external EVM/Starknet wallets (`due_wallet_id`, `is_primary` partial unique index).
5. `endorsements` — Per-rail compliance endorsement statuses with `source_updated_at`.
6. `information_requests` — Due RFIs with `source_updated_at`.
7. `compliance_submissions` — Hosted compliance submissions with monotonic status progression and `source_updated_at`.
8. `virtual_accounts` — Static fiat receiving accounts with `source_updated_at`.
9. `recipients` — Payout recipients (soft-deactivated via `is_active`).
10. `transfers` — Inbound/outbound transfer ledger with `external_id` idempotency, `usd_equivalent`, `expires_at`, and `source_updated_at`.
11. `webhook_events` — Inbound Due webhook audit & deduplication log (`provider_event_id` unique).

---

## 4. Reference Docs

- Full route contracts: [BACKEND-API.md](BACKEND-API.md)
- Coding style & verification commands: [backend/CODING_STYLE.md](backend/CODING_STYLE.md)
- Due webhooks & sandbox guide: [docs/due-api/06-webhooks-and-sandbox.md](docs/due-api/06-webhooks-and-sandbox.md)
