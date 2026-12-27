# Backend Design: Local/VPS PostgreSQL, FastAPI Auth & Full Codebase Cleanup

**Date:** 2026-12-27
**Branch:** `dev`
**Scope:** `backend/` only (excluding `frontend/`, `mobile/`, `telegram_bot/`, and live VPS deployment for now)

---

## 1. Intent & Why

Remove all Supabase runtime dependencies from `backend/` so the API runs directly against native PostgreSQL (existing PostgreSQL 15 on the VPS at `127.0.0.1:5432`, or native local PostgreSQL on Windows — **no Docker**), with FastAPI owning user authentication (Argon2id passwords, JWT access tokens, rotating refresh tokens, and password reset).

At the same time, remediate all critical/high bugs, `Any`/`float` type safety gaps, bad function naming/ordering, duplicated logic, and formatting inconsistencies identified in the backend deep audit, backed by real relational constraint-enforcing tests.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
1. **Zero Supabase in `backend/`:** Remove the `supabase` package, `app/clients/supabase.py`, and `SUPABASE_*` config; replace with async SQLAlchemy 2.0 (`asyncpg`) + Alembic migrations targeting native PostgreSQL 15+.
2. **Backend-owned Authentication (`/api/auth/*`):** Full email/password auth with canonical-email uniqueness, Argon2id hashing, short-lived HS256 access JWTs, opaque rotating refresh tokens stored hashed in Postgres, logout revocation, password reset tokens (SMTP with dev-log fallback), and `/api/auth/me` profile endpoints.
3. **Fix all Critical & High audit bugs:** Eliminate Postgres `CHECK` crashes, transfer limit double-counting & replay bypass, bank rail validation gaps, non-atomic primary wallet swaps, unhandled DB 500s, path-traversal risks, and sync misclassifications.
4. **Type, Structure & Style Hardening:** Replace improper `Any` and monetary `float` types with concrete types, `Decimal`, `UUID`, SQLAlchemy ORM models, and Pydantic response models; fix misleading function names, file ordering, and duplicated helpers; normalize all files to LF; enforce strict Ruff + `mypy`.
5. **Real SQL Constraint Testing:** Replace the unconstrained in-memory `FakeSupabase` with an async SQLAlchemy test database enforcing `CHECK`, `UNIQUE`, `NOT NULL`, and `FOREIGN KEY` constraints (SQLite in-memory via `aiosqlite` by default; real Postgres when `TEST_DATABASE_URL` is set).

### Non-Goals
- Updating `frontend/`, `mobile/`, or `telegram_bot/` in this phase (API contracts for `/api/auth/*` and `/api/auth/me` are designed so web and mobile can adopt them cleanly in the next phase).
- Docker / Docker Compose setup (explicitly excluded by user: native PostgreSQL only).
- Deploying changes or migrating production data on the live VPS (`72.62.235.205`) during this phase.
- Email confirmation gating on signup (accounts activate immediately on signup; password reset uses configurable SMTP with dev console logging fallback).

### Anti-Goals
- Holding database locks/transactions open while calling external Due HTTP endpoints.
- Breaking existing Due API endpoint paths or response shapes consumed by `frontend/` / `mobile/` / `telegram_bot/` except where a field/value was already broken (specifically admin `status="blocked"` vs Postgres `'deactivated'`).
- Reintroducing untyped `dict[str, Any]` DB rows or `float` monetary math.

---

## 3. Constraints

- **Runtime:** Python `>=3.12`, FastAPI `>=0.115`, native PostgreSQL `15+` (VPS runs PostgreSQL 15.20 on `127.0.0.1:5432`).
- **No Docker:** Local dev and VPS both target native PostgreSQL; `scripts/backup_fandl_db.sh` must use native `pg_dump` instead of `docker run`.
- **Schema Parity:** Preserve UUID primary keys (`profiles`, `wallets`, `virtual_accounts`, `recipients`, `transfers`) and `bigint` identity keys (`endorsements`, `information_requests`, `compliance_submissions`) so future data export/import from existing Supabase Postgres maps 1:1.
- **Backwards-compatible error envelope:** Keep the unified error JSON shape `{"detail": {"code": ..., "message": ..., "fields": ...}}` produced by `DueAPIError` (renamed/aliased cleanly or kept as `DueAPIError` for compatibility).

---

## 4. Approaches Considered

