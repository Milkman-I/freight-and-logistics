# F&L — Freight & Logistics Treasury Platform

Cross-border treasury and stablecoin banking platform: email sign-in → KYC/KYB → named USD & EUR virtual bank accounts → self-custody wallet settlement → global payouts.

## Stack

- **Backend (`backend/`):** Python 3.12+, FastAPI, SQLAlchemy 2.0 (asyncpg), Alembic, Native PostgreSQL 15+, Argon2id + HS256 JWT auth, 2-layer Due Network API client (`app/clients/due/`), Ed25519 webhooks (`POST /api/webhooks/due`), background reconciliation (5m) & DB-vs-Due drift checker (30m).
- **Frontend (`frontend/`):** Vite + React 19 + TypeScript + Tailwind v4 ("Lime Voltage" design system in [frontend/DESIGN-SYSTEM.md](frontend/DESIGN-SYSTEM.md), tokens in `frontend/src/tokens.css`).
- **Mobile (`mobile/`):** Flutter client wired to the same FastAPI backend.

## Quick Start

### Backend
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
cp .env.example .env          # fill DATABASE_URL, JWT_SECRET_KEY, DUE_* keys
alembic upgrade head
uvicorn app.main:app --reload # http://127.0.0.1:8000 (Swagger at /docs)
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env          # set VITE_API_BASE_URL=http://127.0.0.1:8000
npm run dev                   # http://localhost:5173
npm run build                 # type-checks + production build
```

## Architecture

```
fandl/
├── backend/
│   ├── alembic/              # Async Alembic migrations (0001_initial_schema, 0002_webhooks_event_ts)
│   ├── app/
│   │   ├── clients/due/      # 2-layer Due client (DueHttp verbs + typed domain namespaces)
│   │   ├── core/             # Auth guards, StrEnums, AppError hierarchy, rate limiting, crypto
│   │   ├── db/               # SQLAlchemy 2.0 ORM models & repositories (PostgreSQL)
│   │   ├── routers/          # Thin HTTP routes (user GETs are pure PostgreSQL reads)
│   │   ├── services/         # Domain services, webhooks, reconciliation, and 30m drift checker
│   │   └── banks/            # Multi-rail bank schemas & validation
│   └── tests/                # Async pytest suite (SQLAlchemy + respx mocks)
├── frontend/src/
│   ├── app/                  # Router & auth route guards
│   ├── features/             # landing, auth, kyc, dashboard, activity, transfers, legal
│   ├── services/             # FastAPI client & auth session management
│   └── components/           # Shared UI primitives, icons, layout rail
└── docs/due-api/             # Official Due Network API integration guides
```

## Data Sync Model

- **Real-time:** Due pushes all 8 official webhook events to `POST /api/webhooks/due` (Ed25519 verified over raw bytes, deduplicated on `id`, newer-wins timestamp guards).
- **Reconciliation (`RECONCILIATION_INTERVAL_SECONDS=300`):** Retries failed webhook deliveries on startup + every 5 minutes, and sweeps expired `awaiting_funds` transfers.
- **Drift Checker (`DRIFT_CHECK_INTERVAL_SECONDS=1800`):** Audits and auto-heals all Due-backed entities every 30 minutes with structured logs.
- **User Reads:** All user `GET` endpoints read purely from PostgreSQL — zero client-triggered Due polling.

## Documentation

- [BACKEND-API.md](BACKEND-API.md) — HTTP API reference
- [backend/CODING_STYLE.md](backend/CODING_STYLE.md) — Backend conventions & verification commands
- [frontend/DESIGN-SYSTEM.md](frontend/DESIGN-SYSTEM.md) — Frontend design tokens & UI guidelines
- [docs/due-api/06-webhooks-and-sandbox.md](docs/due-api/06-webhooks-and-sandbox.md) — Due webhooks & sandbox guide
