# Quantivis MVP — Task List

Tracks work against the milestone plan (M1–M5) and the architecture
settled in `docs/adr/` (ADR-001 through ADR-011) and `docs/SCHEMA.md`.
Update by hand for now; move to Linear if/when this needs
multi-person coordination.

---

## Waiting On

- [ ] **Schema open questions answered** — 4 questions in `docs/SCHEMA.md`
      (business-impact columns vs. table, risk-model-selection join table
      now vs. later, calibration edit audit log, full `report_type` enum
      now vs. incremental). Blocks all of M3's schema work below.

---

## Milestone 1 — Project Scaffolding & Authentication — DONE

- [x] React + TypeScript + Tailwind frontend scaffold
- [x] FastAPI + SQLAlchemy + Alembic backend scaffold
- [x] Docker Compose (Postgres, backend, frontend)
- [x] JWT auth: register / login / `/me`
- [x] User, Organisation, OrganisationMembership models + roles
- [x] Auth smoke tests (3/3 passing, in-memory SQLite)
- [x] AppShell: desktop sidebar / mobile bottom nav, AEE brand carried forward
- [x] Bug found + fixed: `passlib` + `bcrypt` 4.1+ incompatibility, pinned `bcrypt==4.0.1`
- [ ] **Not yet verified**: `docker compose up --build` end-to-end (no Docker daemon available in build sandbox — needs a real run before trusting it)

## Architecture — DONE (ADR-001 through ADR-011)

- [x] Modular monolith (ADR-001)
- [x] Knowledge Library vs. application code (ADR-002)
- [x] Quantivis Core scope (ADR-003)
- [x] Cascade/correlation: structure (Knowledge Base) vs. magnitude (Calibration Engine) (ADR-004)
- [x] No separate cascade/correlation engine — modules inside Core (ADR-005)
- [x] Review Gate between Calibration and Core (ADR-006)
- [x] Incident History (per-org) / Backtest (Decision Analytics) placement (ADR-007)
- [x] Deployment model: standalone now, multi-tenant-ready schema (ADR-008)
- [x] Control ROI vs. Investment Analysis distinction; What-if as shared primitive (ADR-009)
- [x] Insurance/Capital deferred from MVP + mandatory gross-of-insurance labeling (ADR-010)
- [x] Knowledge Base versioning; assessments pinned to version (ADR-011)
- [x] Schema design drafted (`docs/SCHEMA.md`) — pending the 4 open questions above

## Milestone 2 — `aegis_core` / `quantivis_core` Extraction

- [ ] Extract pure-compute functions from `cyber_loss_monte_carlo_finalv5.py`
      into a standalone package with no Excel/openpyxl dependency
      (`run_simulation`, `draw_correlated_shocks`, `run_control_roi`,
      `run_sensitivity_analysis`, `apply_insurance` — kept but unused
      per ADR-010, `run_capital_impact` — same)
- [ ] Replace dict-based scenario/control inputs with typed
      dataclasses/Pydantic models (Organisation, Assessment, Scenario,
      Control, SimulationResult)
- [ ] Enforce the ordering contract: all scenario/cascade-rule reads
      sorted by explicit `sequence_number`, never insertion order
- [ ] Golden-master regression suite, two-tier:
  - [ ] Tier 1 — bit-for-bit exact vs. current workbook output, same
        ordering, seed 42
  - [ ] Tier 2 — statistical invariants across 5–10 seeds (mean within
        tolerance, P95/P99 within tolerance)
- [ ] Property/invariant tests guarding the 9 previously-fixed bugs:
  - [ ] TEF > 100,000 still hard-errors
  - [ ] Control ROI is monotonic in Current→Target effectiveness gap
  - [ ] Correlated run P95 > uncorrelated run P95, same seed
  - [ ] P95 ≥ median, always
- [ ] Confirm cascade fix (duplicate Ransomware→Core Banking row) is
      reflected in whatever seeds the Knowledge Base's
      `cascade_rule_defaults`

## Milestone 3 — Schema, Knowledge Base Seed, Assessment Form, Calibration Mapping

- [ ] Generate SQLAlchemy models from `docs/SCHEMA.md` (post open-questions)
- [ ] Alembic migration for the new tables
- [ ] Seed Knowledge Base v1.0:
  - [ ] 8 confirmed reference scenarios as `risk_models` (sequence_number
        preserved from workbook row order)
  - [ ] Cascade rule defaults (structure + industry-typical ranges)
  - [ ] Correlation defaults (structure + industry-typical ranges)
  - [ ] Controls catalogue (MFA, PAM, EDR, SIEM, etc.)
  - [ ] `fair_mapping_rules` — maturity → FAIR parameter mapping, each
        with a rationale and source citation (DBIR, CIS, etc.) —
        reviewed on paper before coded, per earlier discussion
  - [ ] Decide + seed the 2 additional scenarios to reach ~10 (still open)
- [ ] Assessment Module UI: Organisation Profile, guided maturity
      questionnaire, Business Impact section
- [ ] Calibration Engine: applies `fair_mapping_rules` +
      cascade/correlation defaults to an assessment's answers, produces
      `calibrated_scenarios` / `calibrated_cascade_rules` /
      `calibrated_correlations`
- [ ] Review Gate UI + enforcement: assessment cannot reach
      `simulation_runs` without an `approved` `calibration_reviews` row
      (API-layer enforced, not just UI flow)

## Milestone 4 — Engine Integration & Persistence

- [ ] Adapter: builds typed models from Postgres (sorted by
      `sequence_number`), calls `quantivis_core.run_simulation()`
      directly — no shell-out to the CLI script, no shared-file writes