| Approach | Summary | Trade-offs | Decision |
|---|---|---|---|
| **Option A (Selected)** | Native PostgreSQL + SQLAlchemy 2.0 (`asyncpg`) + Alembic + FastAPI Auth (zero Supabase in `backend/`) | Full independence, real ACID transactions, real SQL tests, zero PostgREST limits; requires later web/mobile auth migration | **Picked by user (backend-only first, no Docker)** |
| Option B | Local PostgreSQL for app tables + keep Supabase Auth | Avoids immediate web/mobile auth changes, but splits auth & DB across two systems and keeps vendor lock-in | Rejected |
| Option C | Keep Supabase (hosted or local Docker) + fix backend bugs only | Fastest short-term, but keeps Supabase dependency and PostgREST HTTP layer | Rejected |

**ORM vs Raw SQL (`psycopg`):** SQLAlchemy 2.0 async ORM + `asyncpg` + Alembic is chosen over hand-written `psycopg` SQL strings because it provides:
- Strongly typed Python models (eliminating ~150+ `dict[str, Any]` usages),
- Dialect-agnostic unit tests (`aiosqlite` in-memory with real `CHECK`/`UNIQUE`/`FK`/`NOT NULL` constraints when local Postgres is not running, plus seamless `TEST_DATABASE_URL=postgresql+asyncpg://...` integration testing),
- Standard Alembic schema migrations.

---

## 5. Architecture & Detailed Design

### 5.1 Database Engine, Sessions & Migrations (`app/db/` + `alembic/`)

- **Engine (`app/db/session.py`):**
  - `create_async_engine(settings.database_url, pool_size=10, max_overflow=10, pool_pre_ping=True, pool_recycle=1800, connect_args={"command_timeout": 30})` for PostgreSQL (`postgresql+asyncpg://...`), with clean SQLite handling (`StaticPool` + `PRAGMA foreign_keys=ON`) when running tests against `sqlite+aiosqlite://`.
  - `async_sessionmaker(engine, expire_on_commit=False)`.
  - Lifespan in `app/main.py` disposes the SQLAlchemy engine cleanly on shutdown.
  - Provide a FastAPI dependency / context helper `session_scope()` and translate SQLAlchemy `IntegrityError`, `OperationalError`, `DataError`, and `SQLAlchemyError` into normalized `DueAPIError` responses (never leaking raw tracebacks or SQL details).
- **Transaction Discipline:**
  - Never perform external Due HTTP calls while holding an open write transaction.
  - Use short, atomic transactions (`async with session.begin():`) for multi-statement DB writes such as primary wallet promotion, refresh token rotation, and password reset.
- **Alembic (`backend/alembic/`):**
  - Async `alembic/env.py` reading `Settings().database_url`.
  - Initial baseline migration creating all tables, `CHECK` constraints, FK indexes, and partial unique indexes for PostgreSQL 15+.
  - Provide `backend/scripts/setup_local_postgres.sql` (or instructions) to create the `fandl` database and `fandl_app` role on native PostgreSQL.

### 5.2 Database Schema (`app/db/models.py`)

All tables live in `public` schema with explicit `CheckConstraint`s, `ForeignKey(..., ondelete=...)`, and indexes on every FK column:

1. **`profiles`** (now the canonical user + profile table, replacing `auth.users` + `public.profiles`):
   - `id: UUID` PK (default `uuid4`)
   - `email: str` (not null), `canonical_email: str` (not null, **unique indexed** — normalized in Python via `canonicalize_email()`: lowercase, trim, Gmail/googlemail dot & `+tag` stripping)
   - `password_hash: str | None` (nullable Argon2id hash — always set on `/api/auth/signup`; `NULL` for users migrated from Supabase until they complete `/api/auth/reset-password`)
   - `must_reset_password: bool` (not null, default `False`; set `True` by `migrate_from_supabase.py` and cleared by `/api/auth/reset-password`)
   - `full_name: str` (not null, default `""`)
   - `account_type: str | None` (`CHECK (account_type IN ('individual', 'business'))`)
   - `country: str | None` (`CHECK (country IS NULL OR length(country) = 2)`)
   - `category: str | None`
   - `due_account_id: str | None` (unique)
   - `kyc_status: str` (not null, default `'not_started'`, `CHECK IN ('not_started', 'incomplete', 'under_review', 'approved', 'rejected')`)
   - `tos_status: str` (not null, default `'pending'`, `CHECK IN ('pending', 'accepted')`)
   - `tos_token: str | None`, `tos_link: str | None`, `tos_accepted_at: datetime | None`
   - `status: str` (not null, default `'active'`, `CHECK IN ('active', 'deactivated')`)
   - `app_fee_bps: int` (not null, default `250`, `CHECK (app_fee_bps >= -1000 AND app_fee_bps <= 10000)`)
   - `app_fee_amount: Decimal` (`Numeric(18, 6)`, not null, default `0`, `CHECK (app_fee_amount >= 0)`)
   - `created_at`, `updated_at` (timezone-aware UTC timestamps)
