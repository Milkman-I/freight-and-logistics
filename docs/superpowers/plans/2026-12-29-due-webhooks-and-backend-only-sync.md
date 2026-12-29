# Due Webhooks & Backend-Only Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add verified real-time Due Network webhooks + backend reconciliation (missed deliveries & expired transfers), remove all user-triggered `?sync=true` / `?refresh=true` polling from backend user endpoints, and update the frontend to read exclusively from fast backend DB endpoints.

**Architecture:** Due pushes all 8 official webhook events to `POST /api/webhooks/due` (Ed25519 verified over raw bytes, deduplicated on envelope `id`, guarded by newer-wins timestamps, and persisted directly to PostgreSQL in <5s without upstream calls). A lightweight backend `ReconciliationService` background job handles Due's two structural gaps — no automatic webhook retries (`GET /v1/webhook_endpoints/{id}/events` -> `POST .../retry`) and no webhook for `expired` transfers (`expires_at <= now()`). All user-facing `?sync` / `?refresh` parameters and their `if sync:` service code are removed completely so user `GET` endpoints and the React frontend are pure local-DB reads.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (async), Alembic, PostgreSQL (JSONB), `cryptography` (Ed25519), pytest + respx + aiosqlite, React 19 + TypeScript + Vite + Vitest.

**Spec:** Official Due Network Webhook Docs (`docs/due-api/06-webhooks-and-sandbox.md` + `https://due.readme.io/docs/using-webhooks`, `list-of-events`, `webhook-security`, `handle-kyc-status-webhooks`).

## Global Constraints

- Alembic revision IDs MUST be `<= 32` characters (`alembic_version.version_num` is `varchar(32)`).
- Webhook signature verification MUST use Ed25519 over the exact raw request body bytes via `X-Webhook-Signature` (hex-encoded) and PEM public key; reject missing/invalid signatures with HTTP `401`.
- Webhook handler MUST NOT make slow upstream Due HTTP calls inside `POST /api/webhooks/due` (Due enforces a 5-second timeout and 64-delivery queue limit).
- Official Due webhook event names MUST be used: `bp.kyc.status_changed`, `bp.tos_accepted`, `transfers.kyc.submission.status_changed`, `information_request.updated`, `endorsement.status_changed`, `virtual_account.updated`, `transfer.status_changed`, `transaction.confirmed` (plus deprecated `transfers.kyc.submission.created` mapped safely to the submission handler).
- Official Due webhook API path uses underscores: `/v1/webhook_endpoints` (not hyphens).
- Monetary fields MUST remain `Decimal` (never `float`).
- Backend code MUST pass `pytest`, `ruff check`, and `mypy app`; frontend MUST pass `npm run typecheck`, `npm run lint`, `npm test`, and `npm run build`.

## Review Focus

- **Stale / out-of-order webhook delivery:** An older `occurredAt` event (e.g., manual retry of an earlier `pending` event arriving after `approved`) MUST NOT downgrade newer state in `profiles`, `endorsements`, `information_requests`, `compliance_submissions`, `virtual_accounts`, or `transfers`.
- **`LIMIT_REJECTED` protection on webhooks:** A `transfer.status_changed` webhook with `status: "awaiting_funds"` for a locally `limit_rejected` transfer MUST preserve `limit_rejected`, while still updating `wallet_id` and `category="external_sweep"` for inbound VA sweeps.
- **Duplicate / retried webhook delivery:** A manual retry shares the exact envelope `id` (`whe_...`) with a newer `attemptedAt`; once `processed=True`, it MUST return `{"received": True, "duplicate": True}` without re-running side effects, whereas a previously failed (`processed=False`) event ID MUST be reprocessed when retried.
- **Expired transfers without webhook:** Due never emits a webhook when an `awaiting_funds` transfer expires; `ReconciliationService.sweep_expired_transfers()` MUST detect local `awaiting_funds` rows past `expires_at` and refresh them from Due.
- **Write-gate safety after removing user `sync`:** Removing `?sync=true` from `GET` endpoints MUST NOT break `require_verified_user` or `_check_endorsements_approved` fallback checks when a user acts seconds after KYC/endorsement approval before a webhook lands.

---

### Task 1: Config, Ed25519 Verification & Newer-Wins Timestamp Helper

**Files:**
- Modify: `backend/pyproject.toml`
- Modify: `backend/app/config.py`
- Modify: `backend/app/core/security.py`
- Modify: `backend/app/utils/datetime.py`
- Test: `backend/tests/test_config_and_security.py`

