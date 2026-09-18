# Engineering Decisions

Record significant engineering decisions in chronological order.

- ADR-004 — Cascade rules and correlation matrix split: structure
  (organisation-agnostic) lives in Knowledge Library, magnitude
  (organisation-specific) lives in Calibration Engine.
- ADR-005 — Cascade/correlation logic stays inside Quantivis Core as
  named modules, not a separate engine or service.
- ADR-006 — A visible human review gate sits between Calibration Engine
  and Quantivis Core; calibrated assumptions are never passed straight
  through to simulation without a checkpoint a person can see.
- ADR-007 — Incident History is per-organisation data (Assessment
  Module), not Knowledge Library content. Backtest is a Decision
  Analytics capability, not a Core calculation feature.
- ADR-008 — Deployment model: standalone install per customer for now;
  schema kept multi-tenant-ready (`organisation_id` scoping throughout)
  without building tenant isolation until a shared instance is actually
  planned.
- ADR-009 — Control ROI (individual controls) and Investment Analysis
  (bundled, budget-constrained portfolios of controls) are distinct
  Decision Analytics capabilities; What-if Analysis is the shared
  underlying simulation primitive both call, not a separate feature.
- ADR-010 — Insurance and Capital modelling out of scope for the MVP,
  deferred (not permanently removed). Mandatory: all MVP loss figures
  must be labeled gross of insurance to prevent misreading as net
  exposure.
- ADR-011 — Knowledge Base is versioned; every assessment is pinned to
  the version it was calibrated against. Knowledge Base changes (new
  scenarios, edited cascade/correlation defaults, anything) never
  retroactively affect an organisation's results — only an explicit
  re-calibration against a newer version does.
