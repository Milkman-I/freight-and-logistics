# Due Network API — AI Agent Documentation Index

> **Purpose:** Modular, token-efficient reference for AI coding agents integrating the Due Network API (`https://due.readme.io/docs/`). Load only the module(s) relevant to your task.

---

## 1. Quick-Start Context (Read First)

| Surface | Sandbox URL | Production URL | Auth |
| --- | --- | --- | --- |
| **Main API (`/v1`)** | `https://api.sandbox.due.network` | `https://api.due.network` | `Authorization: Bearer dk_...` |
| **FX API (`/fx`)** | `https://api.sandbox.due.network/fx` | `https://api.due.network/fx` | None (read-only, rate-limited) |
| **Dashboard / Hosted** | `https://app.sandbox.due.network` | `https://app.due.network` | Session / Hosted links |
| **Sandbox Dev Tools** | `https://dev.sandbox.due.network` | *N/A* | Sandbox only |

### Required Scoping Headers
- **`Authorization: Bearer dk_...`** — Required on all `/v1` endpoints.
- **`Due-Account-Id: <accountId>`** — Required on account-scoped `/v1` routes when acting as a platform (KYC, recipients, virtual accounts, wallets, webhook endpoints, transfer creation/quotes/estimates). Optional on list routes (`GET /v1/transfers`, `GET /v1/channels`, `GET /v1/transactions`, `GET /v1/information_requests`).
- **`Due-Delegated-User-Id: <userId>`** — Required to scope `/v1/vaults` calls to a delegated user.

---

## 2. Module Router (Which File to Read)

| File | Load When Working On... | Key Endpoints Covered |
| --- | --- | --- |
| [01-auth-accounts-tos.md](./01-auth-accounts-tos.md) | API keys, sub-account creation, feature flags, ToS acceptance, delegated users, employees, error handling | `/v1/api_keys`, `/v1/accounts`, `/v1/feature_flags`, `/v1/tos`, `/v1/delegated_users`, `/v1/employees` |
| [02-kyc-kyb-compliance.md](./02-kyc-kyb-compliance.md) | Individual KYC, Business KYB, Sumsub sharing, hosted KYC links, channel endorsements, RFIs, EDDs | `/v1/kyc`, `/v1/kyc/submissions/*`, `/v1/kyc/endorsements/*`, `/v1/information_requests` |
| [03-transfers-rails-fx.md](./03-transfers-rails-fx.md) | Channels, recipients, quotes, on-ramps, off-ramps, cross-border fiat, stablecoin swaps, transfer intents, QR payments, FX rates, fees | `/v1/channels`, `/v1/recipients`, `/v1/transfers/*`, `/v1/transfer-intents/*`, `/v1/token-transfers/*`, `/fx/*` |
| [04-virtual-accounts.md](./04-virtual-accounts.md) | Virtual receiving accounts (USD, EUR, GBP, AED, BRL, AUD, etc.), rendering details, micro-deposit checks | `/v1/virtual-accounts`, `/v1/virtual-accounts/{key}`, `/v1/transactions` |
| [05-wallets-vaults-signing.md](./05-wallets-vaults-signing.md) | External wallet linking, Due MPC Wallets (DFNS), passkeys/credentials, transaction signing, Privy & Kernel v3 | `/v1/wallets`, `/v1/vaults/*` |
| [06-webhooks-and-sandbox.md](./06-webhooks-and-sandbox.md) | Webhook registration, event payloads, Ed25519 signature verification, sandbox simulation & stubbing | `/v1/webhook-endpoints/*`, `/v1/webhook-events`, `/dev/*` |
| [07-end-to-end-playbooks.md](./07-end-to-end-playbooks.md) | Step-by-step execution flows: Onboarding (Account + ToS), KYC/KYB, Quotes (Public FX, Estimate, Transfer), Virtual Accounts, Transfers | All core onboarding, quoting, VA, and transfer endpoints |
| [08-official-docs-links.md](./08-official-docs-links.md) | Direct URLs (and raw `.md` links) to every official `due.readme.io` Guide, API Reference endpoint, and Changelog | Full official docs index |

---

## 3. Standard End-to-End Integration Sequence

1. **Create Account:** `POST /v1/accounts` (individual or business) -> save `id` (`acct_...`) and `tos` object.
2. **Accept ToS:** Redirect to `tos.link` (hosted) OR call `POST /v1/tos/{token}` with user's `ipAddress` (manual).
3. **Complete KYC/KYB:** `POST /v1/kyc` or `POST /v1/kyc/session` (or Sumsub sharing `POST /v1/kyc/sharing/sumsub`). Wait for `kyc.status_changed` -> `approved`.
4. **Request Endorsements (if needed):** e.g., `POST /v1/kyc/endorsements/{code}` for gated virtual accounts (`usd_pr_bank_v1`, `eur_va_named_v1`, `gbp_bank_v1`, `aud_bank_v1`, `brl_bank_v1`, `aed_bank_v1`).
5. **Link or Create Wallet:** `POST /v1/wallets` (external) or `POST /v1/vaults` (Due MPC wallet).
6. **Discover Channels:** `GET /v1/channels` (authoritative list of enabled rails, limits, fees, and schemas).
7. **Move Money:**
   - **Static Receiving:** `POST /v1/virtual-accounts` -> display bank details -> listen for `transfer.status_changed`.
   - **Explicit Transfer:** `POST /v1/recipients` -> `POST /v1/transfers/quote` -> `POST /v1/transfers` -> fund/sign -> listen for `transfer.status_changed`.

---

## 4. Critical Agent Guardrails

- **Always check `GET /v1/channels` dynamically:** Do not hardcode rail availability or limits; availability depends on the account's country, KYC status, endorsements, and feature flags.
- **Match errors on `code` / `dueCode`:** Never parse human-readable `message` strings. Always log `requestId`.
- **Idempotency / External IDs:** Use `externalId` on accounts and transfers to prevent duplicates (conflicts return HTTP `409`).
- **Webhook Deduplication & Security:** Deduplicate on `event.id` (unchanged across retries). Verify Ed25519 signatures using the endpoint's public key.
- **Sandbox vs Production:** Never call `https://dev.sandbox.due.network` or `/dev/*` endpoints in production. In sandbox, `POST /v1/kyc/session` returns a Due sandbox link, not a real Sumsub SDK token.
