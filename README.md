# Quantivis

**Cyber Risk Quantification & Security Programme Decision Support**

Quantivis is a FAIR-based cyber risk quantification platform designed to express cyber risk in financial terms and connect that risk to the security programme managing it.

> **Quantivis should measure the financial value of cybersecurity as a programme.**

## What Quantivis answers

Quantivis is built around four connected questions:

1. **What is our inherent cyber risk?**
2. **What residual risk remains after our current security programme?**
3. **What has our security programme achieved, financially, and what did it cost?**
4. **What could change if we make a prospective security investment?**

The platform expresses these questions through FAIR-based Monte Carlo analysis, Programme Value, Control Contribution and prospective Investment Analysis.

## Core analytical flow

```text
Assessment
    ↓
Knowledge Base
    ↓
Calibration Engine
    ↓
Review Gate
    ↓
Quantivis Core
    ↓
Programme Value / Control Contribution
    ↓
Decision Analytics
    ↓
Executive Reporting
```

There is one authoritative risk engine. The application orchestrates the analytical workflow but does not recreate the risk mathematics in the frontend or in competing services.

## Current capabilities

### Risk Quantification

FAIR-based inherent and residual risk modelling using the authoritative Monte Carlo engine.

Canonical regression configuration:

```text
Seed:        42
Trials:      10,000
Correlation: enabled
```

### Programme Value

Quantivis compares baseline and residual exposure with actual annualised security investment.

```text
Estimated Financial Risk Reduction
= Baseline EAL − Residual EAL

Modelled Net Programme Value
= Estimated Financial Risk Reduction
− Annualised Actual Security Investment

Cost Effectiveness
= Estimated Financial Risk Reduction
÷ Annualised Actual Security Investment
```

These are modelled financial measures, not claims of historical cash savings. Results are reported gross of insurance recovery.

### Control Contribution

Controls are evaluated using marginal Leave-One-Out analysis to provide **Relative Contribution**. Quantivis does not claim that a control caused a specific amount of financial risk reduction. Non-additive programme interaction is preserved explicitly.

### Investment Analysis

Prospective analysis evaluates proposed control changes as a unified future security state.

```text
Current Residual State
    ↓
Proposed Control / Controls
    ↓
Future Security State
    ↓
Future Risk Simulation
    ↓
Estimated Financial Risk Reduction
    ↓
Prospective Cost
    ↓
Modelled Net Benefit
    ↓
Cost Effectiveness
    ↓
Budget Impact
```

A portfolio is evaluated as one unified future state and one simulation; individual control results are not simply added together. Prospective costs remain separate from actual security investment accounting.

## Trust, provenance and verification

Quantivis treats analytical trust as part of the product rather than an afterthought.

The platform includes:

- versioned Knowledge Base content;
- explicit human Review Gate;
- deterministic golden regression contracts;
- analytical engine/version provenance;
- implementation Git SHA and input-state fingerprinting;
- reproducibility controls;
- runtime simulation locking and rate limiting;
- tenant-aware authorisation;
- explicit financial and epistemic boundaries.

Verification distinguishes **Implemented**, **Tested**, **Verified**, **Architecturally Accepted** and **Closed**. Remote merge evidence is part of milestone closure.

## Documentation

The current documentation set lives under `docs/`:

- [`ARCHITECTURE.md`](docs/ARCHITECTURE.md) — current architecture synthesis.
- [`METHODOLOGY.md`](docs/METHODOLOGY.md) — analytical methodology.
- [`DATA_MODEL.md`](docs/DATA_MODEL.md) — current data model and ownership boundaries.
- [`ROADMAP.md`](docs/ROADMAP.md) — product direction.
- [`DECISIONS.md`](docs/DECISIONS.md) — engineering decision index.
- [`adr/`](docs/adr/) — formal Architecture Decision Records.
- [`versions/`](docs/versions/) — historical documentation snapshots.

Documentation v0.1 is preserved for lineage. Documentation v1.0 is the current product and architecture synthesis.

## Repository structure

```text
quantivis/
├── backend/
│   ├── app/                 FastAPI application and domain services
│   ├── alembic/             Database migrations
│   ├── quantivis_core/      Authoritative FAIR Monte Carlo engine
│   └── tests/               Backend and analytical regression tests
├── frontend/                React + TypeScript application
├── docs/                    Architecture, methodology, data model and decisions
├── docker-compose.yml       Local/deployment orchestration
└── .env.example             Environment configuration template
```

## Technology

- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy
- **Database:** PostgreSQL
- **Frontend:** React, TypeScript, Vite, Tailwind
- **Analytics:** FAIR-based Monte Carlo simulation in `quantivis_core`
- **Deployment:** Docker Compose

Quantivis follows a modular-monolith architecture. Components have explicit domain boundaries, but the system is not prematurely fragmented into microservices.

## Local development

### Docker

```bash
cp .env.example .env
docker compose up --build
```

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Tests

Backend:

```bash
cd backend
python3 -m pytest tests/ -v
```

Frontend:

```bash
cd frontend
npm test
npm run build
```

Use the repository documentation and test configuration for the authoritative environment and database details rather than relying on historical setup examples.

## Product boundaries

Quantivis deliberately avoids:

- a second or competing risk engine;
- unsupported causal claims about controls;
- treating vulnerability counts as financial loss without FAIR context;
- silently converting prospective costs into actual accounting records;
- net-of-insurance MVP reporting;
- premature microservice decomposition;
- optimisation before the decision-analysis foundation demonstrates a need for it.

## Status

Quantivis is in its commercial MVP phase. The analytical foundation, Programme Value, Control Contribution, prospective Investment Analysis, provenance, runtime protection and executive reporting foundations are implemented. Current work should prioritise commercial usability, analytical trust and production robustness.