**Interfaces:**
- Produces:
  - `Settings.due_webhook_public_key_pem: str`, `Settings.due_dev_webhook_public_key_pem: str`, `Settings.due_live_webhook_public_key_pem: str`, `Settings.due_webhook_endpoint_id: str`, `Settings.reconciliation_interval_seconds: int` (default `0` in dev/test, configurable via env)
  - `verify_due_webhook_signature(raw_body: bytes, signature_hex: str, public_key_pem: str) -> bool`
  - `is_older_event(incoming: datetime | None, current: datetime | None) -> bool`

- [ ] **Step 1: Write failing tests in `backend/tests/test_config_and_security.py`**

Add tests for:
1. `verify_due_webhook_signature` returns `True` for a valid Ed25519 signature generated with `Ed25519PrivateKey.generate()` over exact raw bytes, and `False` for tampered bytes, invalid hex, empty signature, empty PEM, or non-Ed25519 PEM.
2. `Settings` resolves `due_webhook_public_key_pem` from `due_dev_webhook_public_key_pem` in `dev` mode and `due_live_webhook_public_key_pem` in `live` mode.
3. `is_older_event` returns `True` when `incoming < current` (handles naive/aware UTC normalization), `False` when `incoming >= current` or either is `None`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_config_and_security.py -v`
Expected: FAIL with `ImportError` / missing attribute.

- [ ] **Step 3: Implement dependency, settings, signature verifier, and timestamp comparator**

1. Add `"cryptography>=43.0.0"` to `dependencies` in `backend/pyproject.toml` and install into `.venv` (`pip install -e ".[dev]"`).
2. In `backend/app/config.py`: add `due_webhook_public_key_pem: str = ""`, `due_dev_webhook_public_key_pem: str = ""`, `due_live_webhook_public_key_pem: str = ""`, `due_webhook_endpoint_id: str = ""`, `reconciliation_interval_seconds: int = Field(default=0, ge=0)`. Extend `_resolve_scoped_credentials` to also resolve `due_webhook_public_key_pem` from `{prefix}webhook_public_key_pem` when unset.
3. In `backend/app/core/security.py`: implement `verify_due_webhook_signature(raw_body: bytes, signature_hex: str, public_key_pem: str) -> bool` using `serialization.load_pem_public_key` + `Ed25519PublicKey.verify`.
4. In `backend/app/utils/datetime.py`: implement `is_older_event(incoming: datetime | None, current: datetime | None) -> bool` using `ensure_utc`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_config_and_security.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/pyproject.toml backend/app/config.py backend/app/core/security.py backend/app/utils/datetime.py backend/tests/test_config_and_security.py
git commit -m "feat(backend): add webhook config, Ed25519 verification, and event timestamp helper"
```

---

### Task 2: Database Models, Newer-Wins Upserts, and Alembic Migration

**Files:**
- Modify: `backend/app/db/models.py`
- Create: `backend/app/db/webhooks.py`
- Modify: `backend/app/db/profiles.py`
- Modify: `backend/app/db/compliance.py`
- Modify: `backend/app/db/virtual_accounts.py`
- Modify: `backend/app/db/transfers.py`
- Create: `backend/alembic/versions/0002_webhooks_event_ts.py`
- Test: `backend/tests/test_database.py`

**Interfaces:**
- Consumes: `is_older_event`, `ensure_utc` from `app.utils.datetime`
- Produces:
  - `WebhookEvent` ORM model (`webhook_events` table)
  - `get_webhook_event(provider_event_id: str) -> WebhookEvent | None`
  - `save_webhook_event(*, kind: str, payload: dict[str, Any], provider_event_id: str | None = None, occurred_at: datetime | None = None, attempted_at: datetime | None = None, processed: bool = True, processing_error: str | None = None) -> WebhookEvent`
  - `get_profile_by_due_account(due_account_id: str) -> Profile | None`
  - `list_expired_awaiting_transfers(now: datetime, *, limit: int = 100) -> list[Transfer]`
  - Optional `source_updated_at: datetime | None = None` parameter on `save_submission`, `save_rfi`, `save_endorsement`, `save_virtual_account`, `save_transfer` — if `existing` exists and `is_older_event(source_updated_at, existing.source_updated_at)`, skip overwrite and return `existing`.

- [ ] **Step 1: Write failing tests in `backend/tests/test_database.py`**

