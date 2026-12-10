# 01 — Auth, Accounts, Feature Flags & ToS

> Covers authentication, multi-tenant scoping, API key management, account CRUD, feature flags, delegated users, employees, Terms of Service (ToS), and error handling.

---

## 1. Authentication & Headers

- **Header:** `Authorization: Bearer dk_...`
- **TOTP Note:** API keys (`dk_...`) do **not** use `Due-Totp-Code` (that header is only for dashboard user sessions).
- **Sub-account Scoping:** `Due-Account-Id: acct_...`
  - **Required** on: KYC/KYB, endorsements, recipients, virtual accounts, wallets, webhook endpoints, transfer creation/quotes/estimates.
  - **Optional** on: `GET /v1/transfers`, `GET /v1/channels`, `GET /v1/transactions`, `GET /v1/information_requests`.
- **Delegated User Scoping:** `Due-Delegated-User-Id: <id>` (used on `/v1/vaults` routes).
- **Rate Limits:** `/v1` uses fair-use throttling. On HTTP `429`, retry with exponential backoff.

### Programmatic API Key Management
| Action | Method & Path | Notes |
| --- | --- | --- |
| List keys | `GET /v1/api_keys` | Lists active keys |
| Issue key | `POST /v1/api_keys` | Optional expiry; max 10 keys/account (`err_api_key_limit_reached`) |
| Update key | `POST /v1/api_keys/{id}` | Update metadata/permissions |
| Revoke key | `DELETE /v1/api_keys/{id}` | Immediately invalidates key |

---

## 2. Accounts API (`/v1/accounts`)

Accounts represent end-users (`individual` or `business`) under your platform.

| Action | Method & Path | Notes |
| --- | --- | --- |
| Create account | `POST /v1/accounts` | Returns account object + `tos` object |
| List accounts | `GET /v1/accounts` | Standard list |
| Paginate accounts | `GET /v1/accounts/paginate` | Cursor-based pagination (v1.3.0+) |
| Get account | `GET /v1/accounts/{accountId}` | Includes status history, KYC status, ToS acceptance |
| Update account | `POST /v1/accounts/{accountId}` | Updates settings including `featureFlags` |
| Account categories | `GET /v1/account-categories` | Lists available account categories |
| Account usage | `GET /v1/usage` | Retrieves account usage metrics |

### Feature Flags
- `GET /v1/feature_flags` / `POST /v1/feature_flags` — Manage platform/account-level feature-flag preferences (also configurable per account via `POST /v1/accounts/{accountId}`).
- Invalid flag returns `403 err_invalid_feature_flag`.

---

## 3. Delegated Users & Employees

### Delegated Users (for Vaults / MPC Wallets)
| Action | Method & Path |
| --- | --- |
| List delegated users | `GET /v1/delegated-users` |
| Create delegated user | `POST /v1/delegated-users` |
| Get delegated user | `GET /v1/delegated-users/{id}` |

### Platform Employees & 2FA
| Action | Method & Path |
| --- | --- |
| List employees | `GET /v1/employees` |
| Invite employee | `POST /v1/employees` |
| Get employee | `GET /v1/employees/{id}` |
| Enroll TOTP | `POST /v1/employees/totp` |
| Confirm TOTP | `POST /v1/employees/totp/confirm` |

---

## 4. Terms of Service (ToS) Acceptance

An account **cannot transact** until `tos.status === "accepted"`. Attempting to transact before acceptance returns `422 err_tos_not_accepted`.

When you call `POST /v1/accounts`, the response contains:
```json
{
  "id": "acct_...",
  "tos": {
    "id": "ta_...",
    "entityName": "DUE LTD",
    "status": "pending",
    "link": "/tos/token_1234567890",
    "documentLinks": {
      "tos": "https://link.to/terms_of_service",
      "privacyPolicy": "https://link.to/privacy_policy"
    },
    "acceptedAt": null,
    "token": "token_1234567890"
  }
}
```

### Two Integration Flows
1. **Due-Hosted (Simplest):** Redirect user to `https://app.due.network{tos.link}` (or `app.sandbox.due.network{tos.link}`).
2. **Manual (API):**
   - Display `tos.documentLinks.tos` and `tos.documentLinks.privacyPolicy` to the user.
   - Optional: `GET /v1/tos/{token}` to fetch TOS details.
   - Submit acceptance: `POST /v1/tos/{token}` with the user's real `ipAddress` (missing IP returns `400 err_tos_ip_address_required`).

---

## 5. Error Handling Contract

All API errors follow this structure:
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
- **Match on `code`** (mirrored in `dueCode`).
- **Validation errors (`422 err_validation`):** `data` contains dot-notation field errors (e.g. `{"beneficiaryAddress.street_line_1": "required"}`).
- **Common Auth/Account Errors:**
  - `401 err_unauthorized` — Invalid or missing `dk_` key.
  - `403 err_forbidden` — Action not permitted for this key/account.
  - `409 err_account_external_id_conflict` — Duplicate `externalId`.
  - `422 err_platform_deactivated` — Platform is deactivated.
  - `422 err_api_key_limit_reached` — Max 10 active API keys reached.
