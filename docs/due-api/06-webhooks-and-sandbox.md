# 06 — Webhooks & Sandbox Configuration

> Covers webhook endpoint management, event envelope, Ed25519 signature verification, and sandbox simulation endpoints.

---

## 1. Webhook Endpoints (`/v1/webhook_endpoints`)

Requires `Due-Account-Id` when scoping to a sub-account. For platform accounts, platform-level webhook endpoints receive events for all sub-accounts.

| Action | Method & Path |
| --- | --- |
| List available event types | `GET /v1/webhook_endpoints/events` |
| List webhook endpoints | `GET /v1/webhook_endpoints` |
| Create webhook endpoint | `POST /v1/webhook_endpoints` |
| Update webhook endpoint | `POST /v1/webhook_endpoints/{webhookId}` |
| Delete webhook endpoint | `DELETE /v1/webhook_endpoints/{webhookId}` |
| List endpoint delivery events | `GET /v1/webhook_endpoints/{webhookId}/events` |
| Retry failed delivery | `POST /v1/webhook_endpoints/{webhookId}/events/{eventId}/retry` |

---

## 2. Webhook Payload & Delivery Rules

Every webhook `POST` uses this JSON envelope:
```json
{
  "id": "whe_...",
  "type": "transfer.status_changed",
  "data": {},
  "occurredAt": "2026-11-19T10:00:00Z",
  "attemptedAt": "2026-11-19T10:00:01Z"
}
```
- **Deduplication:** Always deduplicate on `id` (`whe_...`). It stays identical across manual retries; `attemptedAt` changes per attempt.
- **5-Second Timeout & 64-Event Queue:** Respond with `2xx` within **5 seconds** (no redirects). Each endpoint holds up to **64 pending deliveries** before failing with `webhook endpoint queue full`.
- **No Automatic Retries:** Due sends each event once and does **not** automatically retry failed deliveries — poll `GET /v1/webhook_endpoints/{webhookId}/events` and call `POST /v1/webhook_endpoints/{webhookId}/events/{eventId}/retry`.
- **Official Active Event Types (`8` events):**
  - `bp.kyc.status_changed` — `data` is the account (`data.id`, `data.kyc.status`: `pending`, `resubmission_required`, `manual_review`, `passed`, `failed`).
  - `bp.tos_accepted` — `data` is the account including `tos`.
  - `transfers.kyc.submission.status_changed` — `data` is the KYC submission (`open`, `processing`, `completed`). Replaces deprecated `transfers.kyc.submission.created`.
  - `information_request.updated` — `data` is the RFI (`requested`, `on_review`, `approved`, `rejected`, `expired`).
  - `endorsement.status_changed` — `data` wraps `{ "endorsement": { ... } }`.
  - `virtual_account.updated` — `data` is the virtual account (sent when issued or deactivated).
  - `transfer.status_changed` — `data` is the full transfer object. **Caveat:** Due does **not** send a webhook when a transfer becomes `expired`; sweep local `awaiting_funds` transfers past `expires_at` via `GET /v1/transfers/{id}`.
  - `transaction.confirmed` — `data` is the confirmed transaction object.

---

## 3. Ed25519 Signature Verification

Verify every incoming webhook using the endpoint's **Ed25519 public key** (PEM / PKIX format) before trusting the payload. Due does not publish fixed source IPs for allowlisting.
- Read the `X-Webhook-Signature` header (hex-encoded Ed25519 signature).
- Verify against the exact raw request body bytes using Ed25519 with the endpoint's public key.
- Reject requests with invalid or missing signatures with HTTP `401`.

---

## 4. Sandbox Testing & Simulation (`/dev/*`)

**Base URLs:** `https://api.sandbox.due.network` (API), `https://app.sandbox.due.network` (Dashboard).

### Key Sandbox Differences
- **KYC/KYB:** Sumsub is stubbed in sandbox. `POST /v1/kyc/session` does **not** return a usable Sumsub SDK token; its link opens Due's sandbox KYC page where you can manually approve or simulate review events. (Sumsub KYC sharing still uses Sumsub's sandbox.)
- **Missing Simulations:** There is no sandbox tool to force a transfer into `failed` or refund statuses.

### Sandbox Simulation Endpoints
| Action | Method & Path | Notes |
| --- | --- | --- |
| Approve KYC/KYB applicant | `POST /dev/sumsub/applicants/{accountId}/approve` | Marks sandbox applicant as `approved` without Sumsub |
| Simulate incoming pay-in | `POST /dev/payin` | Simulates fiat pay-in for sandbox testing |

> **Guardrail:** Never reference `dev.sandbox.due.network` or `/dev/*` routes in production code.
