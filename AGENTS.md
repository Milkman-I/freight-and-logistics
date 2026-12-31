# AGENTS.md — F&L Project Instructions

Read [docs/README.md](docs/README.md) first for architecture boundaries and permanent invariants.

## Workflow (`docs/tasks/` + `docs/implementation/`)

- Every new backend task has a matching pair:
  - `docs/tasks/<NNN>-<slug>.md` (goal, scope, acceptance criteria)
  - `docs/implementation/<NNN>-<slug>.md` (approach, files changed, verification)
- Never place temporary plans or specs outside `docs/tasks/` and `docs/implementation/`.

## Non-Negotiable Backend Rules

- **Pure DB reads:** User `GET` endpoints read PostgreSQL only (never trigger Due sync/polling).
- **Lock-free PostgreSQL:** Never use `SELECT ... FOR UPDATE` or manual DB locks, and never hold a DB transaction open across outbound HTTP calls. Use atomic conditional `UPDATE ... WHERE` / `INSERT ... ON CONFLICT DO UPDATE ... WHERE` and schema constraints.
- **Money precision:** Always use `decimal.Decimal` backed by SQL `NUMERIC` (never `float`).
- **Schema changes:** Always add an Alembic migration under `backend/alembic/versions/`.
- **Single source of truth:** Read `backend/app/routers/`, `backend/app/db/models.py`, and `backend/app/banks/` directly instead of duplicating them in docs.
- **Conventions & Due API:** Follow [backend/CODING_STYLE.md](backend/CODING_STYLE.md) and consult [docs/due-api/README.md](docs/due-api/README.md) before changing Due integrations.

## Backend Verification (Required Before Finishing)

Run from `backend/`:

```powershell
.venv\Scripts\ruff.exe format --check app tests alembic
.venv\Scripts\ruff.exe check app tests alembic
.venv\Scripts\mypy.exe app
.venv\Scripts\pytest.exe -q
```
