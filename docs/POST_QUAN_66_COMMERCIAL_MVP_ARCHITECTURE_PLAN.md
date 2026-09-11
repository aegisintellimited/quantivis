# QUANTIVIS — COMMERCIAL MVP + ANALYTICAL GOVERNANCE
## Architecture Decomposition & Implementation Planning Report

**Commit / Baseline**: [`f892c9c0c172eeadc444a7ad3bb632539360dc7c`](file:///home/oluleke/aeg8-portal)  
**Readiness Status**: Passed all automated test suites (341 Backend Pytest, 58 Core Simulation Engine, 191 Frontend Vitest).  
**Planning Mode**: **Strictly Investigation & Architecture Planning Only** (No production code modifications, no migrations created, no Linear issues created, no ADR files committed in this step).

---

## 1. Current-State Assessment

With the successful completion of **QUAN-66**, Quantivis possesses an empirically verified, mathematically sound analytical pipeline:
- **Reference Model v1 & Golden Contract**: Authoritatively pinned across all 8 FAIR cyber risk scenarios (Data Breach, Ransomware Extortion, Ransomware Disruption, Cloud Outage, DDoS, BEC, Web Defacement, Insider IP Theft) with deterministic 10,000-trial Monte Carlo execution.
- **Decision Engine & Investment Analysis**: Authoritative end-to-end evaluation of candidate security controls, probabilistic risk reduction ($\Delta\text{EAL}$), net investment required, Modelled Net Benefit, Cost Effectiveness, and Prospective Budget Headroom (with strict unconstrained negative preservation and mathematical hygiene).

### Existing Gaps to Commercial Readiness
1. **Unpopulated Profile & Budget Fields**: The [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37-L79) entity already contains database columns for organizational context and cyber budget ([`annual_cyber_budget`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L63), [`annual_revenue`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L51), [`avg_revenue_per_day`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L61), [`max_tolerable_outage_hours`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L62), [`industry`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L49), [`country`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L50), [`employees`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L52)), but there are zero API endpoints or UI forms to inspect or update them. As a result, budget headroom calculations on [`AssessmentInvestmentAnalysisPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx#L40-L130) default to 0.
2. **Missing Executive / Board Deliverable**: Board members and CFOs cannot review risk posture and programme ROI without logging in and clicking through multiple reactive UI screens. There is no dedicated one-page executive board report or printable artifact.
3. **Product Navigation & Brand Inconsistencies**: The shell still brandishes `AEG-8` instead of `Quantivis` in [`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx#L59-L87), the sidebar links (`Assessment`, `Results`, `History`, `Settings`) are hardcoded as disabled (`enabled: false`), and [`DashboardPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx#L58-L65) still displays a stale placeholder card for "Milestone 1".
4. **Runtime Exposure (Monte Carlo Concurrency)**: The 10,000-trial simulations triggered via [`simulate`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L317-L350) and [`investment-analysis`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L536) execute synchronously in the FastAPI worker thread (~2–3s execution time). There is no in-process lock or rate-limiting guard, leaving the engine vulnerable to duplicate clicks or CPU exhaustion.
5. **Dormant Provenance Record**: In [`SimulationRun`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L29-L60), the [`engine_version`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L39) column is hardcoded to `None` upon persistence in [`run_and_persist_simulation`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L129). Historical runs have no explicit fingerprint binding them to the git commit, golden contract version, or input state.

---

## 2. Recommended Slice Decomposition (67A through 67E)

```mermaid
flowchart TD
    subgraph Core MVP Delivery
        67C["Slice 67C: Product Navigation & Brand Hygiene"]
        67A["Slice 67A: Assessment Profile & Cyber Budget"]
        67D["Slice 67D: Runtime Protection (Rate Limit & Mutex)"]
        67B["Slice 67B: Executive Report / Board Artifact"]
    end
    subgraph Analytical Governance
        67E["Slice 67E: Analytical Provenance & Versioning (ADR-022)"]
    end

    67C --> 67A
    67A --> 67B
    67D --> 67B
    67E -.-> 67B
```

- **67A — Assessment Profile & Cyber Budget**: Expose and persist organizational profile attributes and cyber budget via authenticated `PATCH /api/assessments/{id}` and an intuitive Assessment Settings / Profile drawer, seamlessly feeding the investment analysis budget headroom calculation without disturbing calibration status.
- **67B — Executive Report / Board Artifact**: Implement an executive-ready, print-first CSS view (`/assessments/:id/executive-summary`) presenting executive loss curves, residual vs. inherent exposure, top 3 risks, and capital allocation recommendations, paired with a CSV/JSON data download endpoint.
- **67C — Product Navigation & Brand Hygiene**: Unify branding to **Quantivis**, activate context-aware sidebar navigation, implement an in-assessment stepper/subnav, and replace the obsolete Dashboard "Milestone 1" placeholder with active assessment posture metrics.
- **67D — Runtime Protection**: Implement an in-memory assessment lock (preventing parallel overlapping simulation runs per assessment) and a token-bucket/rate-limiter per user/org, coupled with frontend loading states to prevent double-submits, completely eliminating worker starvation without adding Celery or Redis.
- **67E — Analytical Provenance & Versioning (ADR-022)**: Establish an immutable provenance envelope on [`SimulationRun`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L29-L60) (`engine_version`, `git_commit_sha`, `contract_version`, `input_state_fingerprint`) guaranteeing reproducible audit trails without invalidating pre-existing runs.

---

## 3. Dependency Graph

| Slice | Direct Prerequisites | Hard Blocks | Downstream Enablers |
| :--- | :--- | :--- | :--- |
| **67C (Navigation & Brand)** | None (Master baseline) | None | Unlocks seamless discovery of 67A, 67B, and existing pages |
| **67A (Profile & Budget)** | 67C (Navigation into assessment context) | None | Supplies real `annual_cyber_budget` to 67B and What-If |
| **67D (Runtime Protection)** | None (Master baseline) | None | Prevents race conditions during 67B exports or rapid reruns |
| **67E (Provenance / ADR-022)**| None (Master baseline) | None | Enriches 67B export metadata with audit fingerprints |
| **67B (Executive Report)** | 67A (Profile/Budget data), 67C (Subnav/Route) | None | Commercial customer-facing capstone |

---

## 4. Architecture for Each Slice

### 4.1. Slice 67A: Assessment Profile & Cyber Budget
- **Domain Logic**: Business impact and organizational profile fields are attributes of [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37-L79). Because calibration math (`calibrate_assessment`) in [`quantivis_core`](file:///home/oluleke/aeg8-portal/quantivis_core) depends *strictly* on control answers and knowledge base rules (not on annual budget or employee count), modifying profile or budget fields **does not invalidate calibration or review gate approval**.
- **Execution**: Updates to these fields do not transition `status` back to `draft`. Budget changes immediately reflect in the dynamic calculation of Remaining Budget Headroom in [`POST /api/assessments/{id}/investment-analysis`](file:///home/oluleke/aeg8-portal/backend/app/routers/assessments.py#L536).

### 4.2. Slice 67B: Executive Report / Board Artifact
- **Zero-Dependency Print Architecture**: Instead of introducing heavyweight backend PDF rendering libraries (e.g., WeasyPrint, Playwright, or Cairo/Pango system binaries which introduce Docker bloat, font mismatches, and rendering latency), the report is implemented as a dedicated React route: `/assessments/:id/executive-summary`.
- **High-Fidelity Output**: The page uses specialized print CSS (`@media print` rules, `@page { size: A4 landscape; margin: 12mm; }`, `break-inside: avoid`), automatically stripping sidebars, navbars, and interactive triggers, rendering vector SVG charts and high-contrast typography. The native browser print dialog (`window.print()`) produces flawless, vector-sharp PDFs.
- **Direct Data Export**: A lightweight backend endpoint (`GET /api/assessments/{id}/export?format=csv|json`) streams the authoritative simulation run percentiles, scenario attributions, and programme value numbers directly for corporate finance modeling.

### 4.3. Slice 67C: Product Navigation & Brand Hygiene
- **Branding**: Global replace of `AEG-8` with `Quantivis` in [`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx), header components, page document titles, and metadata.
- **Context-Aware Navigation**:
  - Global Sidebar: Active links for "Dashboard" and "Assessments".
  - In-Assessment Context Stepper / Subnav: When on any `/assessments/:id/*` route, a top subnav bar provides frictionless traversal across:
    1. `Profile & Budget` (67A)
    2. `Questionnaire` ([`AssessmentQuestionnairePage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentQuestionnaire.tsx))
    3. `Review Gate` ([`AssessmentReviewPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentReview.tsx))
    4. `Results & Value` ([`AssessmentResultsPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.tsx))
    5. `Investments` ([`AssessmentInvestmentsPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestments.tsx))
    6. `What-If Analysis` ([`AssessmentInvestmentAnalysisPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx))
    7. `Executive Report` (67B)
- **Dashboard Cleanup**: Retire the stale "Milestone 1" banner; introduce a clean "Active Workspace" posture summary highlighting total assessments, latest simulated EAL, and quick actions.

### 4.4. Slice 67D: Runtime Protection
- **In-Memory Mutex Lock**: An asynchronous lock registry keyed by `assessment_id` in Python (`app/services/concurrency.py`). If a simulation (`/simulate` or `/investment-analysis`) is currently in-flight for an assessment, concurrent requests immediately receive `HTTP 409 Conflict` with a clear payload: `{"detail": "A simulation is currently in progress for this assessment. Please wait."}`.
- **Rate-Limiting (Token Bucket)**: An in-process rate limiter (or `slowapi` in-memory backend) limiting simulation triggers to 5 requests per minute per user/IP, responding with `HTTP 429 Too Many Requests` if exceeded.
- **Frontend Mutation Guard**: Submit buttons in [`SimulationTriggerPanel`](file:///home/oluleke/aeg8-portal/frontend/src/components/SimulationTriggerPanel.tsx) and [`AssessmentInvestmentAnalysisPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx) are immediately disabled upon click, displaying an animated spinner and active message ("Simulating 10,000 trials...").

### 4.5. Slice 67E: Analytical Provenance & Versioning (ADR-022)
- **Immutable Provenance Stamp**: When [`run_and_persist_simulation`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L122-L144) commits a [`SimulationRun`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L29-L60), it writes:
  - `engine_version`: `"1.0.0"` (from `quantivis_core.__version__`).
  - `knowledge_base_version_id`: pinned version UUID from [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L42).
  - `git_commit_sha`: build commit SHA (read from environment variable or `.git-sha` manifest).
  - `input_state_fingerprint`: SHA-256 digest of canonicalized sorted input tuples `[(control_code, maturity_level), ...]`, random seed, trial count, and correlation flag.
- **Backward Compatibility**: Existing database records where `engine_version is NULL` are preserved as legacy runs. No historical rows are deleted or invalidated.

---

## 5. API Changes

### 5.1. Slice 67A (Profile & Cyber Budget)
- **`PATCH /api/assessments/{assessment_id}`**
  - **Authorization**: `RISK_ANALYST`, `CISO`, `ADMINISTRATOR`.
  - **Request Schema** (`AssessmentUpdateIn`):
    ```python
    class AssessmentUpdateIn(BaseModel):
        industry: str | None = Field(None, max_length=255)
        country: str | None = Field(None, max_length=255)
        annual_revenue: Decimal | None = Field(None, ge=0)
        employees: int | None = Field(None, ge=1)
        customer_count: int | None = Field(None, ge=0)
        business_units: str | None = None
        cloud_providers: str | None = None
        critical_applications: str | None = None
        critical_third_parties: str | None = None
        regulatory_frameworks: str | None = None
        avg_revenue_per_day: Decimal | None = Field(None, ge=0)
        max_tolerable_outage_hours: Decimal | None = Field(None, ge=0)
        annual_cyber_budget: Decimal | None = Field(None, ge=0)
    ```
  - **Response Schema** (`AssessmentDetailOut`):
    Returns full assessment attributes including ID, status, timestamps, and all populated profile and budget fields.
- **`GET /api/assessments/{assessment_id}`**
  - **Authorization**: All members (`EXECUTIVE`, `RISK_ANALYST`, `CISO`, `ADMINISTRATOR`).
  - Upgrade response model from minimal [`AssessmentOut`](file:///home/oluleke/aeg8-portal/backend/app/schemas.py#L90-L97) to [`AssessmentDetailOut`](file:///home/oluleke/aeg8-portal/backend/app/schemas.py).

### 5.2. Slice 67B (Executive Artifact Data Stream)
- **`GET /api/assessments/{assessment_id}/export`**
  - **Query Parameter**: `format: Literal["json", "csv"] = "json"`
  - **Authorization**: All authenticated organization members.
  - **Response**:
    - If `format=json`: Comprehensive dump of assessment metadata, profile, baseline metrics, residual metrics, delta EAL, total security investment, net benefit, cost effectiveness, scenario distributions, and provenance record.
    - If `format=csv`: Multi-section CSV stream formatted for spreadsheet ingestion (Executive Summary, Scenario Metrics, Investment Ledger).

### 5.3. Slice 67D (Runtime Rate Limiting & Concurrency Guard)
- **Error Responses**:
  - `409 Conflict`: Returned by `POST /{assessment_id}/simulate` and `POST /{assessment_id}/investment-analysis` when a simulation is already running for the specified `assessment_id`.
  - `429 Too Many Requests`: Standard RFC-6585 response with `Retry-After` header when rate limits are exceeded.

### 5.4. Slice 67E (Provenance Schemas)
- Extend [`SimulationRunOut`](file:///home/oluleke/aeg8-portal/backend/app/simulation_reader.py#L59) to include:
  ```python
  engine_version: str | None
  git_commit_sha: str | None
  contract_version: str | None
  input_state_fingerprint: str | None
  ```

---

## 6. Frontend Changes

### 6.1. Routes & Layout
```
/                                             -> DashboardPage (Updated: brand hygiene, active metrics, no milestone card)
/assessments/:id/profile                      -> AssessmentProfilePage (New 67A: Profile & Cyber Budget form)
/assessments/:id/questionnaire                -> AssessmentQuestionnairePage
/assessments/:id/review                       -> AssessmentReviewPage
/assessments/:id/results                      -> AssessmentResultsPage
/assessments/:id/investments                  -> AssessmentInvestmentsPage
/assessments/:id/investment-analysis          -> AssessmentInvestmentAnalysisPage (What-If)
/assessments/:id/executive-summary            -> ExecutiveReportPage (New 67B: Board-ready print artifact)
```

### 6.2. Navigation Components
- **`AppShell.tsx`**:
  - Replace `AEG-8` with `Quantivis`.
  - Update `NAV_ITEMS`:
    - `Dashboard` (`/`) -> enabled
    - `Assessments` (`/`) -> enabled
  - Keep clean user/org profile switcher.
- **`AssessmentSubNav.tsx`** (New):
  - Sticky header bar on all assessment sub-pages displaying Assessment ID, current status badge (`draft`, `in_review`, `approved`), and interactive tab links with accessible active state indicators.

### 6.3. Profile & Cyber Budget Component (`AssessmentProfileForm.tsx`)
- Form inputs for organizational demographic data and financial context.
- Cyber Budget field with clear currency formatting (`NGN / USD / EUR / GBP`), direct helper text indicating its linkage to Budget Headroom in Investment Analysis.
- Unsaved changes indicator and TanStack Query cache invalidation upon submit.

### 6.4. Executive Report Page (`ExecutiveReportPage.tsx`)
- Layout structured strictly for A4 print and high-level executive review:
  - Header: Organization Name, Assessment Date, Status, Engine Version & Provenance Fingerprint.
  - Key Indicator Grid: Baseline EAL, Residual EAL, Risk Reduction ($\Delta\text{EAL}$), Total Investment, Modelled Net Benefit, Cost Effectiveness.
  - Risk Scenario Attribution Table: P95 Exposure by Threat Type (gross of insurance).
  - Capital Allocation Bar: Investment distribution across controls.
  - Print Trigger Bar: "Print / Save as PDF" button (`window.print()`) and "Download CSV / JSON" button, hidden during `@media print`.

---

## 7. Database / Data-Model Impact

### Crucial Finding: Existing Schema Sufficiency
The [`assessments`](file:///home/oluleke/aeg8-portal/backend/alembic/versions/0002_m3_schema.py#L120-L135) table **already contains** all necessary profile and budget columns created in Alembic migration `0002_m3_schema.py`:
- `industry`, `country`, `annual_revenue`, `employees`, `customer_count`, `business_units`, `cloud_providers`, `critical_applications`, `critical_third_parties`, `regulatory_frameworks`, `avg_revenue_per_day`, `max_tolerable_outage_hours`, `annual_cyber_budget`.

And table [`simulation_runs`](file:///home/oluleke/aeg8-portal/backend/alembic/versions/0002_m3_schema.py#L234-L255) already contains:
- `engine_version` (`String(50)`, nullable).
- `knowledge_base_version_id` (`UUID`, foreign key).

### Migration Scope Options
- **Option A (Zero Migrations — Recommended for MVP)**:
  - Utilize existing columns directly.
  - Store full provenance details in `engine_version` using standard structured string formatting (e.g., `1.0.0+v1.0.<sha7>`) or a compact JSON string.
  - Zero schema changes, zero database downtime, zero rollback risk.
- **Option B (Thin Additive Migration — Post-MVP or Clean Governance)**:
  - Alembic migration `0012_simulation_provenance.py` adding two nullable columns to `simulation_runs`:
    - `git_commit_sha` (`String(40)`, nullable).
    - `input_state_fingerprint` (`String(64)`, nullable).
  - Completely non-breaking; defaults to `NULL` for historical rows.

---

## 8. Provenance & Versioning Architecture (ADR-022)

### Repository ADR Number Verification
- Existing sequence: `ADR-001` through `ADR-021` in [`docs/adr/`](file:///home/oluleke/aeg8-portal/docs/adr).
- **Next available ADR number is strictly ADR-022**.

### ADR-022: Analytical Provenance, Engine Versioning, and Simulation Auditability
- **Context**: Cyber risk quantification results are used for board-level capital allocation and audit defense. Any recalculation must be reproducible.
- **Decision**:
  1. **Semantic Versioning**: Core engine adheres to SemVer (`MAJOR.MINOR.PATCH`).
  2. **Deterministic Input State Hash**: Calculate SHA-256 fingerprint from canonical JSON serialization of:
     - `assessment_id`
     - Pinned `knowledge_base_version_id`
     - Sorted control responses: `[[code, maturity], ...]`
     - Simulation parameters: `{trials: 10000, seed: 42, correlated: true}`
  3. **Runtime Stamp**: Every persistent simulation run stamps `engine_version`, `git_commit_sha`, `contract_version`, and `input_state_fingerprint`.
  4. **Historical Immunity**: Existing runs created prior to ADR-022 remain valid as legacy unversioned runs; they are never deleted, recalculated, or marked invalid.
  5. **What-If Transience**: Ephemeral prospective simulations (`/investment-analysis`) return the provenance envelope in their API response body but do not write to the permanent audit ledger.

---

## 9. Security Implications

- **Role-Based Access Control (RBAC)**:
  - `PATCH /api/assessments/{id}`: Restricted to `RISK_ANALYST`, `CISO`, and `ADMINISTRATOR`. Read-only `EXECUTIVE` cannot alter budget or profile data.
  - `GET /api/assessments/{id}/export`: Permitted for all authenticated organization members including `EXECUTIVE`.
- **Tenant Isolation**: All queries enforce strict organization membership validation via `_load_assessment_for_user`. Cross-tenant assessment access yields `HTTP 404 Not Found`.
- **Input Sanitization**: Numerical profile inputs (`annual_cyber_budget`, `annual_revenue`) require strict non-negative validation (`ge=0`) to prevent division by zero or NaN propagation in economic calculations.
- **DoS / Resource Exhaustion Protection**: Concurrency mutex and rate limits prevent malicious or accidental CPU exhaustion from parallel Monte Carlo evaluations.

---

## 10. Audit Implications

- **Immutability of Historical Decisions**: The Review Gate audit log ([`calibration_reviews`](file:///home/oluleke/aeg8-portal/backend/alembic/versions/0002_m3_schema.py#L207-L215) and [`calibration_edit_log`](file:///home/oluleke/aeg8-portal/backend/alembic/versions/0002_m3_schema.py#L218-L230)) is preserved untouched.
- **Non-Interference Guarantee**: Changes to `annual_cyber_budget` or profile metadata are recorded in `assessments.updated_at` without resetting the calibration status or modifying calibrated loss distribution parameters.
- **Regulatory Defensibility**: The executive export package (67B) with ADR-022 provenance fingerprinting enables internal audit and external regulators to trace any reported loss metric back to the exact code commit and control inputs used.

---

## 11. Test Strategy

```
========================================================================================
Test Suite Expansion
========================================================================================
1. Backend Unit & Router Tests (pytest tests/):
   - test_assessments_patch.py:
     * RBAC verification (EXECUTIVE rejected with 403; CISO/ANALYST accepted).
     * Non-negative validation for budget and revenue (422 on negative).
     * Verify updating budget preserves 'approved' or 'calibrated' status.
   - test_runtime_protection.py:
     * Test simultaneous requests to /simulate yield 409 Conflict for 2nd request.
     * Test rate-limiter returns 429 after threshold.
   - test_provenance_adr022.py:
     * Verify SimulationRun stamps engine_version, commit_sha, and input_state_fingerprint.
     * Verify deterministic fingerprint reproducibility.
   - test_export_endpoints.py:
     * Verify JSON and CSV structure match authoritative programme value figures.

2. Core Golden Tests (quantivis_core/tests/):
   - Re-verify 100% pass on 58 golden reference model tests.

3. Frontend Component & Integration Tests (vitest):
   - AssessmentProfileForm.test.tsx: form submission, validation error rendering.
   - ExecutiveReport.test.tsx: snapshot test for board metrics, print CSS class verification.
   - AppShell.test.tsx: brand name Quantivis, active nav items.
   - Concurrency UI tests: disabled button state during evaluation.
========================================================================================
```

---

## 12. Migration Requirements

- If **Option A (Zero Migration)** is selected:
  - **No Alembic migrations required**.
  - Immediate deployment capability.
- If **Option B (Thin Additive Migration)** is selected:
  - Migration script: `0012_simulation_provenance.py`
  - Up migration: Add nullable `git_commit_sha` and `input_state_fingerprint` to `simulation_runs`.
  - Down migration: Drop both columns cleanly (`op.drop_column`).
  - Safe for zero-downtime execution.

---

## 13. ADR Requirements

- **ADR-022: Analytical Provenance, Engine Versioning, and Simulation Auditability**
  - **Status**: Proposed
  - **Context**: Establishes audit immutability, semantic versioning of `quantivis_core`, and cryptographic input state fingerprinting for board deliverables.
  - **Sequence Check**: Directly succeeds `ADR-021` (`docs/adr/0021-investment-analysis-fair-epistemic-guardrails.md`).

---

## 14. Parallelisation Opportunities

Workstreams can proceed concurrently across two parallel tracks:

```
Track 1 (Commercial Frontend & UX):
┌─────────────────────────────────────────────────────────────┐
│ 67C: Brand Hygiene & Navigation Stepper                     │
│               ↓                                             │
│ 67A: Assessment Profile & Cyber Budget UI                   │
│               ↓                                             │
│ 67B: Executive Report Page & Print CSS                      │
└─────────────────────────────────────────────────────────────┘

Track 2 (Backend Governance & Runtime):
┌─────────────────────────────────────────────────────────────┐
│ 67D: Concurrency Lock & Rate Limiting Guard                 │
│               ↓                                             │
│ 67E: ADR-022 Provenance & Input Fingerprinting              │
│               ↓                                             │
│ 67B: Export API (JSON/CSV streaming)                        │
└─────────────────────────────────────────────────────────────┘
```

Both tracks merge cleanly into the delivery of Slice 67B.

---

## 15. Risks and Trade-offs

| Decision / Trade-off | Option Chosen | Alternative Rejected | Rationale |
| :--- | :--- | :--- | :--- |
| **PDF Generation** | Browser `@media print` + Print CSS | Backend WeasyPrint / Playwright | Backend PDF engines require 500MB+ system libraries, crash on complex fonts, and duplicate frontend chart layouts. Browser vector print produces superior board artifacts at zero runtime overhead. |
| **Simulation Concurrency** | In-Memory Mutex + Token Bucket | Celery + Redis + Flower | Celery/Redis introduces operational complexity, message queues, and worker orchestration not required for an MVP serving low-concurrency enterprise board reviews. |
| **Profile / Calibration Coupling** | Decoupled (Budget does not recalibrate) | Coupled (Budget change invalidates calibration) | Calibration models threat event frequencies and loss vulnerability. Annual budget is an economic constraint that only affects downstream budget headroom. Decoupling avoids annoying workflow locks. |
| **Provenance Granularity** | Thin envelope (Version, SHA, Fingerprint) | Full event-sourcing / raw sample capture | Saving 10,000 raw samples per scenario per run would balloon database storage by gigabytes per month without analytical benefit. Storing the seed and input fingerprint guarantees exact reproducibility on demand. |

---

## 16. Recommended Implementation Sequence

```
Step 1: Slice 67C (Navigation & Brand Hygiene)
  - Immediate visual uplift: Rename AEG-8 -> Quantivis in AppShell and header.
  - Activate sidebar navigation items and replace the Dashboard Milestone 1 card.

Step 2: Slice 67D (Runtime Protection)
  - Implement in-process concurrency guard and rate limiting on simulation endpoints.
  - Update frontend triggers to guarantee robust loading states and prevent double-clicks.

Step 3: Slice 67A (Profile & Cyber Budget)
  - Add PATCH /api/assessments/{id} and schemas.
  - Build Assessment Profile & Cyber Budget UI tab/drawer.
  - Feed cyber budget into What-If Budget Headroom.

Step 4: Slice 67E (Analytical Provenance & ADR-022)
  - Formalize ADR-022.
  - Implement engine versioning and input fingerprint stamping in simulation engine.

Step 5: Slice 67B (Executive Report / Board Artifact)
  - Build /assessments/:id/executive-summary print-optimized route.
  - Implement GET /api/assessments/:id/export (CSV/JSON).
```

---

## 17. Definition of Done for Each Slice

### Slice 67A (Profile & Cyber Budget)
- [ ] User can view and update organizational profile and cyber budget via UI and API.
- [ ] Input validation rejects negative values and invalid employee counts.
- [ ] Updating profile/budget does not alter assessment status (`calibrated` or `approved` remain untouched).
- [ ] Budget changes immediately reflect in the Budget Headroom calculation on the Investment Analysis page.
- [ ] Backend tests verify RBAC permissions and persistence.

### Slice 67B (Executive Report / Board Artifact)
- [ ] Navigating to `/assessments/:id/executive-summary` renders a clean, executive summary dashboard.
- [ ] `Ctrl+P` / `Cmd+P` or clicking "Print / Save as PDF" formats cleanly into an A4 document with navigation elements stripped.
- [ ] Risk numbers match the authoritative figures on [`AssessmentResultsPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentResults.tsx) and [`AssessmentInvestmentAnalysisPage`](file:///home/oluleke/aeg8-portal/frontend/src/pages/AssessmentInvestmentAnalysis.tsx).
- [ ] "Download CSV" exports a structured spreadsheet containing baseline metrics, residual metrics, and investment summary.

### Slice 67C (Navigation & Brand Hygiene)
- [ ] Zero occurrences of legacy placeholder name `AEG-8` in customer-facing UI headers and titles.
- [ ] In-assessment subnav allows frictionless movement between Questionnaire, Review, Results, Investments, What-If, and Report.
- [ ] Dashboard displays an active workspace summary; stale "Milestone 1" placeholder card is removed.
- [ ] All Vitest layout and routing tests pass.

### Slice 67D (Runtime Protection)
- [ ] Simultaneous simulation requests for the same assessment return `HTTP 409 Conflict`.
- [ ] Burst requests exceeding 5/min return `HTTP 429 Too Many Requests`.
- [ ] Frontend buttons immediately enter disabled/loading state during simulation execution.
- [ ] Zero worker crashes or orphaned threads during concurrent user stress tests.

### Slice 67E (Analytical Provenance & ADR-022)
- [ ] `ADR-022` committed in `docs/adr/`.
- [ ] Every new `SimulationRun` row records `engine_version`, `git_commit_sha`, and `input_state_fingerprint`.
- [ ] Historical pre-ADR-022 simulation runs remain queryable and valid.
- [ ] Deterministic verification test proves that identical inputs yield identical fingerprints.

---

## 18. Strategic Decisions & Shortest Safe Path

### Q1: Can cyber budget be updated without invalidating calibration?
> **Yes.**  
> **Rationale**: In the Quantivis architecture, the Calibration Engine operates strictly on control maturity responses and Knowledge Base FAIR mapping rules to produce threat event frequencies ($\text{TEF}$), vulnerability ($V$), and loss magnitude distributions. Organizational cyber budget is an external financial constraint used exclusively in **Decision Analytics** (specifically for Remaining Budget Headroom and Prospective Budget Surplus/Deficit in [`evaluate_investment_analysis`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L22-L180)). Updating the budget does not change the risk physics or calibrate loss parameters. Thus, updating budget should be permitted in any status, including `approved`, without triggering recalibration or resetting the review gate.

### Q2: Is PDF generation in the browser (print CSS) sufficient for executive reporting, or is backend PDF rendering mandatory?
> **Browser `@media print` CSS is completely sufficient and strongly recommended for MVP.**  
> **Rationale**: Backend PDF engines (WeasyPrint, Chromium/Playwright, ReportLab) add massive Docker image overhead, create complex font rendering challenges across Linux and client environments, and require maintaining duplicate layout templates. A dedicated print-optimized React route styled with Tailwind print utilities (`print:hidden`, `@media print`, page-break rules) enables executives to generate crisp, vector-rendered PDFs directly via standard browser print. Paired with a raw CSV/JSON data download endpoint, this fulfills 100% of executive and board artifact needs with zero operational overhead.

### Q3: What is the minimal viable provenance model that preserves auditability without excessive operational overhead?
> **The 4-tuple Provenance Stamp.**  
> **Definition**:
> 1. `engine_version`: e.g., `"1.0.0"`
> 2. `knowledge_base_version_id`: pinned UUID (already captured in [`SimulationRun`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L40))
> 3. `git_commit_sha`: 7-character or 40-character commit hash
> 4. `input_state_fingerprint`: SHA-256 hash of sorted control inputs, seed, and trial count.  
> **Rationale**: This model requires zero sample-level raw data persistence, avoids database bloat, and provides cryptographic proof of the assessment state, engine state, and simulation parameters at run time.

### Q4: What is the shortest safe path to a commercially demonstrable MVP?
> **The 3-Step Sequence: `67C` $\rightarrow$ `67A` $\rightarrow$ `67B`.**  
> 1. **Step 1 (67C - 0.5 day)**: Brand hygiene (Quantivis) + activate contextual subnav + clear Dashboard Milestone 1 card. Immediately transforms the portal into a professional, cohesive app.
> 2. **Step 2 (67A - 1 day)**: Enable `PATCH /api/assessments/{id}` to set Annual Cyber Budget and profile data. Unlocks real Budget Headroom figures in What-If modeling.
> 3. **Step 3 (67B - 1.5 days)**: Deliver the Executive Board Report page with Print CSS and CSV download. Provides the definitive deliverable that executives, CISOs, and board members pay for.  
> *(Slices 67D and 67E can follow immediately to harden concurrency and lock in long-term analytical governance).*