Add tests verifying:
1. `save_webhook_event` + `get_webhook_event` persists and upserts on `provider_event_id` (updating `attempted_at`, `processed`, `processing_error` on retry).
2. `get_profile_by_due_account` returns matching `Profile` or `None`.
3. Newer-wins guard: calling `save_transfer` / `save_virtual_account` / `save_endorsement` / `save_rfi` / `save_submission` with an older `source_updated_at` preserves the newer status and does not downgrade it.
4. `list_expired_awaiting_transfers` returns only `status == "awaiting_funds"` rows with `expires_at <= now` and ignores completed or future-expiring transfers.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_database.py -v`
Expected: FAIL with missing module/columns/parameters.

- [ ] **Step 3: Update ORM models, DB helpers, and create Alembic migration**

1. In `backend/app/db/models.py`:
   - Add `last_kyc_event_at` and `last_tos_event_at` (`DateTime(timezone=True), nullable=True`) to `Profile`.
   - Add `source_updated_at` (`DateTime(timezone=True), nullable=True`) to `Endorsement`, `InformationRequest`, `ComplianceSubmission`, `VirtualAccount`, `Transfer`.
   - Add `WebhookEvent(Base)` (`__tablename__ = "webhook_events"`): `id` (`_BIGINT_PK_TYPE` Identity PK), `provider_event_id` (`Text`, unique, nullable=True), `kind` (`Text`, nullable=False), `payload` (`_JSON_TYPE`, nullable=False), `occurred_at`, `attempted_at`, `processed` (`Boolean`, default `True`), `processing_error` (`Text`, nullable=True), `created_at`.
2. Create `backend/app/db/webhooks.py` implementing `get_webhook_event` and `save_webhook_event`.
3. Add `get_profile_by_due_account` to `backend/app/db/profiles.py`.
4. Add `source_updated_at: datetime | None = None` newer-wins checks to `save_submission`, `save_rfi`, `save_endorsement`, `save_virtual_account`, `save_transfer`.
5. Add `list_expired_awaiting_transfers` to `backend/app/db/transfers.py`.
6. Create `backend/alembic/versions/0002_webhooks_event_ts.py` with `revision = "0002_webhooks_event_ts"` (`down_revision = "0001_initial_schema"`), adding all new columns and `webhook_events` table cleanly in `upgrade()` and reverting in `downgrade()`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_database.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/ backend/alembic/versions/0002_webhooks_event_ts.py backend/tests/test_database.py
git commit -m "feat(backend): add webhook_events table, event timestamps, and newer-wins DB guards"
```

---

### Task 3: Due Webhook Receiver & All 8 Official Event Handlers

**Files:**
- Modify: `backend/app/services/compliance.py`
- Modify: `backend/app/services/virtual_accounts.py`
- Modify: `backend/app/services/transfers.py`
- Create: `backend/app/services/webhooks.py`
- Create: `backend/app/routers/webhooks.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_webhooks.py`

**Interfaces:**
- Consumes: `verify_due_webhook_signature`, `get_webhook_event`, `save_webhook_event`, `get_profile_by_due_account`, `is_older_event`
- Produces:
  - Public `ComplianceService.upsert_submission(user_id, submission, *, due_rfi_id=None, source_updated_at=None)` and `ComplianceService.upsert_rfi(user_id, rfi, *, source_updated_at=None)`
  - Public `VirtualAccountService.upsert_virtual_account(user_id, virtual_account, *, wallet_id=None, source_updated_at=None)`
  - Public `TransferService.upsert_transfer(user_id, transfer, *, direction, ..., source_updated_at=None)` and `TransferService.upsert_webhook_transfer(user_id, transfer, *, source_updated_at=None)` (handles `LIMIT_REJECTED` preservation + VA `sweep_map` lookup!)
  - `WebhookService.process_due_webhook(raw_body: bytes, signature_hex: str) -> dict[str, Any]`
  - Endpoint `POST /api/webhooks/due`

- [ ] **Step 1: Write failing tests in `backend/tests/test_webhooks.py`**

