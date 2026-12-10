# 03 — Transfers, Rails, Recipients, FX & Fees

> Covers channel discovery, recipient schemas, quotes, transfer execution (Fiat->Crypto, Crypto->Fiat, Fiat->Fiat, Stablecoin Swaps), blockchain transfer intents, QR payments, FX API, and fees.

---

## 1. Rails & Channels (`GET /v1/channels`)

Always query `GET /v1/channels` to get the authoritative list of enabled rails, currencies, limits, fees, and required schemas for an account.

- **Channel `type` values:**
  - `deposit` — Time-limited pay-in with a fixed quote.
  - `static_deposit` — Persistent virtual account receiving (no quote needed).
  - `withdrawal` — Outbound payout to external recipient.
- **Channel properties:** `rail`, `currencyCode`, `feeBps`, `feeFixed`, `type`, `kycLevels`, `railSettings` (`speed`, `memoConfig`, `schemas`), `purposeCodes`.

### Supported Networks & Stablecoins
| Network | Supported Tokens |
| --- | --- |
| **Ethereum** | `USDC`, `USDT`, `EURC`, `BRLA` (`USDG` coming soon) |
| **Arbitrum / Polygon** | `USDC`, `USDT` |
| **Base** | `USDC`, `EURC`, `BRLA` |
| **Optimism** | `USDC`, `EURC` |
| **Solana** | `USDC`, `EURC`, `USDT` (`USDG` coming soon) |
| **BNB Chain** | `USDC`, `USDT` |
| **Starknet / Avalanche / Tempo** | `USDC` |
| **Tron / Plasma** | `USDT` |

*Note: `USDT` is not available for EU clients.*

---

## 2. Recipients & Financial Institutions

Required for outbound transfers (`withdrawal`).

| Action | Method & Path |
| --- | --- |
| List financial institutions | `GET /v1/financial-institutions/{country2}/{schema}` |
| Get financial institution | `GET /v1/financial-institutions/{id}` |
| List recipients | `GET /v1/recipients` |
| Create recipient | `POST /v1/recipients` |
| Get recipient | `GET /v1/recipients/{id}` |
| Delete recipient | `DELETE /v1/recipients/{id}` |

*Schemas vary by rail (e.g., `bank_us`, `bank_sepa`, etc. — returned in `railSettings.schemas` from `GET /v1/channels`).*

---

## 3. Universal Transfer Flow (`/v1/transfers`)

1. **Discover Channels:** `GET /v1/channels`
2. **Create Recipient (if outbound):** `POST /v1/recipients`
3. **Estimate or Quote:**
   - `POST /v1/transfers/estimate` — Non-binding cost/outcome estimate.
   - `POST /v1/transfers/quote` — Time-limited executable quote (returns quote token/ID).
4. **Create Transfer:** `POST /v1/transfers` — Pass quote + recipient (and `externalId` for idempotency; `purposeCode` if required by channel).
5. **Fund / Sign / Complete:**
   - **Fiat -> Crypto (On-ramp):** User sends fiat using the returned payment instructions.
   - **Crypto -> Fiat (Off-ramp) / Swaps:**
     - Create funding address if needed: `POST /v1/transfers/{id}/funding-address`
     - OR create & submit a blockchain transfer intent:
       1. `POST /v1/transfers/{id}/transfer-intent` (or standalone `POST /v1/transfer-intents`)
       2. Sign the returned signable payload (via Due Vault, Privy, Kernel v3, or EOA).
       3. `POST /v1/transfer-intents/submit`
   - **Fiat -> Fiat (Cross-border):** Follow returned fiat pay-in instructions; Due settles to recipient rail.
   - **QR Code Payments:** Use inline quotes or matching quote tokens when no amount is encoded in the QR code.
6. **Track:** `GET /v1/transfers/{id}`, `GET /v1/transfers`, `GET /v1/transactions`, and `transfer.status_changed` webhooks.

### Standalone Blockchain Endpoints
| Action | Method & Path |
| --- | --- |
| List token transfers | `GET /v1/token-transfers/{address}` |
| Get token transfer | `GET /v1/token-transfers/{address}/{id}` |
| Create transfer intent | `POST /v1/transfer-intents` |
|Get transfer intent | `GET /v1/transfer-intents/{id}` |
| Submit transfer intent | `POST /v1/transfer-intents/submit` |

---

## 4. FX API (`/fx/*` — No Auth Required)

| Action | Method & Path | Rate Limit |
| --- | --- | --- |
| List all FX markets | `GET /fx/markets` | 60/min |
| Get market pair | `GET /fx/markets/{base}/{quote}` | 120/min |
| Get market history | `GET /fx/markets/{base}/{quote}/history` | 30/min |
| Create indicative FX quote | `POST /fx/quote` | 100/min |

---

## 5. Fees & Common Transfer Errors

- **Fees:** Channels specify `feeBps` + `feeFixed`. Platforms can configure application-fee markups or subsidies (invoiced monthly where applicable).
- **Common Errors:**
  - `400 err_channel_not_found` / `err_channel_restricted`
  - `400 err_quote_limit_below_minimum` / `err_quote_limit_below_fee` / `err_quote_limit_exceeded`
  - `400 err_purpose_required` — Missing required `purposeCode`
  - `403 err_aml_risk_score_hit` — Blocked by AML risk check
  - `409 err_transfer_external_id_exists` — Duplicate `externalId`
