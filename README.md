# F&L — Freight & Logistics Treasury Platform

Cross-border treasury and stablecoin banking platform: email sign-in → KYC/KYB → named fiat virtual accounts → self-custody wallet settlement → global payouts.

## Stack

- **Backend (`backend/`):** Python 3.12+ (Docker: 3.14 Debian Trixie), FastAPI, SQLAlchemy 2.0 (`asyncpg`), Alembic, PostgreSQL 18, Argon2id + HS256 JWT auth, Due Network API client, Ed25519 webhooks.
- **Frontend (`frontend/`):** Vite + React 19 + TypeScript + Tailwind v4.
- **Mobile (`mobile/`):** Flutter client wired to the FastAPI backend.

## Quick Start

### Docker (Backend + PostgreSQL)
```bash
cp .env.example .env
cp backend/.env.example backend/.env
docker compose up -d --build
```

### Local Backend
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload # http://127.0.0.1:8000 (/docs)
```

### Local Frontend
```bash
cd frontend
npm install
cp .env.example .env
npm run dev                   # http://localhost:5173
```

## Documentation

- [docs/README.md](docs/README.md) — AI agent guide, permanent invariants & `tasks/` / `implementation/` workflow
- [backend/CODING_STYLE.md](backend/CODING_STYLE.md) — Backend conventions & verification commands
- [docs/due-api/README.md](docs/due-api/README.md) — Official Due Network API reference
- [frontend/DESIGN-SYSTEM.md](frontend/DESIGN-SYSTEM.md) — Frontend design tokens & UI guidelines