Write tests covering:
1. Missing/invalid `X-Webhook-Signature` returns `401`; missing server PEM returns `503`.
2. Valid signed `bp.kyc.status_changed` updates `profiles.kyc_status` and `last_kyc_event_at`; an older `occurredAt` event is ignored.
3. Valid signed `bp.tos_accepted` updates `profiles.tos_status = "accepted"` and `tos_accepted_at`; an older `occurredAt` event is ignored.
4. Valid signed `transfers.kyc.submission.status_changed` (and deprecated `transfers.kyc.submission.created`) upserts `compliance_submissions`.
5. Valid signed `information_request.updated` upserts `information_requests` + nested submission.
6. Valid signed `endorsement.status_changed` with `data: {"endorsement": {...}}` upserts `endorsements`.
7. Valid signed `virtual_account.updated` upserts `virtual_accounts` (`active` / `deactivated`).
8. Valid signed `transfer.status_changed`:
   - Updates outbound transfer status.
   - Preserves `limit_rejected` when webhook sends `awaiting_funds`.
   - Sets `direction="in"`, `wallet_id`, and `category="external_sweep"` when `virtualAccountId` matches a user's external-wallet VA.
9. Valid signed `transaction.confirmed` with nested `transfer` updates the transfer.
10. Deduplication: sending the same `id` (`whe_...`) twice returns `{"received": True, "duplicate": True}` on the second call without overwriting state; retrying a previously failed (`processed=False`) event ID reprocesses it.
11. Unknown event type returns `200 {"received": True}` and records the event in `webhook_events`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_webhooks.py -v`
Expected: FAIL with 404 / missing `webhooks` module.

- [ ] **Step 3: Implement public service upserts, `WebhookService`, and `POST /api/webhooks/due`**

1. Expose `upsert_submission` (and `source_updated_at` on `upsert_rfi`) in `backend/app/services/compliance.py`.
2. Expose `upsert_virtual_account` (with `source_updated_at`) in `backend/app/services/virtual_accounts.py`.
3. Expose `upsert_transfer` (with `source_updated_at`) and `upsert_webhook_transfer` (preserving `LIMIT_REJECTED` and resolving VA `wallet_id` + `category="external_sweep"`) in `backend/app/services/transfers.py`.
4. Create `backend/app/services/webhooks.py` with `WebhookService` mapping all 8 official Due event types (+ deprecated `transfers.kyc.submission.created`), verifying Ed25519 signature over raw bytes, deduplicating on `event["id"]`, and recording `webhook_events`.
5. Create `backend/app/routers/webhooks.py` with `POST /api/webhooks/due` reading `await request.body()` and `X-Webhook-Signature`, and include `webhooks.router` in `backend/app/main.py`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_webhooks.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/ backend/app/routers/webhooks.py backend/app/main.py backend/tests/test_webhooks.py
git commit -m "feat(backend): add signed Due webhook receiver for all official events"
```

---

### Task 4: Backend Reconciliation Worker (Failed Webhooks & Expired Transfers)

**Files:**
- Create: `backend/app/services/reconciliation.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_reconciliation.py`

**Interfaces:**
- Consumes: `DueClient`, `list_expired_awaiting_transfers`, `TransferService`
- Produces:
  - `ReconciliationService.retry_failed_webhook_deliveries() -> int`
  - `ReconciliationService.sweep_expired_transfers() -> int`
  - `ReconciliationService.run_once() -> dict[str, int]`
  - Background task in `main.py` lifespan when `settings.reconciliation_interval_seconds > 0`

- [ ] **Step 1: Write failing tests in `backend/tests/test_reconciliation.py`**

Add tests verifying:
1. `sweep_expired_transfers` fetches `GET /v1/transfers/{due_transfer_id}` for local `awaiting_funds` rows past `expires_at` and updates their status to `expired` (skipping non-expired or already-completed rows).
2. `retry_failed_webhook_deliveries` queries `GET /v1/webhook_endpoints/{endpoint_id}/events`, calls `POST /v1/webhook_endpoints/{endpoint_id}/events/{eventId}/retry` only for failed deliveries, and returns the retried count (returns `0` when `due_webhook_endpoint_id` is empty).
3. `run_once()` runs both checks and returns `{"retried_webhooks": int, "swept_transfers": int}` without crashing if one check fails.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_reconciliation.py -v`
Expected: FAIL with missing `reconciliation` module.

- [ ] **Step 3: Implement `ReconciliationService` and optional lifespan background loop**

1. Create `backend/app/services/reconciliation.py` implementing `retry_failed_webhook_deliveries()`, `sweep_expired_transfers()`, and `run_once()`.
2. In `backend/app/main.py` `lifespan`: if `settings.reconciliation_interval_seconds > 0`, spawn a guarded `asyncio.Task` running `ReconciliationService.run_once()` on that interval and cancel cleanly on shutdown.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend; .\.venv\Scripts\pytest tests/test_reconciliation.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/reconciliation.py backend/app/main.py backend/tests/test_reconciliation.py
git commit -m "feat(backend): add background reconciliation for failed webhooks and expired transfers"
```

