# Backend Coding Style Guide (`backend/`)

Conventions for Python (`>=3.12`), FastAPI, SQLAlchemy 2.0, and Alembic across `backend/app/`, `backend/tests/`, and `backend/scripts/`.

---

## 1. Layered Architecture

```
backend/
├── alembic/         # Async Alembic migrations (0001_initial_schema.py, ...)
├── scripts/         # Operational CLIs & native PostgreSQL tooling
├── tests/           # Async pytest suite (real SQLAlchemy + respx HTTP mocks)
└── app/
    ├── main.py      # FastAPI app factory, CORS, lifespan, error handler
    ├── config.py    # Pydantic Settings (dev / live mode resolution)
    ├── banks/       # Country/rail bank schema definitions & registry
    ├── core/        # Auth guards, StrEnum domain types, AppError hierarchy, Due error mapping, rate limiting, crypto
    ├── clients/     # External I/O clients (DueClient, VaultClient, SMTP email)
    ├── db/          # SQLAlchemy 2.0 ORM models, async session lifecycle, typed repositories
    │                # (models.py, session.py, auth_tokens.py, profiles.py, wallets.py,
    │                #  compliance.py, virtual_accounts.py, recipients.py, transfers.py)
    ├── schemas/     # Typed Pydantic request/response models
    ├── routers/     # Thin HTTP routes (auth, onboarding, compliance, wallets,
    │                #  virtual_accounts, recipients, transfers, meta, admin, sandbox, health)
    ├── services/    # Stateless async domain logic (auth, onboarding, compliance, wallets,
    │                #  virtual_accounts, recipients, transfers, pricing, meta, admin, sandbox)
    └── utils/       # Pure, stateless helpers (datetime, money, validation, due_mappers)
```