2. **`refresh_tokens`**:
   - `id: UUID` PK, `user_id: UUID` FK -> `profiles.id` (`ON DELETE CASCADE`, indexed)
   - `token_hash: str` (not null, unique — SHA-256 hex of raw token)
   - `family_id: UUID` (not null, indexed — allows revoking an entire token family if reuse of a rotated token is detected)
   - `expires_at: datetime` (not null), `revoked_at: datetime | None`, `created_at: datetime`
3. **`password_reset_tokens`**:
   - `id: UUID` PK, `user_id: UUID` FK -> `profiles.id` (`ON DELETE CASCADE`, indexed)
   - `token_hash: str` (not null, unique — SHA-256 hex)
   - `expires_at: datetime` (not null), `used_at: datetime | None`, `created_at: datetime`
4. **`wallets`**:
   - Preserves all existing columns, `CHECK (kind IN ('due_vault', 'external'))`, `CHECK (network_family IN ('evm', 'starknet'))`, `UNIQUE (user_id, address)`, partial unique index on `(user_id) WHERE kind = 'due_vault'`, partial unique index on `(user_id) WHERE is_primary = true`, index `(user_id, created_at)`.
5. **`endorsements`**, **`information_requests`**, **`compliance_submissions`**, **`virtual_accounts`**, **`recipients`**, **`transfers`**:
   - Full column, `Numeric(36, 18)` / `Numeric(24, 10)`, `JSON` (`JSONB` on Postgres via `JSON().with_variant(JSONB, "postgresql")`), `CHECK`, and index parity with existing migrations (including `endorsements` 7-state check, `virtual_accounts` 4-state check, `transfers` `direction IN ('in', 'out')` and non-negative numeric checks, and `UNIQUE (user_id, external_id) WHERE external_id IS NOT NULL`).

### 5.3 FastAPI Authentication System

- **Config (`app/config.py`):**
  - Replace `supabase_url` / `supabase_service_role_key` with:
    - `database_url: str` (default `""`; validated non-empty on DB use)
    - `jwt_secret_key: str` (validated non-empty, `>= 32` chars in `live` mode)
    - `jwt_access_token_ttl_minutes: int = 15`
    - `jwt_refresh_token_ttl_days: int = 30`
    - `password_reset_token_ttl_minutes: int = 60`
    - `frontend_base_url: str = "http://localhost:5173"` (used for reset link construction)
    - Optional SMTP settings (`smtp_host`, `smtp_port`, `smtp_username`, `smtp_password`, `smtp_from_email`, `smtp_use_tls`) — when `smtp_host` is unset in non-live mode, log the password reset URL at `INFO` level; in `live` mode without SMTP, log a clear warning (never leak token in HTTP response!).
- **Password & Token Security (`app/core/security.py`):**
  - `hash_password(plain: str) -> str` and `verify_password(plain: str, hashed: str) -> bool` using `pwdlib[argon2]` (`PasswordHash((Argon2Hasher(),))`). *(User decision: migrated Supabase users reset their password on cutover rather than importing legacy bcrypt hashes, keeping password hashing strictly Argon2id.)*
  - `create_access_token(user_id: UUID, email: str, settings: Settings) -> tuple[str, int]` (HS256 via `PyJWT`, returns `(token, expires_in_seconds)`).
  - `decode_access_token(token: str, settings: Settings) -> CurrentUser` (verifies signature, `exp`, `type == "access"`, and valid UUID `sub`).
  - `generate_opaque_token() -> tuple[str, str]` returning `(raw_token, sha256_hex)`.
- **Token Transport (`JSON body`):**
  - *(Our call:)* Access and refresh tokens are returned and accepted in JSON request/response bodies (`AuthTokenResponse` / `RefreshTokenRequest` / `LogoutRequest`), matching how both web and mobile currently consume tokens without cross-origin cookie/CSRF complexity.