---

### Task 5: Remove All User `sync` / `refresh` Code from Backend Routers & Services

**Files:**
- Modify: `backend/app/routers/onboarding.py`
- Modify: `backend/app/routers/compliance.py`
- Modify: `backend/app/routers/transfers.py`
- Modify: `backend/app/routers/virtual_accounts.py`
- Modify: `backend/app/routers/recipients.py`
- Modify: `backend/app/routers/wallets.py`
- Modify: `backend/app/services/onboarding.py`
- Modify: `backend/app/services/compliance.py`
- Modify: `backend/app/services/transfers.py`
- Modify: `backend/app/services/virtual_accounts.py`
- Modify: `backend/app/services/recipients.py`
- Modify: `backend/app/services/wallets.py`
- Modify: `backend/tests/test_onboarding_and_compliance.py`
- Modify: `backend/tests/test_recipients_and_transfers.py`
- Modify: `backend/tests/test_wallets_and_virtual_accounts.py`
- Modify: `backend/tests/test_e2e_flows.py`

**Interfaces:**
- Consumes: Tasks 3 & 4 (webhooks + reconciliation own Due->DB updates)
- Produces:
  - User `GET` routes and their service methods read purely from PostgreSQL with **no** `sync` or `refresh` parameters and **no** `if sync:` Due-pagination blocks:
    - `GET /api/onboarding/status` -> `OnboardingService.get_onboarding_status(user)`
    - `GET /api/compliance/tasks` -> `ComplianceService.get_compliance_tasks(user)`
    - `GET /api/compliance/endorsements` -> `ComplianceService.list_endorsements(user)` (DB-only)
    - `GET /api/transfers` -> `TransferService.list_transfers(user)`
    - `GET /api/transfers/{transfer_id}` -> `TransferService.get_transfer(user, transfer_id)`
    - `GET /api/virtual-accounts` -> `VirtualAccountService.list_virtual_accounts(user)`
    - `GET /api/virtual-accounts/{account_id}` -> `VirtualAccountService.get_virtual_account(user, account_id)`
    - `GET /api/recipients` -> `RecipientService.list_recipients(user)`
    - `GET /api/recipients/{recipient_id}` -> `RecipientService.get_recipient(user, recipient_id)`
    - `GET /api/wallets` -> `WalletService.list_wallets(user)`
  - Keep ONLY the two targeted write-gate fallbacks (`require_verified_user` in `auth.py` and `_check_endorsements_approved` -> `sync_endorsements` in `virtual_accounts.py`).

- [ ] **Step 1: Remove `sync` / `refresh` params and `if sync:` code from routers and services**

1. Remove `sync: bool = Query(...)` from `onboarding.py`, `compliance.py`, `transfers.py`, `virtual_accounts.py`, `recipients.py`, `wallets.py` routers.
2. Remove `sync: bool` parameter and `if sync:` Due-polling blocks from:
   - `OnboardingService.get_onboarding_status`
   - `ComplianceService.get_compliance_tasks` and delete `_sync_compliance_state`
   - `TransferService.list_transfers` and `TransferService.get_transfer`
   - `VirtualAccountService.list_virtual_accounts`, remove `refresh` from `get_virtual_account` and make `_load_virtual_account` DB-only
   - `RecipientService.list_recipients` and `RecipientService.get_recipient`
   - `WalletService.list_wallets`
3. Add `ComplianceService.list_endorsements(user)` (DB-only) and wire `GET /api/compliance/endorsements` to it.

- [ ] **Step 2: Update affected backend tests to reflect DB-only user reads**

Update `test_onboarding_and_compliance.py`, `test_recipients_and_transfers.py`, `test_wallets_and_virtual_accounts.py`, `test_e2e_flows.py`:
- Verify user `GET` endpoints succeed with zero Due HTTP mocks when rows exist in DB.
- Verify even if a client passes `?sync=true`, no Due HTTP call is made.

- [ ] **Step 3: Run full backend test suite, ruff, and mypy**

Run: `cd backend; .\.venv\Scripts\pytest -v; .\.venv\Scripts\ruff check .; .\.venv\Scripts\mypy app`
Expected: All tests PASS, 0 ruff errors, 0 mypy errors.

- [ ] **Step 4: Commit**