- [ ] Async simulation job (Celery or equivalent), status polling
      (pending/running/completed/failed)
- [ ] Persist `simulation_runs` + `simulation_scenario_results`
- [ ] Control ROI: run and persist `control_roi_results` per simulation
- [ ] Investment Analysis: **new engine function** — applies multiple
      controls' incremental reductions simultaneously in one run
      (doesn't exist yet; `run_control_roi` only evaluates one control
      at a time against the same baseline) — implements ADR-009
- [ ] Reporting: every displayed loss figure explicitly labeled
      "gross of insurance" per ADR-010

## Milestone 5 — Dashboard, Charts, History, Responsive UI

- [ ] Results dashboard: EAL, P95, P99, top risks, control ROI ranking
- [ ] Investment Analysis UI (bundle builder, combined ROI/payback)
- [ ] Control Prioritisation (sequencing UI)
- [ ] Assessment history list + reopen previous results
- [ ] Charts: annual loss distribution, top risks, loss breakdown
- [ ] Mobile-first responsive pass across all screens
- [ ] Light/dark theme (matches existing AEE brand tokens)

## Deferred (post-MVP, per ADRs — not forgotten, not scheduled)

- [ ] Insurance Optimiser (ADR-010)
- [ ] Capital impact modelling (ADR-010)
- [ ] Backtest against Incident History (ADR-007)
- [ ] Incident History UI (data model exists from M3, no UI yet)
- [ ] Scenario selection beyond the fixed set (join table exists from
      M3 if built, no UI to use it yet)

## Recent Hardening & Infrastructure Punchlist — DONE

- [x] QUAN-12: Control maturity questionnaire with full guidance text (backend + frontend)
- [x] QUAN-14: Review Gate UI and approval workflow (backend + frontend)
- [x] QUAN-15: Simulation persistence and /simulate endpoint (backend + frontend)
- [x] QUAN-38: Role-based authorization for calibrate/reviews/simulate/reads
- [x] QUAN-40: Minimal bare assessment creation
- [x] QUAN-44: Simulation results frontend
- [x] QUAN-45: Organisation member invite/accept flow (token hash, cross-org memberships)
- [x] QUAN-48: Calibrate trigger & full lifecycle reachability (Dashboard -> Create -> Answer -> Calibrate -> Approve -> Simulate)
- [x] QUAN-49: Multi-organisation frontend role scoping documented; backend per-org authorization verified
- [x] QUAN-50: Scoped row assertions in `backend/tests/test_simulation_engine.py` to prevent global count interference
- [x] QUAN-51: Dedicated `aeg8_test` database provisioned in Postgres (ADR-017)
- [x] QUAN-55: Programme Value: executive financial value bridge, dashboard, and narrative view (ADR-018)
- [x] QUAN-56: Control Contribution: relative share attribution and Leave-One-Out methodology architecture (ADR-019)
- [x] QUAN-57A: Golden Scenario canonical definition, Gateway Bank Plc demo tenant, deterministic seed/bootstrap, and safety guards (QUAN-60)
- [x] QUAN-57B: Golden Regression Contract, authoritative expected outputs, mathematical invariants, and reproducibility suite (ADR-020)
- [x] QUAN-62: Prospective Risk Engine: paired counterfactual Monte Carlo simulation of proposed control improvements without persistence
- [x] QUAN-63: Prospective Cost Engine: candidate cost evaluation, straight-line economic amortisation, annualisation, and source provenance
- [x] QUAN-64: Decision Synthesis & Budget Headroom: modelled net benefit, cost effectiveness, breakeven, and actual budget headroom domain service
- [x] QUAN-65: Interactive Prospective Investment Analysis Presentation: comparative risk pillars, decision synthesis cards, headroom bar, and proposal builder
- [x] QUAN-66: Prospective Golden Regression Contract, authoritative expected outputs, mathematical identities, and invariants (ADR-021)
- [x] QUAN-71: Analytical Provenance, Engine Versioning, Canonical JSON v1, SHA-256 fingerprinting, and Migration 0012 (ADR-022)
- [x] QUAN-70: Runtime Protection, Ownership-Safe Simulation Lock (60s monotonic TTL), Atomic Dual-Dimension Rate Limiting (5/15 & 30/60), 10k Key Ceiling (ADR-022)
- [x] Security Hardening: `.env` file permissions set to 600, `.gitignore` entries comprehensive, `docker-compose.yml` DB credentials parameterized
- [x] Git & Docs: `CLAUDE.md` push targets updated to reference `master` branch; archive bundles ignored

## Post-QUAN-66 Commercial MVP & Analytical Governance Planning — ARCHITECTURALLY APPROVED
- [x] Post-QUAN-66 MVP Readiness & Architecture Gap Assessment (`docs/POST_QUAN_66_MVP_READINESS_ASSESSMENT.md`)
- [x] Commercial MVP + Analytical Governance Reconciled Architecture Plan (`docs/POST_QUAN_66_COMMERCIAL_MVP_ARCHITECTURE_PLAN.md`)
- [ ] Slice 67C: Product Navigation & Brand Hygiene (Quantivis Brand, Subnav Stepper, Workspace Posture)
- [ ] Slice 67A: Assessment Profile & Cyber Budget (Two-tier governance, budget headroom enabler)
- [x] Slice 67D / QUAN-70: Runtime Protection (Provider Abstraction, concurrency mutex, atomic dual-dimension rate limiter)
- [x] Slice 67E / QUAN-71: Analytical Provenance & Versioning (ADR-022, input state fingerprint, schema migration 0012)
- [ ] Slice 67B: Executive Report & Board Artifact (Print-first summary, loss curves, multi-table export)
