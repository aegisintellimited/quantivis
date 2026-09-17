# Architecture

## Guiding Principle
A simple modular monolith.

Knowledge Library
    ↓ (threats, controls, industries, regulations, cost factors,
       cascade/correlation *structure* — organisation-agnostic defaults)
Calibration Engine
    ↓ (FAIR ranges, cascade/correlation *magnitude* — organisation-specific)
[ Review Gate — calibrated assumptions displayed for edit/approval, ADR-006 ]
    ↓
Quantivis Core (Monte Carlo + FAIR, incl. cascades & correlation modules, ADR-005)
    ↓
Decision Analytics (incl. Backtest against Incident History, ADR-007)
    ↓
Executive Reporting

Incident History lives with the Assessment Module's per-organisation
data, not the Knowledge Library (ADR-007) — an organisation's own past
incidents are not shared reference content.

Hidden from the default (non-Analyst) view: cascade rules, correlation
matrix, Backtest, Incident History detail. See docs/adr/ for the
reasoning behind where each actually lives in the system, distinct from
where it's shown in the UI.

## Technology
- FastAPI
- PostgreSQL
- Docker Compose
- One API
- One Database (organisation_id-scoped throughout; see ADR-008 —
  single-tenant deployment for now, multi-tenant-ready schema)
- One Deployment