- ADR-012 — Cascade/correlation defaults are seeded as degenerate point
  anchors (min == max, the reference workbook's single value), not
  invented ranges — writing a fabricated spread around one
  organisation's already-calibrated point would repeat the
  manufactured-precision mistake the FAIR mapping citation work was
  built to avoid.
- ADR-013 — Scenario selection is evidence-first, not target-driven:
  the MVP ships 8 scenarios, not the informal ~10 target, because two
  researched candidates (AI-enhanced fraud, Shadow AI data leakage)
  didn't clear the same evidentiary bar the other 8 meet and were
  documented/deferred rather than force-filled with invented figures.
- ADR-014 — `risk_models` baseline FAIR values ("Reference Model v1")
  are sourced from the reference workbook and explicitly labeled as
  Quantivis's own internally-authored starting assumption, not an
  industry benchmark — chosen over eliciting raw baseline estimates
  from each organisation, which would have broken the Assessment
  Module's guided-questionnaire promise.
- ADR-015 — "Residual Exposure Fraction" is adopted as explanatory
  terminology for what a control's calibration adjustment computes,
  not a new persisted schema concept — only the resulting absolute
  FAIR values are stored; the fraction is computed transiently and
  must never be presented as a probability for TEF or Loss Magnitude,
  only for Vulnerability.
- ADR-016 — Global FX assumptions on KnowledgeBaseVersion (QUAN-15):
  Global FX market assumptions (fx_min, fx_ml, fx_max, base_fx) live on
  KnowledgeBaseVersion, not on RiskModel or Assessment. Sourced from the
  reference workbook's "FX Assumptions" sheet as Reference Model v1 starting
  assumptions (migration 0006); read once per run by the simulation adapter.
- **Implementation Decision — Multi-organisation frontend role resolution (QUAN-49):**
  Frontend trigger panels (`SimulationTriggerPanel`, `CalibrateTriggerPanel`)
  derive displayed role from the user's primary membership
  (`currentUser.memberships[0]`). This is recognized as an accepted UI
  simplification for the single-tenant MVP, not a security boundary; the
  backend strictly enforces per-organisation authorization via `_require_role`
  scoped to `assessment.organisation_id` (returning 403 on mismatched role).
  Multi-org active organisation context and scoped frontend gating are
  tracked as post-MVP enhancements.
- ADR-017 — Test database isolation strategy (QUAN-51):
  A dedicated test database `aeg8_test` is provisioned alongside `aeg8`
  on the Postgres instance. Current automated test suites isolate test data
  safely using outer-transaction rollback savepoints (backend Pytest) and
  scoped ID-based teardown (`testTeardownOnlyDb.ts` in Vitest). Complete
  routing of all test runners exclusively to `aeg8_test` is scheduled
  before multi-developer staging deployment.
- ADR-018 — Programme Value: Executive Financial Value of Cybersecurity (QUAN-55):
  Establishes a dedicated, read-time analytical domain (`backend/app/programme_value.py`)
  that dynamically bridges QUAN-53 paired Monte Carlo risk reduction metrics with
  QUAN-54 organisation-recorded security investments into an executive financial comparison:
  Baseline EAL - Residual EAL = Estimated Financial Risk Reduction;
  Estimated Financial Risk Reduction - Annualised Actual Security Investment = Modelled Net Programme Value.
  Defines strict epistemic boundaries (modelled comparison, not statutory accounting),
  OPEX run-rate annualisation (365.25-day basis, boundary-exclusive), CAPEX economic lifetime
  amortisation, reference cost isolation from actual investment denominator, currency scoping
  (NGN baseline), and presentation of executive narrative and 6-pillar waterfall visualization.
- ADR-019 — Control Contribution and Relative Contribution (QUAN-56):
  Establishes a dedicated, read-time analytical domain (`backend/app/control_contribution.py`)
  that evaluates the relative marginal importance of security controls and control domains
  within modelled programme risk reduction using Leave-One-Out (LOO) simulation.
  Defines Raw Marginal Risk Impact ($M_{\text{raw}, i} = \text{EAL}_{-i} - \text{EAL}_{\text{full}}$)
  as the authoritative simulation delta, Eligible Marginal Contribution ($M_{\text{eligible}, i} = \max(0, M_{\text{raw}, i})$)
  as the derived non-negative allocation basis, and Relative Contribution Share ($S_i = M_{\text{eligible}, i} / \sum M_{\text{eligible}, j}$)
  as a relative marginal importance measure. Aggregates primarily at Control Domain level (`Control.category`)
  with individual control drill-down. Partitions programme $\Delta\text{EAL}$ via the mathematical allocation identity
  $\Delta\text{EAL} = \sum M_{\text{eligible}, i} + I_{\text{prog}}$, where the Unallocated Programme Interaction Effect
  ($I_{\text{prog}}$) is strictly defined as an unallocated non-additive residual rather than proven causal synergy.
  Enforces non-positive $\Delta\text{EAL}$ disabling of attribution, neutral non-positive marginal reporting
  without unsupported statistical-significance claims, dynamic in-memory LRU caching keyed by `simulation_run_id`,
  and zero database migrations for QUAN-56 (Alembic head was 0011 at the time of the decision).
- ADR-020 — Golden Regression Contract and Numerical Invariants (QUAN-57B):
  Establishes the permanent, multi-layered Golden Regression Contract anchored by the canonical
  Gateway Bank Plc Golden Scenario fixture (`backend/tests/fixtures/golden_scenario/golden_scenario_v1.json`)
  and verified by an automated 5-layer regression suite (`backend/tests/test_golden_scenario_regression.py`).
  Enforces strict epistemic boundary (production code generates results; Golden fixture judges results;
  production code NEVER reads expected_outputs). Defines four verification tiers: structural/discrete invariants
  (exact), authoritative Monte Carlo outputs (rel=1e-5), mathematical/accounting identities (risk reduction,
  investment scoping, net programme value, cost effectiveness, control allocation identity
  $\Delta\text{EAL} \equiv \sum M_{\text{eligible}} + I_{\text{prog}}$, share normalisation, and negative marginal
  preservation), and fixed-path deterministic bit-for-bit reproducibility. Preserves the QUAN-53 CRN boundary
  (no micro-level stream equivalence across LOO counterfactual branches), strictly isolates automated testing
  to `aeg8_test` with outer-transaction savepoint rollback, and defines formal change governance for intentional
  model updates without database schema changes or migrations (Alembic head was 0011 at the time of the decision).
- ADR-021 — Prospective Golden Regression Contract and Invariants (QUAN-66):
  Establishes the permanent, multi-layered prospective regression contract anchored by the canonical
  Gateway Bank Plc prospective fixture (`backend/tests/fixtures/golden_scenario/prospective_golden_v1.json`)
  and verified by an automated 6-layer regression suite (`backend/tests/test_prospective_golden_regression.py`).
  Protects the end-to-end prospective investment analysis pipeline: Approved Assessment -> Proposed Control
  Improvement -> Prospective State -> Monte Carlo -> Delta EAL -> Prospective Cost -> Modelled Net Benefit ->
  Cost Effectiveness -> Budget Headroom / Surplus / Deficit. Enforces strict epistemic boundaries: production
  never reads golden fixtures, expected outputs are generated once from current master and frozen in git,
  and tests never overwrite fixture data. Locks authoritative numerical targets (`rel=1e-5` for MC floats,
  exact for Decimals), mathematical identities (risk reduction, scenario additivity, candidate cost annualisation,
  net benefit, cost effectiveness, breakeven expenditure, split budget headroom for configured vs null budget
  cases E1/E2, and foreign currency isolation Case F), permanent portfolio invariants (single unified state
  simulation, Gateway Bank non-additivity inequality $\Delta\text{EAL}(P) \ne \sum \Delta\text{EAL}_i$, and Case D
  negative Net Benefit preservation), accounting isolation (zero persistence mutations across all database tables),
  and Case H deterministic bit-for-bit repeatability without database migrations (Alembic head was 0011 at the time of the decision).
- ADR-022 — Analytical Provenance, Engine Versioning, and Runtime Simulation Protection (QUAN-70 & QUAN-71):
  Establishes deterministic analytical provenance and production concurrency controls for Quantivis Monte Carlo
  simulations. (1) Analytical Provenance (QUAN-71): Enforces strict CANONICALIZE -> HASH -> EXECUTE -> PERSIST order;
  constructs canonical analytical state with deterministic lexicographical scenario ordering, cascade ordering, and
  correlation matrix alignment; normalizes floats (-0.0 -> 0.0) and rejects non-finite values (NaN/Inf); produces
  computationally collision-resistant SHA-256 fingerprints; introduces Alembic migration 0012 adding nullable
  provenance columns (input_state_fingerprint, git_commit_sha, contract_version) to simulation_runs preserving historical
  NULL compatibility; anchors engine_version to authoritative quantivis_core.__version__ ("0.1.0") with golden regression
  re-anchoring invariants for numerical changes; and preserves transient in-memory isolation for What-If investment analysis.
  (2) Runtime Protection (QUAN-70): Implements process-wide thread-safe singletons for SimulationLockProvider and
  RateLimiterProvider; enforces ownership-safe 60s monotonic simulation locks preventing concurrent runs against the same
  assessment (HTTP 409); enforces atomic evaluate-all -> commit-all sliding-window dual-dimension rate limits (User 5/min,
  Org 15/min for persistent simulations; User 30/min, Org 60/min for What-If) returning HTTP 429 with integer Retry-After;
  enforces hard 10,000 active-key ceiling with fail-closed admission and opportunistic stale-key cleanup; isolates What-If
  from persistent simulation locks; and provides observable emergency bypass toggles (RATE_LIMITING_ENABLED, SIMULATION_LOCK_ENABLED).
  (2) Runtime Protection (QUAN-70): Implements process-wide thread-safe singletons for SimulationLockProvider and
  RateLimiterProvider; enforces ownership-safe 60s monotonic simulation locks preventing concurrent runs against the same
  assessment (HTTP 409); enforces atomic evaluate-all -> commit-all sliding-window dual-dimension rate limits (User 5/min,
  Org 15/min for persistent simulations; User 30/min, Org 60/min for What-If) returning HTTP 429 with integer Retry-After;
  enforces hard 10,000 active-key ceiling with fail-closed admission and opportunistic stale-key cleanup; isolates What-If
  from persistent simulation locks; and provides observable emergency bypass toggles (RATE_LIMITING_ENABLED, SIMULATION_LOCK_ENABLED).

---

## Current-state reconciliation

The migration-head references in ADR-019 through ADR-021 are historical: those decisions were authored when Alembic head was
0011. ADR-022 (QUAN-70 & QUAN-71) subsequently introduced migration 0012 for analytical provenance. Therefore **0012 is the
current migration head**; the earlier ADR references are retained unchanged as historical decision context.

The QUAN-49 entry above is an accepted implementation decision rather than a numbered ADR. It remains part of the decision
lineage because it records an intentional MVP simplification and its security boundary; ADRs remain the canonical architectural
records for numbered architectural decisions.

---

## Documentation v1.0 governance

The documents under the v1.0 documentation set are maintained as current synthesis, not as replacements for the ADRs above.

- `docs/ARCHITECTURE.md` — current architecture synthesis.
- `docs/METHODOLOGY.md` — current analytical methodology.
- `docs/DATA_MODEL.md` — current persisted data-model reference.
- `docs/ROADMAP.md` — current product direction.
- `docs/DECISIONS.md` — chronological decision index and ADR references.

Historical documentation is preserved under `docs/versions/v0.1/` for lineage. When a current document conflicts with an ADR, the ADR remains authoritative for the decision itself; the current synthesis should then be reconciled rather than silently overriding the record.

Linear remains the authoritative implementation backlog and delivery record.
