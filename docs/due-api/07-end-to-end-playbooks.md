# 07 — End-to-End Agent Playbooks

> Step-by-step execution playbooks for AI agents: Onboarding (Account + ToS), KYC/KYB, Fetching Quotes (Public FX, Estimate-Only, Transfer Quote), Creating Virtual Accounts, and Executing Transfers.

---

## Playbook 1: Onboarding (Create Account + Accept ToS)

### Step 1.1 — Create Account
```http
POST /v1/accounts
Authorization: Bearer dk_...
Content-Type: application/json
```
```json
{
  "type": "individual",
  "email": "user@example.com",
  "name": "Jane Doe",
  "country": "US",
  "externalId": "user_12345"
}
```
*(Use `"type": "business"` for companies. Always pass `externalId` to prevent duplicates.)*

**Save from response:**
- `id` (`acct_...`) -> pass as `Due-Account-Id: acct_...` on all subsequent account-scoped calls.
- `tos.token` and `tos.link` -> needed for Step 1.2.

### Step 1.2 — Accept Terms of Service (Required Before Transacting)
Accounts with `tos.status === "pending"` cannot transact (`422 err_tos_not_accepted`).

- **Option A — Due-Hosted (Recommended):** Redirect user to `https://app.due.network{tos.link}` (or `https://app.sandbox.due.network{tos.link}`).
- **Option B — Manual API:** Show `tos.documentLinks.tos` & `tos.documentLinks.privacyPolicy`, capture the user's real IP, and submit:
```http
POST /v1/tos/{tos.token}
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
```json
{
  "ipAddress": "203.0.113.42"
}
```

---

## Playbook 2: Complete KYC / KYB (and Endorsements)

All `/v1/kyc*` calls require `Authorization: Bearer dk_...` and `Due-Account-Id: acct_...`.

### Step 2.1 — Choose KYC Flow
- **Hosted / Standard KYC/KYB:**
  1. `POST /v1/kyc` (initiates standard KYC/KYB) or `POST /v1/kyc/session` (creates access session + link).
  2. Redirect user to the returned link (in production this opens Sumsub; in sandbox it opens Due's stub approval page).
- **Sumsub Sharing (if user is already verified on your Sumsub account):**
  - `POST /v1/kyc/sharing/sumsub` — Imports verified applicant data directly.
- **Granular API Submission (custom UI / KYB / RFIs):**
  - `GET /v1/kyc/submissions` -> submit `POST /v1/kyc/submissions/{submissionId}/info`, `/documents`, `/questionnaires`, `/applicants`, `/relations`, `/agreements` -> `POST /v1/kyc/submissions/{submissionId}/complete`.

### Step 2.2 — Wait for Approval
- Listen for `kyc.status_changed` webhook (`approved`, `resubmission_required`, `manual_review`, `rejected`), or poll `GET /v1/accounts/{accountId}` / `GET /v1/kyc`.
- **Sandbox Shortcut:** Approve immediately without UI:
  ```http
  POST https://api.sandbox.due.network/dev/sumsub/applicants/{accountId}/approve
  Authorization: Bearer dk_...
  ```

### Step 2.3 — Request Channel Endorsements (If Needed for Virtual Accounts)
If you need gated virtual accounts (e.g., USD `usd_pr_bank_v1`, EUR named `eur_va_named_v1`, GBP `gbp_bank_v1`, AUD `aud_bank_v1`, BRL `brl_bank_v1`, AED `aed_bank_v1`):
```http
POST /v1/kyc/endorsements/{code}
Authorization: Bearer dk_...
Due-Account-Id: acct_...
```
If the response returns a `submissionId`, complete it via `/v1/kyc/submissions/{submissionId}/*` or a hosted submission link, and wait for `endorsement.status_changed`.

---

## Playbook 3: Fetching Quotes (All 3 Modes)

Choose the right endpoint depending on whether you need **public FX rates**, a **non-binding transfer estimate**, or an **executable transfer quote**:

| Mode | Endpoint | Auth & Headers | Rate Limit / TTL | Use When... |
| --- | --- | --- | --- | --- |
| **1. Public FX Quote** | `POST /fx/quote` (or `GET /fx/markets/*`) | **No Auth** | `100/min` (indicative) | Showing live FX rates on a public landing page or calculator without an account |
| **2. Estimate Only (No Transfer)** | `POST /v1/transfers/estimate` | `Bearer dk_...` + `Due-Account-Id` | Non-binding | Previewing exact rail fees + FX for an account before committing |
| **3. Executable Transfer Quote** | `POST /v1/transfers/quote` | `Bearer dk_...` + `Due-Account-Id` | **2-minute TTL**, locked | Ready to create a transfer (`POST /v1/transfers`) |

### Mode 1: Public FX Quotes (No Auth Required)
- **List markets:** `GET https://api.due.network/fx/markets` (`60/min`)
- **Get pair rate:** `GET https://api.due.network/fx/markets/USD/EUR` (`120/min`)
- **Get history:** `GET https://api.due.network/fx/markets/USD/EUR/history` (`30/min`)
- **Create indicative FX quote:**
```http
POST https://api.due.network/fx/quote
Content-Type: application/json
```
```json
{
  "currencyIn": "USD",
  "currencyOut": "EUR",
  "amountIn": "1000.00"
}
```
*(Specify `amountIn` OR `amountOut`.)*

### Mode 2: Estimated Quote Without Transfer (`POST /v1/transfers/estimate`)
Estimates total cost, rail fees, and output amount **without** creating a locked quote or transfer.
```http
POST /v1/transfers/estimate
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
```json
{
  "source": {
    "rail": "ach",
    "currency": "USD",
    "amount": "1000.00"
  },
  "destination": {
    "rail": "base",
    "currency": "USDC",
    "amount": "0"
  }
}
```

### Mode 3: Executable Quote for Transfer (`POST /v1/transfers/quote`)
Creates a **time-bound quote (expires in 2 minutes)** required by `POST /v1/transfers`.
- Provide `amount` on **either** `source` OR `destination` (set the other to `"0"`).
- Optional platform markup: set `applicationFeeAmount` or `applicationFeeBps` on **one** side only (cannot exceed Due's fee).
```http
POST /v1/transfers/quote
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
```json
{
  "source": {
    "rail": "ach",
    "currency": "USD",
    "amount": "1000.00"
  },
  "destination": {
    "rail": "base",
    "currency": "USDC",
    "amount": "0"
  }
}
```
**Save from response:** `id` (or `quoteId` / `token`) to pass into `POST /v1/transfers` within 2 minutes.

---

## Playbook 4: Create a Virtual Account (`static_deposit`)

Virtual accounts give a customer persistent receiving details (e.g., USD ACH/Wire, EUR IBAN, GBP Faster Payments) that auto-convert deposits to their settlement destination (e.g., `USDC` on `base`, or another fiat recipient).

### Step 4.1 — Verify Prerequisites
1. Account has `tos.status === "accepted"` and `kyc` is `approved`.
2. Required endorsement is approved (e.g., `usd_pr_bank_v1` for USD, `eur_va_named_v1` for named EUR).
3. `GET /v1/channels` shows `type: "static_deposit"` enabled for the source rail/currency.

### Step 4.2 — Create Virtual Account
```http
POST /v1/virtual_accounts
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
- Specify source (`rail`, `currency`) and destination (`rail`, `currency`, and destination wallet address or recipient ID).
- **Save from response:** Virtual account `id` / `key` and bank receiving details (account number, routing number, IBAN, BIC, or PIX key).

### Step 4.3 — Monitor Incoming Deposits
- Listen for `transfer.status_changed` webhooks (each deposit automatically creates a transfer).
- To check micro-deposits (e.g., bank-link verification), call `GET /v1/transactions` filtered by the virtual account ID.

---

## Playbook 5: Execute a Transfer End-to-End

### Step 5.1 — Discover Enabled Channels
```http
GET /v1/channels
Authorization: Bearer dk_...
Due-Account-Id: acct_...
```
Check `rail`, `currencyCode`, `type` (`deposit` vs `withdrawal`), min/max limits, `railSettings.schemas`, and `purposeCodes`.

### Step 5.2 — Create Recipient (Outbound Transfers Only)
Skip if settling to an internal wallet/on-ramp address; required for `withdrawal` to external bank/mobile-money/crypto recipients.
```http
POST /v1/recipients
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
Use the exact schema name from `railSettings.schemas` (e.g., `bank_us`, `bank_sepa`). Save `recipientId`.

### Step 5.3 — Create Executable Quote
Call `POST /v1/transfers/quote` (see Playbook 3, Mode 3) and save the quote ID.

### Step 5.4 — Create Transfer
```http
POST /v1/transfers
Authorization: Bearer dk_...
Due-Account-Id: acct_...
Content-Type: application/json
```
Pass the quote ID, `recipientId` (if outbound), `externalId` (for idempotency), and `purposeCode` (if required by the channel).

### Step 5.5 — Fund / Sign / Submit
- **Fiat-to-Crypto / Fiat-to-Fiat:** Display the returned fiat funding instructions to the user.
  - *Sandbox test:* Simulate incoming fiat pay-in via `POST /dev/payin`.
- **Crypto-to-Fiat / Stablecoin Swap:**
  - **Address-based funding:** Call `POST /v1/transfers/{id}/funding-address` and send tokens to that address.
  - **Intent-based signing:**
    1. Call `POST /v1/transfers/{id}/transfer-intent` to get the signable payload.
    2. Sign via `POST /v1/vaults/sign` (Due Wallet), Privy, Kernel v3, or EOA.
    3. Submit via `POST /v1/transfer-intents/submit`.

### Step 5.6 — Track Completion
- Listen for `transfer.status_changed` webhooks (deduplicate on `event.id`, verify Ed25519 signature).
- Or poll `GET /v1/transfers/{id}`.
