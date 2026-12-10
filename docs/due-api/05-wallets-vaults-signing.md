# 05 — Wallets, Due MPC Vaults & Signing

> Covers external wallet linking, DFNS-hosted Due MPC Wallets (`/v1/vaults`), passkey credentials, signing patterns, and alternative wallets (Privy, Kernel v3).

---

## 1. Account Wallets (`/v1/wallets`)

Requires `Due-Account-Id`.

| Action | Method & Path |
| --- | --- |
| List linked wallets | `GET /v1/wallets` |
| Link / create wallet on account | `POST /v1/wallets` |
| Get wallet balances | `GET /v1/wallets/{walletId}/balance` |

---

## 2. Due Wallets (DFNS-Hosted MPC Vaults) (`/v1/vaults`)

Use Due Wallets when end-users do not bring their own wallet. Only you (via your registered credential/passkey) can approve signing operations — Due cannot access funds.

### Scope Header
- Pass `Due-Delegated-User-Id: <id>` to scope `/v1/vaults` calls to a delegated user (created via `POST /v1/delegated-users`).

### Setup & Lifecycle Workflow
1. **Init First Passkey (One-time per user):**
   - `POST /v1/vaults/credentials/init` — Creates Vault user (`platform_id` or `user_id`) and registers first credential/passkey.
2. **Manage Additional Credentials:**
   - `POST /v1/vaults/credentials` — Register new passkey.
   - `GET /v1/vaults/credentials` — List passkeys.
   - `POST /v1/vaults/credentials/approve` — Approve a passkey.
   - `POST /v1/vaults/credentials/deactivate` — Deactivate a passkey.
3. **Create MPC Vault Wallet:**
   - `POST /v1/vaults` — Creates a new EVM-type MPC vault wallet.
4. **Link Wallet to Due Account:**
   - `POST /v1/wallets` — Links the created vault wallet address to the `Due-Account-Id`.
5. **Sign Payloads:**
   - `POST /v1/vaults/sign` — Signs an arbitrary message or Due transfer-intent signable using the passkey.

---

## 3. Alternative Wallets & Signing Patterns

When executing crypto transfers (`POST /v1/transfer-intents` -> `POST /v1/transfer-intents/submit`):
- **Due Vault:** Sign via `POST /v1/vaults/sign`.
- **Privy:** Sign Due signables using Privy embedded/server wallets (see `Sign with Privy` guide).
- **Kernel v3 Smart Accounts:** Sign Due signables from ERC-4337 Kernel v3 smart accounts (see `Signing Due Signables from Kernel v3 Smart Accounts` guide).
- **Standard EOA:** Sign EIP-712 / personal_sign payloads directly and submit via `POST /v1/transfer-intents/submit`.
