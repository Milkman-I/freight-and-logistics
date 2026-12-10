# 06 — Webhooks & Sandbox Configuration

> Covers webhook endpoint management, event envelope, Ed25519 signature verification, and sandbox simulation endpoints.

---

## 1. Webhook Endpoints (`/v1/webhook-endpoints`)

Requires `Due-Account-Id` when scoping to a sub-account.

| Action | Method & Path |
| --- | --- |
| List available event types | `GET /v1/webhook-events` |
| List webhook endpoints | `GET /v1/webhook-endpoints` |
| Create webhook endpoint | `POST /v1/webhook-endpoints` |
| Update webhook endpoint | `POST /v1/webhook-endpoints/{webhookId}` |
| Delete webhook endpoint | `DELETE /v1/webhook-endpoints/{webhookId}` |
| List endpoint delivery events | `GET /v1/webhook-endpoints/{webhookId}/events` |
| Retry failed delivery | `POST /v1/webhook-endpoints/{webhookId}/events/{eventId}/retry` |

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
- **No Automatic Retries:** Due does **not** automatically retry failed webhook deliveries — use `POST /v1/webhook-endpoints/{webhookId}/events/{eventId}/retry` or poll status endpoints.
- **Key Event Types:**
  - `transfer.status_changed` — `data` is the full transfer object.
  - `kyc.status_changed` — `pending`, `resubmission_required`, `manual_review`, `approved`, `rejected`.
  - `endorsement.status_changed` — `data` wraps `{ "endorsement": { ... } }`.
  - `account.status_changed` / `virtual_account.*` / `information_request.*` — Check `GET /v1/webhook-events` for the full live list.

---

## 3. Ed25519 Signature Verification

Verify every incoming webhook using the endpoint's **Ed25519 public key** (PEM / PKIX format) before trusting the payload.
- Extract the signature header (hex-encoded Ed25519 signature).
- Verify against the raw request body bytes using Ed25519 with the endpoint's public key.
- Reject requests with invalid or missing signatures with HTTP `401`/`403`.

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
