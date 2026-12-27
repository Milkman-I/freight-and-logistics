# Backend Native PostgreSQL, FastAPI Auth & Codebase Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove all Supabase dependencies from `backend/` by migrating to native PostgreSQL 15+ (SQLAlchemy 2.0 async + `asyncpg` + Alembic) with FastAPI-owned Argon2id/JWT/rotating-refresh-token auth and forced password reset for migrated users, while fixing all Critical/High/Medium/Low audit issues, types, naming, file ordering, duplicated helpers, scripts, and test constraints.

**Architecture:** Async SQLAlchemy 2.0 ORM models in `app/db/models.py` mirror the existing Postgres schema 1:1 (preserving UUID and bigint PKs, `CHECK` constraints, FK indexes, and partial unique indexes) while adding `profiles.{canonical_email,password_hash,must_reset_password}`, `refresh_tokens`, and `password_reset_tokens`. Thin async repositories in `app/db/*.py` own short atomic transactions and never wrap external Due HTTP calls; FastAPI auth in `app/routers/auth.py` + `app/services/auth.py` verifies HS256 access tokens locally and rotates hashed refresh tokens with family reuse-detection. Tests run against real SQLAlchemy DDL (`sqlite+aiosqlite:///:memory:` with `PRAGMA foreign_keys=ON` by default, or `TEST_DATABASE_URL` for PostgreSQL).

**Tech Stack:** Python `>=3.12`, FastAPI `>=0.115`, SQLAlchemy `>=2.0.36` (async), `asyncpg`, Alembic, `pwdlib[argon2]`, `PyJWT`, `httpx`, `cryptography`, `pytest`/`pytest-asyncio`/`respx`/`aiosqlite`, Ruff, `mypy`.

**Spec:** [docs/superpowers/specs/2026-12-27-backend-postgres-auth-cleanup-design.md](../../specs/2026-12-27-backend-postgres-auth-cleanup-design.md)

## Global Constraints

- Scope is `backend/` only on branch `dev` (do NOT modify `frontend/`, `mobile/`, `telegram_bot/`, or touch the live VPS `72.62.235.205`).
- No Docker / Docker Compose files; target native PostgreSQL 15+ (`postgresql+asyncpg://...`) and native `pg_dump` in scripts.
- Zero `supabase` imports, dependencies, or `SUPABASE_*` config remaining in `backend/`.
- Preserve existing UUID PKs (`profiles`, `wallets`, `virtual_accounts`, `recipients`, `transfers`) and `bigint` identity PKs (`endorsements`, `information_requests`, `compliance_submissions`).
- Preserve unified error JSON envelope `{"detail": {"code": ..., "message": ..., "fields": ...}}`.
- Preserve `telegram_bot/` compatibility on `GET /api/admin/users` (`{"defaults": ..., "users": [...]}` including `effective_app_fee_bps` and `effective_app_fee_amount`, with `limit`/`offset` optional).
- Never hold DB transactions open across external Due HTTP calls.
- All monetary config, fees, and transfer limits use `Decimal` (never `float`).
- All files in `backend/` use LF (`\n`) line endings, pass `ruff format --check app tests scripts`, `ruff check app tests scripts`, `mypy app`, and `pytest -q`.

## Review Focus

1. **Reused rotated refresh token revokes entire session family:** Presenting an already-rotated refresh token must revoke every active token in that `family_id` and return `401 invalid_refresh_token` so a stolen token cannot keep refreshing silently (pinned in Task 4).
2. **Migrated user cannot bypass forced password reset via login OR refresh:** A profile with `password_hash=None` or `must_reset_password=True` must receive `403 password_reset_required` on `/api/auth/login` and `/api/auth/refresh` until `/api/auth/reset-password` completes (pinned in Task 4).
3. **Opaque (non-JWT) quote token limit enforcement cannot double-count OR bypass via replay:** A transfer >50% of `daily_transfer_limit_usd` with a non-JWT quote token must succeed (no double-counting), and an over-limit transfer that fails post-check must still fail on idempotent retry with the same `external_id` (pinned in Task 7).
4. **Invalid non-UUID path IDs never reach Postgres as `22P02` 500s:** Sending `/api/transfers/not-a-uuid`, `/api/wallets/not-a-uuid/balance`, `/api/recipients/not-a-uuid`, `/api/virtual-accounts/not-a-uuid`, or `/api/admin/users/not-a-uuid/status` must return `422` validation errors (pinned in Tasks 6 & 7).
5. **Deactivated user synced from Due during `require_verified_user` is blocked immediately:** If a locally active user is marked `deactivated` on Due and `require_verified_user` triggers `sync_profile_from_due`, the request must fail with `403 account_blocked` rather than proceeding (pinned in Task 4).

---

## File Structure Overview