### Why `app/services/` Uses Functions Instead of Classes
Services are **stateless** domain modules (`auth.py`, `onboarding.py`, `transfers.py`, `pricing.py`, etc.) rather than `*Service` classes:
- **No boilerplate state**: Services hold no instance state (`self`); shared HTTP connections live in `get_due_client()`, and database work opens short-lived async sessions via `session_scope()`.
- **Clean dependency injection for tests**: Public service functions accept keyword-only overrides (`*, due: DueClient | None = None, settings: Settings | None = None`) that default to singletons in production and accept fakes/mocks in `pytest`.
- **Consistent router imports**: Routers import services with `from app.services import <domain> as svc` and delegate in a single call.
- **When classes ARE used**:
  - Stateful infrastructure wrappers (`DueClient`, `VaultClient`, `SlidingWindowRateLimiter`)
  - ORM models (`Base`, `Profile`, `RefreshToken`, `PasswordResetToken`, `Wallet`, `Endorsement`, `InformationRequest`, `ComplianceSubmission`, `VirtualAccount`, `Recipient`, `Transfer`)
  - Configuration & data contracts (`Settings`, Pydantic `BaseModel` schemas, `CurrentUser`)
  - Exceptions (`AppError`, `InvalidInputError`, `AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `ConflictError`, `RateLimitError`, `TransferLimitError`, `ServiceUnavailableError`, `DatabaseError`, `DueUpstreamError`)

---

## 2. Naming Conventions

| Kind | Convention | Examples |
|---|---|---|
| Files & modules | `snake_case`, domain noun matching across layers | `routers/virtual_accounts.py`, `services/virtual_accounts.py`, `schemas/virtual_accounts.py`, `db/virtual_accounts.py` |
| Router service alias | `as svc` | `from app.services import transfers as svc` |
| Public functions | `verb_noun` in `snake_case` | `create_transfer`, `list_wallets`, `get_onboarding_status` |
| Private module helpers | `_leading_underscore` in `snake_case` | `_build_quote_body`, `_link_wallet_on_due`, `_to_async_url` |
| Variables & parameters | `snake_case` | `due_account_id`, `usd_equivalent`, `tx_row` |
| Constants & lookup maps | `UPPER_SNAKE_CASE` | `DUE_KYC_STATUS_MAP`, `_SUBMISSION_STATUS_ORDER`, `BANK_REGISTRY` |
| Schemas & ORM models | `PascalCase` (`*Request` / `*Response` for API schemas) | `CreateTransferRequest`, `OnboardingStatusResponse`, `Profile`, `Transfer` |
| Clients & exceptions | `PascalCase` | `DueClient`, `VaultClient`, `AppError`, `DueUpstreamError` |
| Test files & functions | `test_<area>.py` / `test_<behavior>` | `test_auth.py`, `test_recipients_and_transfers.py`, `test_migration_script.py` |

---

## 3. Formatting, Signatures & Types

- **Formatting**: Format strictly with `ruff format` (`line-length = 100` in [pyproject.toml](pyproject.toml)). Do not hand-format against `ruff format`.
- **Money, fees, FX rates & limits**: Always use `decimal.Decimal` (backed by SQL `NUMERIC` columns); never use `float` for monetary amounts, fees, or transfer limits.
- **Identifiers**: Use `uuid.UUID` for entity path parameters and primary/foreign keys (matching `Uuid(as_uuid=True)` ORM columns).
- **Modern Python 3.12+ & strict mypy**:
  - Always annotate all function parameters and return types (`disallow_untyped_defs = true`).
  - Use built-in generics and `|` unions (`list[WalletResponse]`, `str | None`, `-> None`), never `Optional`, `List`, or `Dict` from `typing`.
  - Prefer typed Pydantic response models and ORM instances over bare `dict[str, Any]` or `Any`.
  - Use `Annotated[CurrentUser, Depends(get_current_user)]` in router handlers, or route `dependencies=[Depends(...)]` when the handler does not inspect the user object.

```python
async def list_wallets(user: CurrentUser) -> list[WalletResponse]: ...


async def create_transfer(
    user: CurrentUser,
    payload: CreateTransferRequest,
    *,
    due: DueClient | None = None,
    vault_client: VaultClient | None = None,
    settings: Settings | None = None,
) -> TransferResponse: ...
```

---

## 4. Control Flow, Transactions & Reliability

- **Early returns & shallow nesting**: Validate prerequisites first and return/raise early. Extract long blocks into focused `_helper` functions.
- **Short atomic SQLAlchemy transactions**:
  - Open sessions via `async with session_scope() as session:` and commit only after the local DB writes for that unit of work complete.
  - **Never** hold an open database transaction across outbound Due HTTP calls — perform DB reads, close/exit the DB transaction before calling `DueClient`, then open a short transaction to persist the result.
- **Uniform errors**:
  - Raise a typed `AppError` subclass (`InvalidInputError`, `AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `ConflictError`, `RateLimitError`, `TransferLimitError`, `ServiceUnavailableError`, `DatabaseError`, `DueUpstreamError`) instead of plain-string `HTTPException`.
  - Catch `SQLAlchemyError` in repository/service boundaries and map it via `translate_db_error(exc)` ([app/db/session.py](app/db/session.py)) so raw SQL details never leak to API clients.
- **Idempotency & Due ↔ PostgreSQL sync**:
  - Use `DueClient.post_or_recover(...)` ([app/clients/due.py](app/clients/due.py)) when a Due `POST` can return `409 Conflict` on retry so the existing Due resource is recovered via `GET` and persisted locally.
  - Use repository upsert helpers (`save_*` in `app/db/*.py`) for Due-backed records (`wallets`, `virtual_accounts`, `recipients`, `transfers`, `endorsements`, `information_requests`, `compliance_submissions`).
- **Shared helpers**: Reuse `extract_items` and `require_field` ([app/clients/due.py](app/clients/due.py)), `canonicalize_email` ([app/utils/validation.py](app/utils/validation.py)), and auth guards (`get_current_user`, `require_due_account`, `require_verified_user`, `get_optional_due_account_id` in [app/core/auth.py](app/core/auth.py)).

---

## 5. Docstrings & Comments

- **Public functions, classes, and routers**: Write a concise **1-line docstring** stating what it does.
- **Inline comments**: Explain the non-obvious **why** (e.g., why a transaction closes before a Due HTTP call, or why a status transition is guarded), not what the syntax already says.

---

## 6. Verification Commands

Run from `backend/` before committing:

```powershell
.venv\Scripts\ruff.exe format --check app tests scripts
.venv\Scripts\ruff.exe check app tests scripts
.venv\Scripts\mypy.exe app scripts/migrate_from_supabase.py
.venv\Scripts\pytest.exe -q
```
