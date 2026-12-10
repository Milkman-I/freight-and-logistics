# 04 — Virtual Accounts

> Covers dedicated receiving bank details (`static_deposit`) that automatically convert incoming fiat deposits into target currencies/settlements. All routes require `Due-Account-Id`.

---

## 1. Endpoints (`/v1/virtual-accounts`)

| Action | Method & Path | Notes |
| --- | --- | --- |
| Create virtual account | `POST /v1/virtual-accounts` | Provision receiving details for a currency/rail |
| Get virtual account | `GET /v1/virtual-accounts` | Retrieve virtual account |
| Get by key | `GET /v1/virtual-accounts/{key}` | Retrieve specific virtual account by key |
| Update by key | `POST /v1/virtual-accounts/{key}` | Update virtual account settings |
| List virtual accounts | `GET /v1/virtual-accounts/list` | List all virtual accounts for the account |

---

## 2. Supported Virtual Account Currencies & Endorsements

| Currency | Rails (`API rail`) | Pay-ins | Account Details | Endorsement Required |
| --- | --- | --- | --- | --- |
| **USD** | ACH / Wire (`ach` / `wire`) | 1st/3rd party | Named | `usd_pr_bank_v1` |
| **USD** | SWIFT (`swift`) | 1st/3rd party | Named | `usd_pr_bank_v1` |
| **EUR** | SEPA / SEPA Instant (`sepa`) | 1st/3rd party | Named (with endorsement) | `eur_va_named_v1` |
| **GBP** | Faster Payments (`fp`) | 1st party only | Named | `gbp_bank_v1` |
| **AED** | Local transfer (`mena_local`) | 1st/3rd party | Named | `aed_bank_v1` |
| **BRL** | PIX (`brl_pix`) | 1st (BR) / 1st&3rd (non-BR) | QR / Pix-key | `brl_bank_v1` |
| **AUD** | NPP Local Wire (`aud_local`) | 1st party only | Due-Named | `aud_bank_v1` |
| **CHF** | SIC ACH / RTGS (`chf_sic_ach` / `chf_sic_rtgs`) | 1st party only | Due-Named | `chf_bank_v1` |
| **MXN / NGN** | Local rails | See `GET /v1/channels` | Varies | Check `GET /v1/channels` |

*Note: Receiving funds through a virtual account (`static_deposit`) does not imply a separate `deposit` channel exists.*

---

## 3. Rendering Details & Micro-Deposits

- **Rendering VA Details:** Follow the `Virtual Account Details Rendering` guide to display routing numbers, IBANs, sort codes, BICs, or PIX keys cleanly based on rail schema.
- **Checking Micro-Deposits:** To verify whether a virtual account has received micro-deposits (e.g., for Plaid/bank linking), filter `GET /v1/transactions` using the virtual account ID.

---

## 4. Common Virtual Account Errors
- `400 err_endorsement_required` — Request and complete the required endorsement first.
- `400 err_virtual_account_deactivated` — Virtual account is inactive.
- `400 err_channel_virtual_account_closure_unsupported` — Closure not supported on this channel.