- **Config & Tooling:** `backend/.gitattributes` (new), `backend/pyproject.toml`, `backend/.env.example`, `backend/CODING_STYLE.md`, `backend/app/config.py`, `backend/app/main.py`
- **Database & Migrations:** `backend/app/db/models.py` (new), `backend/app/db/session.py` (new), `backend/app/db/auth_tokens.py` (new), `backend/app/db/{profiles,wallets,compliance,virtual_accounts,recipients,transfers}.py`, `backend/alembic.ini` (new), `backend/alembic/env.py` (new), `backend/alembic/versions/0001_initial_schema.py` (new); delete `backend/app/clients/supabase.py`
- **Auth & Core:** `backend/app/core/{security,auth,errors,due_errors}.py`, `backend/app/core/rate_limit.py` (new), `backend/app/schemas/auth.py`, `backend/app/services/auth.py` (new), `backend/app/routers/auth.py` (new)
- **Clients, Utils, Pricing & Banks:** `backend/app/clients/{due,vault}.py`, `backend/app/utils/{money,due_mappers,validation,jwt}.py`, `backend/app/services/fees.py`, `backend/app/services/pricing.py` (new; deletes `backend/app/utils/quotes.py`), `backend/app/banks/{base,registry,bank_*}.py`
- **Domain Schemas, Services & Routers:** `backend/app/{schemas,services,routers}/{admin,compliance,health,meta,onboarding,recipients,sandbox,transfers,virtual_accounts,wallets}.py`
- **Scripts:** `backend/scripts/backup_fandl_db.sh`, `backend/scripts/.db_env.example`, `backend/scripts/init_vault_credential.py`, `backend/scripts/migrate_from_supabase.py` (new), `backend/scripts/setup_local_postgres.sql` (new)
- **Tests:** `backend/tests/conftest.py`, `backend/tests/test_db_models.py` (new), `backend/tests/test_db_repositories.py` (new), `backend/tests/test_auth_endpoints.py` (new), `backend/tests/test_migrate_script.py` (new), plus migrated & expanded existing 14 `backend/tests/test_*.py`

---

### Task 1: Dependencies, Tooling, Line Endings & Settings Refactor

**Files:**
- Create: `backend/.gitattributes`
- Modify: `backend/pyproject.toml`
- Modify: `backend/.env.example`
- Modify: `backend/app/config.py`
- Test: `backend/tests/test_security_and_config.py`

**Interfaces:**
- Produces: `Settings` (`app/config.py`) with `database_url: str`, `jwt_secret_key: str`, `jwt_access_token_ttl_minutes: int = 15`, `jwt_refresh_token_ttl_days: int = 30`, `password_reset_token_ttl_minutes: int = 60`, `frontend_base_url: str`, `smtp_host/port/username/password/from_email/use_tls`, `auth_rate_limit_enabled: bool = True`, `auth_login_rate_limit: int = 10`, `auth_rate_limit_window_seconds: int = 60`, `trusted_proxy_ips: str = "127.0.0.1,::1"`, `default_app_fee_bps: int = 250` (`-1000..10000`), `default_app_fee_amount: Decimal = Decimal("0")` (`>= 0`), `max_transfer_usd: Decimal = Decimal("0")` (`>= 0`), `daily_transfer_limit_usd: Decimal = Decimal("0")` (`>= 0`), `is_live`, `is_sandbox`, `cors_origins`, `trusted_proxies`, and `get_settings() -> Settings`.

- [ ] **Step 1: Install updated Python dependencies and configure `pyproject.toml` + `.gitattributes`**
  - Update `backend/pyproject.toml`: remove `supabase`, add `sqlalchemy[asyncio]>=2.0.36`, `asyncpg>=0.30.0`, `alembic>=1.14.0`, `pwdlib[argon2]>=0.2.1`, `pyjwt>=2.10.0`; add `aiosqlite>=0.20.0`, `mypy>=1.14.0` under `[project.optional-dependencies] dev`.
  - Add `[tool.ruff.lint] select = ["E", "F", "I", "UP", "B", "SIM", "RUF"]` and `[tool.mypy]` (`python_version = "3.12"`, `disallow_untyped_defs = true`, `warn_return_any = true`, `no_implicit_optional = true`).
  - Create `backend/.gitattributes` with `* text=auto eol=lf` and `*.sh text eol=lf`.
  - Run: `backend\.venv\Scripts\pip.exe install -e ".[dev]"` and verify `python -c "import sqlalchemy, asyncpg, alembic, pwdlib, jwt, aiosqlite"` exits 0.

- [ ] **Step 2: Write failing config tests in `backend/tests/test_security_and_config.py`**
  - Add assertions verifying:
    - `Settings` rejects `default_app_fee_bps` outside `[-1000, 10000]`, negative `default_app_fee_amount`, negative `max_transfer_usd`, negative `daily_transfer_limit_usd`, and short `jwt_secret_key` (`< 32` chars) when `app_env="live"`.
    - `default_app_fee_amount`, `max_transfer_usd`, and `daily_transfer_limit_usd` are `Decimal` instances.
    - `Settings` has no `supabase_url` or `supabase_service_role_key` fields; has `database_url`, `jwt_secret_key`, and `trusted_proxies`.

- [ ] **Step 3: Run config tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_security_and_config.py::test_settings_modes_normalization_and_validation -v`
  - Expected: FAIL (fields/types/validators not updated yet).

- [ ] **Step 4: Implement refactored `backend/app/config.py` and update `backend/.env.example`**
  - Replace `supabase_*` with `database_url`, `jwt_*`, `frontend_base_url`, `smtp_*`, `auth_rate_limit_*`, `trusted_proxy_ips`.
  - Use `Decimal` with `Field(default=Decimal("0"), ge=0)` for monetary settings and `Field(default=250, ge=-1000, le=10000)` for `default_app_fee_bps`.
  - Extract `_resolve_scoped_credentials` helper from `_apply_mode_defaults(self) -> Self` (reducing cyclomatic complexity below 10); group all `@property` methods together (`is_live`, `is_sandbox`, `cors_origins`, `trusted_proxies`).
  - Update `backend/.env.example` (LF line endings) to match new settings.

- [ ] **Step 5: Run config tests and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_security_and_config.py::test_settings_modes_normalization_and_validation -v`
  - Expected: PASS.

- [ ] **Step 6: Commit**
  - `git add backend/.gitattributes backend/pyproject.toml backend/.env.example backend/app/config.py backend/tests/test_security_and_config.py`
  - `git commit -m "chore(backend): switch deps to sqlalchemy/asyncpg/alembic/pwdlib and harden Settings"`

