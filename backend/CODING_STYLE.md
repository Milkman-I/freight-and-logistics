# Backend Coding Style Guide (`backend/`)

Conventions for Python (`>=3.12`) and FastAPI across `backend/app/` and `backend/tests/`.

---

## 1. Layered Architecture

```
app/
├── main.py          # FastAPI app factory, CORS, lifespan, error handler
├── config.py        # Pydantic Settings (dev / live mode resolution)
├── core/            # Auth guards, DueAPIError, cryptographic helpers
├── clients/         # Stateful async clients (DueClient, VaultClient, SupabaseClient)
├── db/              # Supabase table CRUD helpers (profiles, wallets, compliance, virtual_accounts, recipients, transfers, webhooks)
├── schemas/         # Pydantic request/response models
├── routers/         # Thin HTTP routes (validation + auth + service call)
├── services/        # Stateless async domain logic (module-level functions)
└── utils/           # Pure, stateless utility helpers (money, quotes, jwt, datetime, validation, due_mappers)
```

### Why `app/services/` Uses Functions Instead of Classes
Services are **stateless** domain modules (`onboarding.py`, `transfers.py`, `wallets.py`, etc.) rather than `OnboardingService` classes:
- **No boilerplate state**: Services hold no instance state (`self`); all shared connections live in singleton clients (`get_due_client()`, `get_supabase_client()`).
- **Clean dependency injection for tests**: Public service functions accept keyword-only overrides (`*, due: DueClient | None = None, settings: Settings | None = None`) that default to singletons in production and accept fakes/mocks in `pytest`.
- **Consistent router imports**: Routers import services with `from app.services import <domain> as svc` and delegate in a single call.
- **When classes ARE used**:
  - Stateful infrastructure wrappers (`DueClient`, `VaultClient`, `SupabaseClient`)
  - Configuration & data contracts (`Settings`, Pydantic `BaseModel` schemas, `CurrentUser`)
  - Exceptions (`DueAPIError`)

---

## 2. Naming Conventions

| Kind | Convention | Examples |
|---|---|---|
| Files & modules | `snake_case`, domain noun matching across layers | `routers/virtual_accounts.py`, `services/virtual_accounts.py`, `schemas/virtual_accounts.py` |
| Router service alias | `as svc` | `from app.services import transfers as svc` |
| Public functions | `verb_noun` in `snake_case` | `create_transfer`, `list_wallets`, `get_onboarding_status` |
| Private module helpers | `_leading_underscore` in `snake_case` | `_extract_items`, `_build_quote_body`, `_link_wallet_on_due` |
| Variables & parameters | `snake_case` | `due_account_id`, `usd_minor`, `tx_row` |
| Constants & lookup maps | `UPPER_SNAKE_CASE` | `DUE_KYC_STATUS_MAP`, `_CRYPTO_CURRENCIES`, `_EVENT_HANDLERS` |
| Schemas & models | `PascalCase` with `*Request` / `*Response` suffix | `CreateTransferRequest`, `OnboardingStatusResponse` |
| Clients & exceptions | `PascalCase` | `DueClient`, `VaultClient`, `DueAPIError` |
| Test files & functions | `test_<area>.py` / `test_<behavior>` | `test_webhooks.py`, `test_webhook_invalid_payload_returns_400` |

---

## 3. Function Signatures, Types & Line Length

- **Line length**: **100 characters** (`[tool.ruff] line-length = 100` in [pyproject.toml](pyproject.toml)) for function bodies and expressions.
- **Function signatures & `Field(...)` declarations**:
  - Keep `def` / `async def` signatures with **5 or fewer arguments** and Pydantic `Field(...)` declarations on **one line only**.
  - Format `def` / `async def` signatures with **more than 5 arguments** as **multi-line** (one parameter per line with trailing comma).
- **Modern Python 3.12+ types**:
  - Always annotate all function parameters and return types.
  - Use built-in generics and `|` unions (`dict[str, Any]`, `list[dict[str, Any]]`, `str | None`, `-> None`), never `Optional`, `List`, or `Dict` from `typing`.
  - Use `Annotated[CurrentUser, Depends(get_current_user)]` in router handlers, or router/route `dependencies=[Depends(...)]` when the handler does not use the `user` object.

```python
async def list_wallets(user: CurrentUser) -> list[dict[str, Any]]:

async def create_transfer(user: CurrentUser, payload: CreateTransferRequest, *, due: DueClient | None = None, vault_client: VaultClient | None = None, settings: Settings | None = None) -> dict[str, Any]:
```

---

## 4. Control Flow, Errors & Reliability

- **Early returns & shallow nesting**: Validate prerequisites first and return/raise early. Extract long blocks into focused `_helper` functions or use dispatch dictionaries (like `_EVENT_HANDLERS` in [app/services/webhooks.py](app/services/webhooks.py)).
- **Uniform errors**: Raise `DueAPIError(status_code, code, message, ...)` for domain, validation, and upstream Due errors; avoid plain-string `HTTPException`.
- **Idempotency & Due ↔ Supabase sync**:
  - Use `upsert_one(..., on_conflict=...)` instead of `insert_one` for Due-backed records (`wallets`, `virtual_accounts`, `recipients`, `transfers`).
  - When a Due `POST` can conflict on retry (`409` / duplicate `externalId` or address), recover the existing resource via `GET` and persist it locally.
- **Shared helpers**: Reuse `extract_items` ([app/clients/due.py](app/clients/due.py)) and auth guards (`require_due_account`, `require_verified_user`, `get_optional_due_account_id` in [app/core/auth.py](app/core/auth.py)).

---

## 5. Docstrings & Comments

- **Public functions, classes, and routers**: Write a concise **1-line docstring** stating what it does.
- **Inline comments**: Explain the non-obvious **why** (e.g., why a record is persisted before a secondary call, or why a status transition is guarded), not what the syntax already says.

---

## 6. Verification Commands

Run from `backend/` before committing:

```powershell
.venv\Scripts\ruff.exe format app tests
.venv\Scripts\ruff.exe check app tests
.venv\Scripts\pytest.exe -q
```