- **Auth Rate Limiting (`app/core/rate_limit.py`):**
  - *(Our call:)* Lightweight in-app sliding-window rate limiter on `/api/auth/login`, `/api/auth/signup`, `/api/auth/forgot-password`, and `/api/auth/refresh` (keyed by client IP respecting `X-Forwarded-For` from trusted local proxy Caddy `127.0.0.1`, plus per-email throttling on login & forgot-password), with limits configurable in `Settings` (and bypassable/resettable in tests) to prevent Argon2id CPU DoS, credential stuffing, and SMTP abuse.
- **Auth Endpoints (`app/routers/auth.py` + `app/services/auth.py` + `app/schemas/auth.py`):**
  - `POST /api/auth/signup` (`201 Created`): validates email + password (`min_length=8`, `max_length=128`) + optional `full_name`; checks canonical email uniqueness (`409 email_already_registered`); creates active `Profile` + refresh token family; returns `AuthTokenResponse`.
  - `POST /api/auth/login` (`200 OK`): looks up by canonical email; rejects `status == "deactivated"` (`403 account_blocked`); if `password_hash is None or must_reset_password` (migrated Supabase user or forced reset), returns `403 password_reset_required` (`"Please reset your password to activate your account."`) without sending unsolicited emails (the UI routes them to `/api/auth/forgot-password`); otherwise verifies Argon2id password (using constant-time dummy verification when user is missing to mitigate timing enumeration) and issues `AuthTokenResponse`.
  - `POST /api/auth/refresh` (`200 OK`): validates refresh token hash and checks user `status == "active"` and `not must_reset_password`; if token was already revoked, revokes the entire `family_id` (reuse detection) and returns `401 invalid_refresh_token`; otherwise atomically revokes old token and issues new access + refresh token pair in the same family.
  - `POST /api/auth/logout` (`200 OK`): revokes the provided refresh token (idempotent).
  - `POST /api/auth/forgot-password` (`200 OK`): always returns generic success message; if an active account matches canonical email, creates a 1-hour `PasswordResetToken` and dispatches email (or logs link in dev).
  - `POST /api/auth/reset-password` (`200 OK`): validates non-expired unused token, updates `password_hash`, sets `must_reset_password = False`, marks token used, and revokes all active `refresh_tokens` for the user in one transaction.
  - `GET /api/auth/me` (`200 OK`): returns typed `UserProfileResponse` for the authenticated user (never exposes `password_hash`).
  - `PATCH /api/auth/me` (`200 OK`): updates editable profile fields (`full_name`; and `account_type`/`country`/`category` ONLY while `due_account_id is None`, replicating the old Postgres trigger guard in application logic).
- **Auth Dependencies (`app/core/auth.py`):**
  - `get_current_user` verifies the Bearer JWT locally (no network round-trip!) and returns `CurrentUser(id: UUID, email: str)`.
  - `get_user_profile` fetches `Profile` and enforces `status == "active"`.
  - `sync_profile_from_due` persists updates and **re-checks `status == "deactivated"`** so a newly deactivated user is immediately blocked.
  - `require_verified_user` accepts `*, due: DueClient | None = None` for clean DI and verifies `status == "active"`, `kyc_status == "approved"`, and `tos_status == "accepted"`.

### 5.4 Critical & High Audit Fixes Included in Scope