---

### Task 2: Async SQLAlchemy Models, Engine/Session, Alembic & Real SQL Test Harness

**Files:**
- Create: `backend/app/db/models.py`
- Create: `backend/app/db/session.py`
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/script.py.mako`
- Create: `backend/alembic/versions/0001_initial_schema.py`
- Delete: `backend/app/clients/supabase.py`
- Modify: `backend/tests/conftest.py`
- Create: `backend/tests/test_db_models.py`

**Interfaces:**
- Produces:
  - `app/db/models.py`: `Base`, `Profile`, `RefreshToken`, `PasswordResetToken`, `Wallet`, `Endorsement`, `InformationRequest`, `ComplianceSubmission`, `VirtualAccount`, `Recipient`, `Transfer`.
  - `app/db/session.py`: `init_db(settings: Settings | None = None) -> AsyncEngine`, `get_session_factory() -> async_sessionmaker[AsyncSession]`, `session_scope() -> AsyncIterator[AsyncSession]`, `close_db() -> None`, `translate_db_error(exc: SQLAlchemyError) -> DueAPIError`.
  - `tests/conftest.py`: `TestEnv` backed by real async SQLAlchemy engine (`sqlite+aiosqlite:///:memory:` with `PRAGMA foreign_keys=ON` or `TEST_DATABASE_URL`), `seed_profile(...) -> Profile`, `set_user(user_id: UUID, email: str) -> CurrentUser`, `make_test_settings(...) -> Settings`, `make_quote_jwt(...) -> str`.

- [ ] **Step 1: Write failing constraint tests in `backend/tests/test_db_models.py`**
  - Test that inserting/updating against real `Base.metadata`:
    - Rejects `Profile.status = "blocked"` (`IntegrityError` from `profiles_status_check`).
    - Rejects `Profile.app_fee_amount = Decimal("-1")` and `app_fee_bps = 10001`.
    - Rejects duplicate `Profile.canonical_email`.
    - Enforces partial unique indexes on `Wallet`: at most one `kind = "due_vault"` per user and at most one `is_primary = True` per user.
    - Enforces `Endorsement.status` 7-state check, `VirtualAccount.status` 4-state check, `ComplianceSubmission.status` 3-state check, and `Transfer` non-negative numeric amounts + `direction IN ('in', 'out')` + partial unique `(user_id, external_id)`.
    - Cascades delete from `Profile` to `RefreshToken`, `PasswordResetToken`, `Wallet`, etc.

- [ ] **Step 2: Run model tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_db_models.py -v`
  - Expected: FAIL (`ModuleNotFoundError: No module named 'app.db.models'`).

- [ ] **Step 3: Implement `backend/app/db/models.py` and `backend/app/db/session.py`**
  - Define SQLAlchemy 2.0 `DeclarativeBase` and all 10 ORM models with `Mapped[...]` + `mapped_column(...)`, exact `CheckConstraint`s, `ForeignKey(..., ondelete=...)`, explicit FK indexes, `JSON().with_variant(JSONB, "postgresql")`, and partial unique `Index(..., unique=True, sqlite_where=..., postgresql_where=...)` so partial unique indexes enforce identically on both SQLite tests and PostgreSQL 15+!
  - Implement `session.py` with PostgreSQL pooling (`pool_size=10`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`, `command_timeout=30`), SQLite test detection (`StaticPool` + `PRAGMA foreign_keys=ON`), `session_scope()`, `close_db()`, and `translate_db_error()`.
  - Remove `backend/app/clients/supabase.py`.

- [ ] **Step 4: Scaffold Alembic (`alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial_schema.py`)**
  - Configure async Alembic runner reading `get_settings().database_url` and targeting `Base.metadata`.
  - Write clean `0001_initial_schema.py` upgrade/downgrade migration creating all 10 tables, constraints, and indexes.

- [ ] **Step 5: Implement real SQLAlchemy `backend/tests/conftest.py`**
  - Replace `FakeSupabase`/`FakeQuery`/`FakeAuth` completely with an async SQLAlchemy engine per test (`create_all` on setup, `drop_all` + `dispose` on teardown), wiring `app.db.session` to the isolated test engine.
  - Keep `TestEnv` clean and fully type-annotated (`env: TestEnv`), with `seed_profile`, `seed_wallet`, `seed_transfer`, `set_user`, `clear_user`, `reset_rate_limiter`.

