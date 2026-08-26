# AEG-8 Cyber Risk Quantification Portal

A web front end for the existing FAIR-based Cyber Loss Quantification
Monte Carlo engine. The simulation mathematics are never rewritten — this
portal replaces the Excel workbook as the way business users interact
with the engine.

## Milestone status

- [x] **Milestone 1 — Project scaffolding.** React + FastAPI + PostgreSQL,
      JWT authentication, organisation membership with roles
      (Executive / CISO / Risk Analyst / Administrator). **You are here.**
- [ ] Milestone 2 — `aegis_core` extraction from the existing engine into a
      typed, Excel-independent package, with a golden-master regression
      suite against the current workbook.
- [ ] Milestone 3 — Assessment form, database schema, and the
      maturity-to-FAIR mapping layer (fixed scenario set for the MVP).
- [ ] Milestone 4 — Engine integration: async simulation jobs, persisted
      results.
- [ ] Milestone 5 — Dashboard, charts, assessment history, responsive UI.

## Architecture

```
React (Vite, TS, Tailwind)
        |
FastAPI (Pydantic, SQLAlchemy)
        |
PostgreSQL
```

The Python simulation engine is called as a service from the backend,
never duplicated or reimplemented — see `aegis_core` in Milestone 2.

## Repository layout

```
aeg8-portal/
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── main.py          FastAPI app + router registration
│   │   ├── config.py        Settings (env-driven)
│   │   ├── database.py      SQLAlchemy engine/session
│   │   ├── models.py        User, Organisation, OrganisationMembership
│   │   ├── schemas.py       Pydantic request/response models
│   │   ├── security.py      Password hashing, JWT
│   │   ├── deps.py          Auth dependency (get_current_user)
│   │   └── routers/
│   │       ├── auth.py            /api/auth/register, /login, /me
│   │       └── organisations.py   /api/organisations
│   ├── alembic/              Migrations
│   ├── tests/
│   │   └── test_auth.py     Auth flow smoke tests (SQLite, no Docker needed)
│   └── requirements.txt
└── frontend/
    └── src/
        ├── api/client.ts             Axios client, auth token injection
        ├── context/AuthContext.tsx   Token + current-user state
        ├── components/
        │   ├── AppShell.tsx          Sidebar (desktop) / bottom nav (mobile)
        │   └── ProtectedRoute.tsx
        └── pages/
            ├── Login.tsx
            ├── Register.tsx
            └── Dashboard.tsx         Placeholder — populated in Milestone 5
```

## Running locally with Docker

```bash
cp .env.example .env      # edit JWT_SECRET_KEY for anything beyond local dev
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend API docs (Swagger): http://localhost:8000/docs
- Postgres: localhost:5432 (user `aeg8`, password `aeg8_dev_password`, db `aeg8`)

Alembic migrations run automatically on backend container start
(`alembic upgrade head`, then `uvicorn --reload`).

## Running the backend without Docker

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://aeg8:aeg8_dev_password@localhost:5432/aeg8
alembic upgrade head
uvicorn app.main:app --reload
```

## Running the backend test suite

```bash
cd backend
pip install pytest httpx
python3 -m pytest tests/ -v
```

These tests run against an in-memory SQLite database, so they need no
Docker or Postgres — useful for quick iteration. Integration tests against
real Postgres are added once there's more business logic to test (from
Milestone 3 onward).

## Running the frontend without Docker

```bash
cd frontend
npm install
npm run dev
```

## A known constraint carried over from the engine (read before Milestone 2)

The simulation engine's random draws are **data-dependent**, not purely
seed-dependent: cascade-rule draws are skipped when nothing triggers them,
and per-scenario draw shapes depend on simulated event counts. This means
**scenario and cascade-rule ordering is part of the frozen numerical
contract.** When `aegis_core` reads from Postgres in Milestone 2, it must
sort scenarios and cascade rules by an explicit sequence number — not
insertion order or primary key — or golden-master comparisons against the
current workbook will silently diverge even though nothing is "wrong."

## Known fix applied to the source workbook

`Cascade Rules` previously contained two rows for
Ransomware → Core Banking Outage (uplift 0.004 and 0.4, stacking
additively to 0.404). The 0.004 row has been removed; 0.4 is the
retained, confirmed value. If a newer copy of the workbook is substituted
later, check this hasn't silently reappeared.

## Environment variables

See `.env.example`. `JWT_SECRET_KEY` in particular must be replaced with a
real secret before anything beyond local development.