1. **Admin status & fees ([schemas/admin.py](file:///f:/freight-and-logistics/backend/app/schemas/admin.py), [services/admin.py](file:///f:/freight-and-logistics/backend/app/services/admin.py)):**
   - **Our call:** Align `UpdateUserStatusRequest.status` to `Literal["active", "deactivated"]` matching the Postgres `CHECK` constraint (`'active'`, `'deactivated'`).
   - Change `app_fee_amount` to `Decimal | None = Field(default=None, ge=0)` (with finite validation).
   - Push admin user search (`ILIKE` on `email`/`full_name`/`due_account_id`) into SQL and support optional `limit`/`offset` query params (when omitted, return all matching rows in the existing `{"defaults", "users"}` envelope so `telegram_bot/` stays 100% compatible!).
   - Keep `AdminUserResponse` strictly typed with both `app_fee_bps`/`app_fee_amount` AND `effective_app_fee_bps`/`effective_app_fee_amount` so `telegram_bot/bot/handlers.py` continues working with zero changes.
2. **Transfer limits & replay security ([services/transfers.py](file:///f:/freight-and-logistics/backend/app/services/transfers.py)):**
   - Fix post-check daily limit double-counting by excluding the newly inserted transfer's ID (`exclude_transfer_id=tx_row.id`) when summing `list_outbound_transfers_since` — OR checking against prior transfers before adding `usd_amount`.
   - Enforce `_assert_transfer_within_limits` inside `_replay_existing_transfer` **before** calling `_fund_transfer`, so a transfer that failed limit checks on Call 1 can never be funded on Call 2.
   - Validate `isinstance(intent, dict)` and non-empty `signables` in `_sign_and_submit_vault`; validate `fxRate` as finite `Decimal | None` before saving.
   - Fix `TransferQuoteRequest` / quote builder so a zero leg does not emit `"amount": "0"` to Due.
3. **Bank rail validation & metadata ([banks/base.py](file:///f:/freight-and-logistics/backend/app/banks/base.py), all 11 rails, [services/recipients.py](file:///f:/freight-and-logistics/backend/app/services/recipients.py)):**
   - Fix `_init_normalized_recipient`: check `if self.needs_beneficiary_address:` unconditionally (not `and "beneficiaryAddress" in details`).
   - Reject non-string values in `_require_str` (`if not isinstance(raw, str)`).
   - Deduplicate `validate_and_normalize_recipient` into `BaseBankRail` using declarative rules + rail-specific format checks (enforcing `accountName` on `bank_africa`, `name` on `bank_co_breb`, `beneficiaryName` + 18-digit CLABE on `bank_mexico`, required 6-digit `sortCode` on `bank_uk`, 6-digit BSB on `bank_au`, 9-digit ABA on `bank_us`, IBAN checks on `bank_sepa`/`bank_ch`/`bank_mena`, and `currency` on `bank_swift`).
   - Normalize `schema = str(details.get("schema") or "").strip().lower()` in `recipients.py` and `virtual_accounts.py` so uppercase/whitespace never bypasses validation.
   - Remove hardcoded `"settles to Base USDC"` / `"Base EURC"` from `display_meta.subtitle` (use rail-neutral descriptions valid in both dev and live modes).
   - Fix `get_bank_rail` to pass normalized `key` to `GenericBankRail(key)`.
4. **Virtual accounts, wallets, compliance, mappers & clients:**
   - [routers/*.py](file:///f:/freight-and-logistics/backend/app/routers/): type all resource ID path params (`user_id`, `wallet_id`, `account_id`, `recipient_id`, `transfer_id`) as `UUID`; validate compliance `code` with `validate_schema_name` to prevent path traversal into Due API.
   - [utils/due_mappers.py](file:///f:/freight-and-logistics/backend/app/utils/due_mappers.py): handle `"failed"` / `"rejected"` in `_resolve_va_status`; fix `_extract_beneficiary` when `lastName` is `None`; validate required `key`/`railOut`/`currencyOut` and uppercase `currency_out`; check `startswith(("http://", "https://"))` in `build_tos_url`.
   - [utils/money.py](file:///f:/freight-and-logistics/backend/app/utils/money.py): stop silently swallowing negative numbers in `parse_amount`, handle `""` gracefully in fee extraction (`parse_optional_fee`), accept `int | str | Decimal | None`.
   - [services/wallets.py](file:///f:/freight-and-logistics/backend/app/services/wallets.py) & [db/wallets.py](file:///f:/freight-and-logistics/backend/app/db/wallets.py): atomic SQL transaction for primary wallet promotion & external wallet linking; handle `IntegrityError` races cleanly; paginate `_link_wallet_on_due` 409 recovery; accept `settings` DI in `create_vault_wallet`; fix `list_wallets(sync=True)` not to corrupt existing vault records and clearly document/preserve `due_vault` detection.
   - [services/virtual_accounts.py](file:///f:/freight-and-logistics/backend/app/services/virtual_accounts.py): replace (don't `|=` union) approved endorsements after Due sync so revocations take effect; fix channel endorsement resolution when multiple channels exist (use minimum required / available-first semantics); require `key` on VA upsert.
   - [services/compliance.py](file:///f:/freight-and-logistics/backend/app/services/compliance.py): validate status strings against allowed DB enums before saving; scope `get_submission` by `user_id`; paginate `list_endorsements`; guard `isinstance(res, dict)` in `get_rfi_hosted_link`; URL-encode `token: str` in `_hosted_submission_url`; make `ComplianceTask.submission_id: str | None` so unmatched RFIs don't disguise `due_rfi_id` as a `submission_id` (clean, honest contract!).
   - [clients/due.py](file:///f:/freight-and-logistics/backend/app/clients/due.py): remove production `assert`; add repeated-cursor loop guard to `paginate_items`; parse float/HTTP-date `Retry-After`; add `post_or_recover` helper shared across the 4 conflict-recovery flows.
   - [clients/vault.py](file:///f:/freight-and-logistics/backend/app/clients/vault.py) & [core/security.py](file:///f:/freight-and-logistics/backend/app/core/security.py): replace `private_key: Any` with `ec.EllipticCurvePrivateKey`; verify `SECP256R1` curve in `load_ec_private_key`; wrap malformed PEM/base64 errors as `DueAPIError`; cache parsed EC private key per `VaultClient`.
   - [scripts/](file:///f:/freight-and-logistics/backend/scripts/): rewrite `backup_fandl_db.sh` for native `pg_dump` (no Docker, password via `PGPASSFILE`/env, `trap` cleanup for `$TMP_FILE`), scrub real project ref from `.db_env.example`, harden `init_vault_credential.py` (`chmod 600`, `extract_items`, `require_field`), and add `scripts/migrate_from_supabase.py` (one-shot transactional copy from Supabase `public.*` to native Postgres with `password_hash = NULL` and `must_reset_password = TRUE`, canonical email computation, FK-ordered copy of all 8 tables, `bigint` identity sequence `setval`, `--dry-run` flag, and source-vs-target row count verification).
5. **Types, Naming, Ordering, Merges & Style:**
   - Convert all monetary config/fee/limit fields (`config.py`, `schemas/admin.py`, `services/fees.py`, `banks/base.py`, `transfers.py`) from `float` to `Decimal` and serialize with `format_decimal()`.
   - Eliminate unnecessary `Any` across `app/` and add typed Pydantic response schemas for all routers (keeping `meta.py` pass-through Due catalog payloads typed via `dict[str, object] | list[object]` / explicit response models where structured).
   - Merge duplicated helpers: `apply_application_fees` (in `services/fees.py`), `post_or_recover` (in `clients/due.py`), move `utils/quotes.py` into `services/pricing.py` (deleting `app/utils/quotes.py` so `app/utils/` stays pure!).
   - Fix misleading function names (`create_submission_hosted_link`, `create_rfi_hosted_link`, `sync_endorsements`, `create_kyc_link`, `create_funding_address`, `list_transfer_information_requests`, `list_micro_deposits`, `list_fx_markets`, `get_health`, `_resolve_channel_endorsements`, `_upsert_*`, consistent `db/` names) and reorder functions cleanly (public API grouped separately from private helpers, zero forward calls) across `compliance.py`, `transfers.py`, `virtual_accounts.py`, `core/auth.py`, `utils/due_mappers.py`, `banks/base.py`, `clients/vault.py`, `config.py`, `meta.py`.
   - Normalize all files to LF, add `.gitattributes`, expand `[tool.ruff.lint]` in `pyproject.toml`, add `mypy` config, and update `CODING_STYLE.md`.

---

## 6. Testing & Verification Strategy

- **Real SQL test harness (`tests/conftest.py`):**
  - Async SQLAlchemy engine targeting `sqlite+aiosqlite:///:memory:` by default (with `PRAGMA foreign_keys=ON` and SQLAlchemy `Base.metadata.create_all` enforcing all `CHECK`, `UNIQUE`, `NOT NULL`, and `FOREIGN KEY` constraints), or `TEST_DATABASE_URL` when running against real PostgreSQL.
  - Typed `TestEnv` fixture (`env: TestEnv`) with helper methods for seeding users/profiles/wallets/transfers via real DB inserts (all valid UUIDs!).
- **Test Coverage:**
  - Migrate all 14 existing test modules to the real async SQLAlchemy harness + valid UUIDs.
  - Add `tests/test_auth_endpoints.py` covering signup, canonical Gmail deduplication, login, deactivated-account denial, refresh rotation + reuse detection, logout, forgot/reset password, and `GET/PATCH /api/auth/me`.
  - Add targeted regression tests for every Critical & High audit bug fixed in Section 5.4.
- **Verification Gate:**
  - `ruff format --check app tests scripts`
  - `ruff check app tests scripts` (with expanded strict lint rules)
  - `mypy app`
  - `pytest -q` (100% passing)

---

## 7. Left to the Builder

- Exact Alembic revision ID naming and SQLAlchemy column index naming conventions (following `<table_name>_<columns>_idx` / `_uidx`).
- Exact SMTP async dispatch implementation (stdlib `smtplib` via `asyncio.to_thread` is sufficient with zero extra runtime dependencies).
- Exact breakdown of Pydantic response schemas across `app/schemas/*.py` while preserving existing JSON field names for Due domain routes.