- [ ] **Step 6: Run model tests and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_db_models.py -v`
  - Expected: PASS (all DB constraints verified against real SQL!).

- [ ] **Step 7: Commit**
  - `git add backend/app/db/models.py backend/app/db/session.py backend/alembic.ini backend/alembic backend/tests/conftest.py backend/tests/test_db_models.py`
  - `git rm backend/app/clients/supabase.py`
  - `git commit -m "feat(db): add async SQLAlchemy models, Alembic baseline migration, and real SQL test harness"`

---

### Task 3: Typed Repository Layer (`app/db/*.py`)

**Files:**
- Create: `backend/app/db/auth_tokens.py`
- Modify: `backend/app/db/profiles.py`
- Modify: `backend/app/db/wallets.py`
- Modify: `backend/app/db/compliance.py`
- Modify: `backend/app/db/virtual_accounts.py`
- Modify: `backend/app/db/recipients.py`
- Modify: `backend/app/db/transfers.py`
- Create: `backend/tests/test_db_repositories.py`

**Interfaces:**
- Produces (all accept `UUID` for user/entity IDs and return typed ORM instances or `None` / `list[Model]`, zero `dict[str, Any]` DB rows):
  - `db/profiles.py`: `get_profile(user_id: UUID) -> Profile | None`, `get_profile_by_canonical_email(canonical_email: str) -> Profile | None`, `list_profiles(*, search: str | None = None, limit: int | None = None, offset: int = 0) -> list[Profile]`, `create_profile(...) -> Profile`, `update_profile(user_id: UUID, **values: object) -> Profile | None`.
  - `db/auth_tokens.py`: `create_refresh_token(...) -> RefreshToken`, `get_refresh_token_by_hash(token_hash: str) -> RefreshToken | None`, `rotate_refresh_token(old_token_id: UUID, *, user_id: UUID, family_id: UUID, new_token_hash: str, expires_at: datetime) -> RefreshToken`, `revoke_refresh_token_by_hash(token_hash: str) -> bool`, `revoke_refresh_family(family_id: UUID) -> int`, `revoke_all_user_refresh_tokens(user_id: UUID) -> int`, `create_password_reset_token(...) -> PasswordResetToken`, `consume_password_reset_and_set_password(token_hash: str, *, new_password_hash: str) -> Profile | None`.
  - `db/wallets.py`: `list_user_wallets(user_id: UUID) -> list[Wallet]`, `get_user_wallet(user_id: UUID, wallet_id: UUID) -> Wallet | None`, `get_user_vault_wallet(user_id: UUID) -> Wallet | None`, `get_user_wallet_by_address(user_id: UUID, address: str) -> Wallet | None`, `get_user_wallet_by_due_id(user_id: UUID, due_wallet_id: str) -> Wallet | None`, `save_wallet(..., make_primary: bool = False) -> Wallet` (atomic primary clear + upsert in ONE transaction!), `promote_wallet_primary(user_id: UUID, wallet_id: UUID) -> Wallet | None` (atomic in ONE transaction, returns `None` instead of raising `DueAPIError`).
  - `db/compliance.py`: `get_user_submission(user_id: UUID, due_submission_id: str) -> ComplianceSubmission | None`, `list_user_open_submissions(user_id: UUID) -> list[ComplianceSubmission]`, `save_submission(...) -> ComplianceSubmission`, `get_user_rfi(user_id: UUID, due_rfi_id: str) -> InformationRequest | None`, `list_user_rfis(user_id: UUID) -> list[InformationRequest]`, `save_rfi(...) -> InformationRequest`, `list_user_endorsements(user_id: UUID, *, codes: list[str] | None = None) -> list[Endorsement]`, `save_endorsement(...) -> Endorsement`.
  - `db/virtual_accounts.py`: `list_user_virtual_accounts(user_id: UUID) -> list[VirtualAccount]`, `get_user_virtual_account(user_id: UUID, va_id: UUID) -> VirtualAccount | None`, `get_active_virtual_account(user_id: UUID, *, wallet_id: UUID, schema_in: str, currency_in: str, rail_out: str, currency_out: str) -> VirtualAccount | None`, `save_virtual_account(...) -> VirtualAccount`.
  - `db/recipients.py`: `list_user_active_recipients(user_id: UUID) -> list[Recipient]`, `get_user_recipient(user_id: UUID, recipient_id: UUID, *, active_only: bool = False) -> Recipient | None`, `save_recipient(...) -> Recipient`, `deactivate_user_recipient(user_id: UUID, recipient_id: UUID) -> Recipient | None`.
  - `db/transfers.py`: `list_user_transfers(user_id: UUID, *, limit: int = 200) -> list[Transfer]`, `list_user_outbound_transfers_since(user_id: UUID, since: datetime, *, exclude_transfer_id: UUID | None = None) -> list[Transfer]`, `get_user_transfer(user_id: UUID, transfer_id: UUID) -> Transfer | None`, `get_user_transfer_by_external_id(user_id: UUID, external_id: str) -> Transfer | None`, `save_transfer(...) -> Transfer`.

- [ ] **Step 1: Write failing repository tests in `backend/tests/test_db_repositories.py`**
  - Test `profiles` CRUD + SQL `ILIKE` search + optional `limit`/`offset`.
  - Test `auth_tokens`: refresh token rotation (atomic revoke + insert), family revocation, and atomic `consume_password_reset_and_set_password` (sets `password_hash`, clears `must_reset_password`, marks token used, revokes all active refresh tokens).
  - Test `wallets`: atomic `save_wallet(..., make_primary=True)` and `promote_wallet_primary` switching primary without violating `wallets_one_primary_per_user_uidx`, returning `None` when wallet missing.
  - Test `transfers`: `list_user_outbound_transfers_since(..., exclude_transfer_id=...)` excludes the specified transfer ID.
  - Test `compliance`, `virtual_accounts`, `recipients` upsert idempotency (`on_conflict` semantics preserving unset metadata).

- [ ] **Step 2: Run repository tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_db_repositories.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement all 7 repository modules (`app/db/*.py`)**
  - Use SQLAlchemy 2.0 `select(...)`, `update(...)`, and dialect-safe upsert (lookup-or-insert inside short `session_scope()` transaction, or `pg_insert` where needed, translating `SQLAlchemyError` cleanly via `translate_db_error`).
  - Keep `app/db/wallets.py` pure (zero `DueAPIError` imports) and atomic for primary wallet swaps.

- [ ] **Step 4: Run repository tests and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_db_repositories.py -v`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `git add backend/app/db backend/tests/test_db_repositories.py`
  - `git commit -m "feat(db): rewrite typed async SQLAlchemy repositories with atomic wallet and token ops"`

---

### Task 4: Core Security, Rate Limiting, Auth Guards & `/api/auth/*` Endpoints

**Files:**
- Modify: `backend/app/utils/validation.py`
- Modify: `backend/app/core/security.py`
- Create: `backend/app/core/rate_limit.py`
- Modify: `backend/app/core/auth.py`
- Modify: `backend/app/schemas/auth.py`
- Create: `backend/app/services/auth.py`
- Create: `backend/app/routers/auth.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_auth_endpoints.py`
- Modify: `backend/tests/test_auth.py`
- Modify: `backend/tests/test_security_and_config.py`

**Interfaces:**
- Consumes: `Settings` (Task 1), `Profile` + `db/profiles.py` + `db/auth_tokens.py` (Tasks 2–3).
- Produces:
  - `app/utils/validation.py`: `canonicalize_email(raw_email: str) -> str`, `validate_country_code(country: str) -> str`, `validate_schema_name(schema: str) -> str`, `normalize_wallet_address(raw_address: str) -> tuple[str, str]`.
  - `app/core/security.py`: `hash_password(plain: str) -> str`, `verify_password(plain: str, hashed: str) -> bool`, `create_access_token(user_id: UUID, email: str, settings: Settings) -> tuple[str, int]`, `decode_access_token(token: str, settings: Settings) -> CurrentUser`, `generate_opaque_token() -> tuple[str, str]`, `hash_opaque_token(raw_token: str) -> str`, plus hardened `load_ec_private_key` (enforcing `ec.SECP256R1`) and `sign_ecdsa_p256_base64url` (catching `binascii.Error`).
  - `app/core/auth.py`: `get_current_user`, `get_user_profile(user_id: UUID) -> Profile`, `get_optional_due_account_id`, `require_due_account(user: CurrentUser) -> tuple[Profile, str]`, `sync_profile_from_due(user_id: UUID, due_account_id: str, *, due: DueClient | None = None) -> Profile`, `require_verified_user(user: CurrentUser, *, due: DueClient | None = None) -> tuple[Profile, str]`, `require_admin`.
  - `app/routers/auth.py`: `POST /api/auth/{signup,login,refresh,logout,forgot-password,reset-password}`, `GET /api/auth/me`, `PATCH /api/auth/me`.

- [ ] **Step 1: Write failing tests in `tests/test_auth_endpoints.py`, `tests/test_auth.py`, and `tests/test_security_and_config.py`**
  - **Review Focus #1:** Test rotating refresh token succeeds once, and replaying the old rotated refresh token returns `401 invalid_refresh_token` AND revokes the new token in the same family.
  - **Review Focus #2:** Test migrated user (`password_hash=None`, `must_reset_password=True`) gets `403 password_reset_required` on `/api/auth/login` AND on `/api/auth/refresh`, can request `/api/auth/forgot-password` + complete `/api/auth/reset-password`, and then logs in cleanly with `must_reset_password=False`.
  - **Review Focus #5:** Test `require_verified_user` when `sync_profile_from_due` returns `status="deactivated"` raises `403 account_blocked` immediately (and passes injected `due` client).
  - Test signup with Gmail canonical duplicate (`J.Doe+tag@googlemail.com` vs `jdoe@gmail.com`) -> `409 email_already_registered`, login with wrong password -> `401 invalid_credentials`, deactivated login -> `403 account_blocked`, logout revokes token, `GET /api/auth/me` never leaks `password_hash`, `PATCH /api/auth/me` locks `account_type`/`country`/`category` after `due_account_id` is set, and auth rate limiter returns `429 rate_limit_exceeded` after exceeding threshold.
  - Test `load_ec_private_key` rejects `SECP384R1` and malformed PEM with `DueAPIError(503)` / `TypeError`, and `normalize_wallet_address` rejects `""` and `"evm:"`.

- [ ] **Step 2: Run auth & security tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_auth_endpoints.py tests/test_auth.py tests/test_security_and_config.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement `validation.py`, `security.py`, `rate_limit.py`, `core/auth.py`, `schemas/auth.py`, `services/auth.py`, `routers/auth.py`, and update `app/main.py`**
  - Implement constant-time dummy Argon2id verification on missing-user login to mitigate timing enumeration.
  - Order `app/core/auth.py` linearly (`get_current_user` -> `get_user_profile` -> `get_optional_due_account_id` -> `require_due_account` -> `sync_profile_from_due` -> `require_verified_user` -> `require_admin`, zero forward calls).
  - Update `app/main.py` lifespan to close `DueClient` and `close_db()`, mount `auth.router`, and register an explicit handler for unexpected `SQLAlchemyError` via `translate_db_error`.

- [ ] **Step 4: Run auth & security tests and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_auth_endpoints.py tests/test_auth.py tests/test_security_and_config.py -v`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `git add backend/app/utils/validation.py backend/app/core backend/app/schemas/auth.py backend/app/services/auth.py backend/app/routers/auth.py backend/app/main.py backend/tests/test_auth_endpoints.py backend/tests/test_auth.py backend/tests/test_security_and_config.py`
  - `git commit -m "feat(auth): implement FastAPI JWT/Argon2id/refresh auth, forced password reset, and rate limiting"`

---

### Task 5: Clients, Utilities, Pricing & Bank Rails Hardening

**Files:**
- Modify: `backend/app/clients/due.py`
- Modify: `backend/app/clients/vault.py`
- Modify: `backend/app/utils/money.py`
- Modify: `backend/app/utils/due_mappers.py`
- Modify: `backend/app/services/fees.py`
- Create: `backend/app/services/pricing.py`
- Delete: `backend/app/utils/quotes.py`
- Modify: `backend/app/banks/base.py`, `backend/app/banks/registry.py`, and all 11 `backend/app/banks/bank_*.py`
- Modify: `backend/tests/test_clients.py`, `backend/tests/test_banks.py`

**Interfaces:**
- Produces:
  - `app/clients/due.py`: `DueClient.post_or_recover(path, *, json_body, account_id, conflict_codes, recover) -> dict[str, Any]`, hardened `paginate_items` (repeated-cursor guard) and `Retry-After` (float + HTTP-date), no production `assert`.
  - `app/clients/vault.py`: `VaultClient` using `ec.EllipticCurvePrivateKey` (zero `private_key: Any`), cached EC key, dict response validation.
  - `app/utils/money.py`: `parse_decimal`, `parse_amount` (rejects negative numbers with `DueAPIError(400)`), `parse_optional_fee` (handles `None`/`""`), `format_decimal`, `get_transfer_fee`.
  - `app/utils/due_mappers.py`: domain-ordered helpers with fixed `_resolve_va_status` (returns `"failed"` for failed/rejected), fixed `_extract_beneficiary` (handles `lastName=None`), `extract_va_fields` (validates `key`/`railOut`/`currencyOut`, uppercases `currency_out`), tightened `build_tos_url`.
  - `app/services/fees.py`: `get_user_fee(user_id: UUID, settings: Settings) -> tuple[int, Decimal]`, `apply_application_fees(target: dict[str, object], settings: Settings, *, fee_bps: int | None = None, fee_amount: Decimal | None = None) -> None`.
  - `app/services/pricing.py`: `build_quote_body(...)`, `compute_usd_amount(...)` (short-circuits zero without calling FX API, omits `"amount": "0"` leg).
  - `app/banks/*`: declarative required-field validation in `BaseBankRail` (unconditional `beneficiaryAddress`, strict string check, format checks per rail, `Decimal` fees via `apply_application_fees`, neutral `subtitle` metadata, normalized `GenericBankRail(key)`).

- [ ] **Step 1: Write failing tests in `tests/test_clients.py` and `tests/test_banks.py`**
  - `test_clients.py`: test `DueClient` `429 Retry-After` with float `"0.01"` and repeated-cursor pagination termination; test `post_or_recover`; test `VaultClient` malformed PEM returns `DueAPIError(503)` and caches key; remove old `SupabaseClient` test block.
  - `test_banks.py`: test omitting `beneficiaryAddress` fails `422` on `bank_us`, `bank_au`, `bank_mena`, `bank_swift`; test omitting `accountName` (`bank_africa`), `name` (`bank_co_breb`), `beneficiaryName` or non-18-digit CLABE (`bank_mexico`), `sortCode` (`bank_uk`), non-string values (`True`/`123`) all fail `422`; test `get_bank_rail(" BANK_FOO ").schema == "bank_foo"`; test `extract_va_fields` returns `"failed"` for failed VA and never produces `"John None"` for `lastName: None`; test `parse_amount("-5")` raises `DueAPIError(400)` and `get_transfer_fee` handles `""`.

- [ ] **Step 2: Run client & bank tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_clients.py tests/test_banks.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement client, util, pricing/fees, and bank rail refactors**
  - Delete `backend/app/utils/quotes.py` after moving logic to `backend/app/services/pricing.py` (update import in `app/services/transfers.py` temporarily if needed or coordinate cleanly).
  - Deduplicate IBAN and required-field recipient validation into `BaseBankRail` so all 11 rails stay concise and consistent.
  - Reorder methods cleanly in `VaultClient`, `BaseBankRail`, and `due_mappers.py`.

- [ ] **Step 4: Run client & bank tests and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_clients.py tests/test_banks.py -v`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `git add backend/app/clients backend/app/utils backend/app/services/fees.py backend/app/services/pricing.py backend/app/banks backend/tests/test_clients.py backend/tests/test_banks.py`
  - `git rm backend/app/utils/quotes.py`
  - `git commit -m "refactor(core): harden Due/Vault clients, Decimal fees/pricing, mappers, and bank rail validation"`

---

### Task 6: Admin, Meta, Health, Onboarding, Compliance & Sandbox Services/Routers

**Files:**
- Modify: `backend/app/schemas/{admin,onboarding,sandbox}.py`, create `backend/app/schemas/meta.py` (if needed)
- Modify: `backend/app/services/{admin,meta,onboarding,compliance,sandbox}.py`
- Modify: `backend/app/routers/{admin,health,meta,onboarding,compliance,sandbox}.py`
- Modify: `backend/tests/{test_admin,test_meta_and_fx,test_onboarding,test_compliance,test_sandbox}.py`

**Interfaces:**
- Produces:
  - `routers/admin.py` + `services/admin.py`: `user_id: UUID`, `UpdateUserStatusRequest(status: Literal["active", "deactivated"])`, `UpdateUserFeesRequest(app_fee_bps: int | None, app_fee_amount: Decimal | None = Field(default=None, ge=0))`, `AdminUsersListResponse` + `AdminUserResponse` preserving `effective_app_fee_*` and `{"defaults", "users"}`, optional `limit`/`offset`.
  - `routers/health.py`: `get_health() -> dict[str, str]`.
  - `routers/meta.py` + `services/meta.py`: `list_fx_markets`, matching router/service order, `Path` validation on `list_institutions`, `RuntimeConfigResponse`.
  - `routers/onboarding.py` + `services/onboarding.py`: `create_kyc_link`, `TosLinkResponse`, `KycLinkResponse`, URL scheme validation (`http://`/`https://`), `due.post_or_recover` on 409, dead code removed.
  - `routers/compliance.py` + `services/compliance.py`: `validate_schema_name(code)` path-traversal guard, `sync_endorsements` (paginated), `create_submission_hosted_link`, `create_rfi_hosted_link`, `ComplianceTask.submission_id: str | None`, validated DB status writes, URL-encoded `token: str`, clean public/private ordering with zero forward calls.
  - `routers/sandbox.py` + `services/sandbox.py`: `Literal["FINAL", "RETRY"]`, `-> Self`, `virtual_account_id: UUID | None`, empty `{}` details -> `409 virtual_account_pending`.

- [ ] **Step 1: Write/update failing tests across `test_admin.py`, `test_meta_and_fx.py`, `test_onboarding.py`, `test_compliance.py`, `test_sandbox.py`**
  - Migrate fixtures to real SQLAlchemy `env` with valid UUIDs and typed `env: TestEnv`.
  - **Review Focus #4 (partial):** Test `PATCH /api/admin/users/not-a-uuid/status` -> `422`.
  - Test `PATCH /api/admin/users/{id}/status` with `"deactivated"` succeeds and `"blocked"` -> `422`; negative `app_fee_amount` -> `422`; `GET /api/admin/users` preserves `effective_app_fee_*` and optional `limit`/`offset`.
  - Test `POST /api/compliance/endorsements/..%2Faccounts` or `bad$code` -> `422`; unmatched RFI produces `ComplianceTask(submission_id=None, information_request_id=...)`.
  - Test `POST /api/onboarding/tos/link` rejects `javascript:alert(1)` -> `422`.
  - Test `POST /api/dev/payin` on VA with `details={}` -> `409`.

- [ ] **Step 2: Run these 5 test suites to verify failures**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_admin.py tests/test_meta_and_fx.py tests/test_onboarding.py tests/test_compliance.py tests/test_sandbox.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Refactor schemas, services, and routers for `admin`, `health`, `meta`, `onboarding`, `compliance`, and `sandbox`**
  - Import `CurrentUser` from `app.schemas.auth` directly across all routers and services.
  - Enforce clean function ordering, accurate naming, typed response models, and LF line endings.

- [ ] **Step 4: Run these 5 test suites and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_admin.py tests/test_meta_and_fx.py tests/test_onboarding.py tests/test_compliance.py tests/test_sandbox.py -v`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `git add backend/app/schemas backend/app/services backend/app/routers backend/tests/test_admin.py backend/tests/test_meta_and_fx.py backend/tests/test_onboarding.py backend/tests/test_compliance.py backend/tests/test_sandbox.py`
  - `git commit -m "refactor(api): migrate admin, meta, onboarding, compliance, and sandbox to SQLAlchemy with audit fixes"`

---

### Task 7: Wallets, Virtual Accounts, Recipients & Transfers Services/Routers + E2E Tests

**Files:**
- Modify: `backend/app/schemas/{wallets,virtual_accounts,transfers}.py`
- Modify: `backend/app/services/{wallets,virtual_accounts,recipients,transfers}.py`
- Modify: `backend/app/routers/{wallets,virtual_accounts,recipients,transfers}.py`
- Modify: `backend/tests/{test_wallets,test_virtual_accounts,test_recipients,test_transfers,test_e2e_two_accounts_multi_rail}.py`

**Interfaces:**
- Produces:
  - `wallets`: `wallet_id: UUID`, atomic primary wallet operations, `settings` DI on `create_vault_wallet`, `due.post_or_recover` + paginated recovery, `due` passed to `require_verified_user`, `WalletResponse` / `WalletListResponse`.
  - `virtual_accounts`: `account_id: UUID`, normalized `schema_in`, replaced (not `|=`) approved endorsements after Due sync, fixed `_resolve_channel_endorsements`, `require_field(va, "key")`, `list_micro_deposits`, `_upsert_virtual_account`, `VirtualAccountResponse` / `VirtualAccountListResponse`.
  - `recipients`: `recipient_id: UUID`, normalized `schema` before `bank_*` validation, `active_only=True` on delete, `sync: bool = True` on `get_recipient`, `_upsert_recipient`, `RecipientResponse` / `RecipientListResponse`.
  - `transfers`: `transfer_id: UUID`, fixed post-check daily limit (`exclude_transfer_id`) AND replay limit enforcement before funding, `intent`/`signables` + `fxRate` validation, `create_funding_address`, `list_transfer_information_requests`, `_precheck_and_resolve_quote_usd`, `due.post_or_recover`, clean section ordering with zero forward calls, `TransferResponse` / `TransferExecutionResponse`.

- [ ] **Step 1: Write/update failing tests across `test_wallets.py`, `test_virtual_accounts.py`, `test_recipients.py`, `test_transfers.py`, `test_e2e_two_accounts_multi_rail.py`**
  - Migrate all fixtures to real SQLAlchemy `env` with valid UUIDs and typed `env: TestEnv`.
  - **Review Focus #3:** Add tests in `test_transfers.py` verifying:
    - Opaque non-JWT quote token for `$800` with `daily_transfer_limit_usd=1000` succeeds (proving post-check does NOT double-count `$800 + $800`).
    - Opaque non-JWT quote token for `$1200` with `daily_transfer_limit_usd=1000` fails `429`, AND retrying with the exact same `external_id` STILL fails `429` (proving replay cannot bypass limits!).
  - **Review Focus #4 (remaining):** Test invalid non-UUID path params return `422` on `/api/wallets/bad/balance`, `/api/virtual-accounts/bad`, `/api/recipients/bad`, `/api/transfers/bad`.
  - Test `recipients`: uppercase `"BANK_US"` still runs `BankUSRail` validation (rejects missing `beneficiaryAddress` / `routingNumber`); deleting an already-deleted recipient returns `404`.
  - Test `virtual_accounts`: uppercase `"BANK_US"` normalizes cleanly; a locally approved endorsement that Due sync reports as `"revoked"` is rejected with `400 endorsement_required`.
  - Test `test_e2e_two_accounts_multi_rail.py`: include `beneficiaryAddress` and all required bank fields, refactor into focused helper functions so complexity stays `<= 10`.

- [ ] **Step 2: Run these 5 test suites to verify failures**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_wallets.py tests/test_virtual_accounts.py tests/test_recipients.py tests/test_transfers.py tests/test_e2e_two_accounts_multi_rail.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Refactor schemas, services, and routers for `wallets`, `virtual_accounts`, `recipients`, and `transfers`**
  - Use `app/services/pricing.py` and `app/services/fees.py` (zero `float` fees/limits).
  - Ensure `TransferQuoteRequest` rejects or strips zero-amount legs cleanly so Due never receives `"amount": "0"` on the unspecified leg.
  - Ensure all services pass injected `due` to `require_verified_user(user, due=due)`.

- [ ] **Step 4: Run these 5 test suites and verify pass**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_wallets.py tests/test_virtual_accounts.py tests/test_recipients.py tests/test_transfers.py tests/test_e2e_two_accounts_multi_rail.py -v`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `git add backend/app/schemas backend/app/services backend/app/routers backend/tests/test_wallets.py backend/tests/test_virtual_accounts.py backend/tests/test_recipients.py backend/tests/test_transfers.py backend/tests/test_e2e_two_accounts_multi_rail.py`
  - `git commit -m "refactor(api): migrate wallets, VAs, recipients, and transfers to SQLAlchemy and fix limit/validation bugs"`

---

### Task 8: Scripts, Supabase Data Migration Tool, Docs & Full Verification Gate

**Files:**
- Modify: `backend/scripts/backup_fandl_db.sh`
- Modify: `backend/scripts/.db_env.example`
- Modify: `backend/scripts/init_vault_credential.py`
- Create: `backend/scripts/migrate_from_supabase.py`
- Create: `backend/scripts/setup_local_postgres.sql`
- Create: `backend/tests/test_migrate_script.py`
- Modify: `backend/CODING_STYLE.md`

**Interfaces:**
- Produces:
  - `scripts/migrate_from_supabase.py`: CLI accepting `--source-url` (`SUPABASE_DB_URL`), `--target-url` (`DATABASE_URL`), `--dry-run`; copies `public.profiles` (with `password_hash=None`, `must_reset_password=True`, computed `canonical_email`) + all 7 child tables in FK order inside a single transaction, resets `bigint` identity sequences (`setval`), and verifies `source_count == target_count` for all 8 tables.
  - `scripts/backup_fandl_db.sh`: native `pg_dump` (no Docker), reads credentials safely via `PGPASSFILE` or env vars (never exposing password on CLI args), `trap 'rm -f "$TMP_FILE"' EXIT`.
  - `scripts/setup_local_postgres.sql`: idempotent SQL to create `fandl_app` role and `fandl` database on native PostgreSQL 15+.

- [ ] **Step 1: Write failing tests for `migrate_from_supabase.py` in `backend/tests/test_migrate_script.py`**
  - Seed a source SQLite/SQLAlchemy DB with Supabase-shaped `profiles` (no `password_hash`/`canonical_email`/`must_reset_password`) + rows in all 7 child tables.
  - Run migration helper in `--dry-run` mode -> target remains empty, reports expected counts.
  - Run migration helper for real -> all 8 tables copied with matching row counts, `profiles.password_hash is None`, `profiles.must_reset_password is True`, `profiles.canonical_email` normalized properly, and re-running is idempotent.

- [ ] **Step 2: Run migration script tests to verify they fail**
  - Run: `backend\.venv\Scripts\pytest.exe tests/test_migrate_script.py -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement `scripts/migrate_from_supabase.py`, `scripts/setup_local_postgres.sql`, and harden existing scripts + `CODING_STYLE.md`**
  - Update `backup_fandl_db.sh` (native `pg_dump`, no Docker, `trap` cleanup, no password in CLI args).
  - Scrub real Supabase project ref from `.db_env.example` -> `<PROJECT_REF>` / native Postgres template.
  - Harden `init_vault_credential.py` (`os.chmod(env_path, 0o600)` on POSIX, `extract_items`, `require_field`).
  - Update `backend/CODING_STYLE.md` to reflect SQLAlchemy 2.0 + Alembic, FastAPI Auth, `Decimal` money rules, Ruff + `mypy` commands, and remove all stale `webhooks`/`usd_minor`/`SupabaseClient` references.

- [ ] **Step 4: Normalize all line endings to LF across `backend/` and run full verification gate**
  - Run:
    - `backend\.venv\Scripts\ruff.exe format --check app tests scripts`
    - `backend\.venv\Scripts\ruff.exe check app tests scripts`
    - `backend\.venv\Scripts\mypy.exe app`
    - `backend\.venv\Scripts\pytest.exe -q`
    - Verify zero `supabase` imports remain in `backend/app/` and zero CRLF files remain in `backend/`.
  - Expected: 0 format issues, 0 lint errors, 0 mypy errors, 100% tests passing.

- [ ] **Step 5: Commit**
  - `git add backend/scripts backend/CODING_STYLE.md backend/tests/test_migrate_script.py`
  - `git commit -m "chore(backend): add supabase-to-postgres migration script, native pg_dump backup, and updated style guide"`