```bash
git add backend/app/routers/ backend/app/services/ backend/tests/
git commit -m "refactor(backend): remove user sync/refresh code from routers and services"
```

---

### Task 6: Update Frontend to Pure Backend-DB Reads (Remove `sync` & `refresh`)

**Files:**
- Modify: `frontend/src/hooks/useAutoSync.ts`
- Modify: `frontend/src/services/api/onboarding.ts`
- Modify: `frontend/src/services/api/compliance.ts`
- Modify: `frontend/src/services/api/transfers.ts`
- Modify: `frontend/src/services/api/virtualAccounts.ts`
- Modify: `frontend/src/services/api/wallets.ts`
- Modify: `frontend/src/services/money.ts`
- Modify: `frontend/src/features/dashboard/useDashboardData.ts`
- Modify: `frontend/src/features/kyc/useKycWorkspace.ts`
- Modify: `frontend/src/features/activity/page.tsx`

**Interfaces:**
- Consumes: Task 5 user `GET` endpoints (no `?sync=` or `?refresh=` query strings)
- Produces:
  - `useAutoSync(loadFn: () => Promise<void>, options?)` — returns `{ run: (force?: boolean) => Promise<void>, syncing: boolean }`
  - Clean zero-arg API functions: `getOnboardingStatus()`, `getComplianceTasks()`, `listRecipients()`, `listTransfers()`, `listVirtualAccounts()`, `listWallets()`, `fetchDashboardMoney()`, and `getVirtualAccount(accountId: string)`.

- [ ] **Step 1: Update frontend API service functions to drop `?sync=` and `?refresh=`**

Remove `sync` parameter and query string from:
- `getOnboardingStatus()` -> `/api/onboarding/status`
- `getComplianceTasks()` -> `/api/compliance/tasks`
- `listRecipients()` -> `/api/recipients`
- `listTransfers()` -> `/api/transfers`
- `listVirtualAccounts()` -> `/api/virtual-accounts`
- `getVirtualAccount(accountId)` -> `/api/virtual-accounts/${encodeURIComponent(accountId)}`
- `listWallets()` -> `/api/wallets`
- `fetchDashboardMoney()` -> calls the 4 list functions with no `sync` arg.

- [ ] **Step 2: Simplify `useAutoSync.ts` and update all workspace callers**

1. Update `frontend/src/hooks/useAutoSync.ts` so `loadFn` takes no `sync: boolean` argument (`loadFn: () => Promise<void>`), `run(force = false)` deduplicates in-flight calls and respects `cooldownMs` on focus/poll (and runs immediately on mount).
2. Update `useDashboardData.ts`, `useKycWorkspace.ts`, and `activity/page.tsx` to match the simplified `load()` signature and `reload(true)` calls (including `handleRefreshAccount` calling `getVirtualAccount(accountId)`).

- [ ] **Step 3: Verify frontend typecheck, lint, tests, and production build**

Run: `cd frontend; npm run typecheck; npm run lint; npm test; npm run build`
Expected: All 4 commands exit with code 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/
git commit -m "refactor(frontend): remove client sync query params and rely on webhook-backed reads"
```

---

### Task 7: Update Due Webhook & Backend Documentation

**Files:**
- Modify: `docs/due-api/06-webhooks-and-sandbox.md`
- Modify: `BACKEND-API.md`

- [ ] **Step 1: Update `docs/due-api/06-webhooks-and-sandbox.md`**

Fix:
- Endpoint paths from `/v1/webhook-endpoints` -> `/v1/webhook_endpoints`.
- Full table of all 8 official active events (`bp.kyc.status_changed`, `bp.tos_accepted`, `transfers.kyc.submission.status_changed`, `information_request.updated`, `endorsement.status_changed`, `virtual_account.updated`, `transfer.status_changed`, `transaction.confirmed`) + deprecated events note.
- Document the `expired` transfer caveat (no webhook sent), 5-second timeout, 64-delivery queue cap, `X-Webhook-Signature` header, and platform sub-account routing.

- [ ] **Step 2: Update `BACKEND-API.md`**

Document `POST /api/webhooks/due` and note that user `GET` endpoints are pure PostgreSQL reads updated by Due webhooks and the background reconciliation worker.

- [ ] **Step 3: Commit**

```bash
git add docs/due-api/06-webhooks-and-sandbox.md BACKEND-API.md
git commit -m "docs: update Due webhook spec and backend API docs for backend-only sync"
```
