# F&L Agent Guide (Permanent Invariants)

Minimal, stable architecture rules for AI agents and developers. Do **not** duplicate volatile route lists, table columns, or bank schemas here—read the code directly as the source of truth.

---

## 1. System Boundaries

- **Single-server deployment:** FastAPI backend (`backend/`) + PostgreSQL (`docker-compose.yml`, Debian Trixie containers).
- **Clients:** Web (`frontend/`) and Mobile (`mobile/`) talk only to FastAPI—never directly to Due or PostgreSQL.
- **External provider:** Due Network (`/v1` & `/fx`) accessed exclusively through `backend/app/clients/due/`.

---

## 2. Non-Negotiable Backend Invariants

- **Pure DB reads:** All user `GET` endpoints read PostgreSQL only—never trigger Due polling/sync on user reads.
- **Lock-free PostgreSQL:** Never use `SELECT ... FOR UPDATE` or manual DB locks, and **never** hold an open DB transaction across outbound HTTP calls. Use atomic conditional `UPDATE ... WHERE`, `INSERT ... ON CONFLICT DO UPDATE ... WHERE`, and schema constraints.
- **Money precision:** Always use `decimal.Decimal` backed by SQL `NUMERIC`—never `float`.
- **Due ↔ DB sync:** Real-time Ed25519-verified webhooks (`POST /api/webhooks/due`, deduplicated on event `id`, newer-wins timestamps) + background reconciliation + drift check.
- **Auth & errors:** Argon2id password hashes, HS256 access JWT + rotating refresh token families, timing-safe `X-Admin-Key`, typed `AppError` subclasses (never leak raw SQL or forward upstream Due `401`s).
- **Schema changes:** Always managed via Alembic migrations (`backend/alembic/versions/`).

---

## 3. Source of Truth Map

| Need | Read |
|---|---|
| Backend style & layer rules | `backend/CODING_STYLE.md` |
| HTTP contracts | `backend/app/routers/` + `backend/app/schemas/` (or `/docs` in dev) |
| Database schema | `backend/app/db/models.py` + `backend/alembic/versions/` |
| Bank rails & validation | `backend/app/banks/` |
| Official Due Network API | `docs/due-api/README.md` |
| Docker & CI/CD | `docker-compose.yml` + `.github/workflows/backend-ci-cd.yml` |

---

## 4. Task & Implementation Workflow

Every new backend task uses a matching pair of files:

- **`docs/tasks/<NNN>-<slug>.md`** — The task definition (goal, scope, acceptance criteria). Copy `docs/tasks/_TEMPLATE.md`.
- **`docs/implementation/<NNN>-<slug>.md`** — The implementation record for that exact task (design decisions, files touched, verification). Copy `docs/implementation/_TEMPLATE.md`.

Keep both files concise. Never put temporary plans outside `docs/tasks/` and `docs/implementation/`.

---

## 5. Backend Verification Commands

Run from `backend/` before finishing any task:

```powershell
.venv\Scripts\ruff.exe format --check app tests alembic
.venv\Scripts\ruff.exe check app tests alembic
.venv\Scripts\mypy.exe app
.venv\Scripts\pytest.exe -q
```
