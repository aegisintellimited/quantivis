# QUANTIVIS — COMMERCIAL MVP + ANALYTICAL GOVERNANCE
## Architecture Plan Reconciliation & Final Implementation Plan

**Target Commit / Baseline**: [`91b3e2e`](file:///home/oluleke/aeg8-portal) (Master)  
**Readiness Verification**: All test suites fully green (341 Backend Pytest, 58 Quantivis Core Simulation Tests, 191 Frontend Vitest).  
**Execution Directives**: Strictly Architecture Planning & Reconciliation Only. Zero production code modified, zero migrations executed, zero Linear issues created, zero ADR files committed in this step.

---

## 1. Revised Slice Decomposition

The five candidate slices are refined to cleanly separate commercial interface deliverables from analytical governance and runtime infrastructure:

```mermaid
flowchart TD
    subgraph Track1 ["Track 1: Commercial Interface & Experience"]
        67C["Slice 67C: Product Navigation & Brand Hygiene"]
        67A["Slice 67A: Assessment Profile & Cyber Budget"]
        67B["Slice 67B: Executive Report / Board Artifact"]
    end

    subgraph Track2 ["Track 2: Analytical Governance & Runtime Protection"]
        67D["Slice 67D: Runtime Protection (Provider Abstraction)"]
        67E["Slice 67E: Analytical Provenance & Versioning (ADR-022)"]
    end

    67C --> 67A
    67A --> 67B
    67D --> 67B
    67E --> 67B
```

- **Slice 67A — Assessment Profile & Cyber Budget**: Exposes organizational profile attributes and cyber budget via authenticated `PATCH /api/assessments/{id}` and an Assessment Profile drawer. Implements strict two-tier field governance separating pure financial constraints from operational scale inputs.
- **Slice 67B — Executive Report / Board Artifact**: Introduces an executive-ready, print-first CSS deliverable (`/assessments/:id/executive-summary`) presenting executive loss curves, residual vs. inherent exposure, top 3 risks, and capital allocation recommendations, paired with an authoritative multi-table CSV/JSON data download endpoint.
- **Slice 67C — Product Navigation & Brand Hygiene**: Unifies branding to **Quantivis** across all UI surfaces, activates context-aware navigation, implements an in-assessment subnav stepper, and replaces the obsolete Dashboard "Milestone 1" placeholder card with an active workspace posture summary.
- **Slice 67D — Runtime Protection**: Establishes an extensible runtime protection boundary (abstract lock and rate-limiter provider interfaces) with a lightweight, thread-safe in-memory provider for current standalone VPS deployment, full timeout/TTL crash recovery, and stable HTTP 409/429 error semantics.
- **Slice 67E — Analytical Provenance & Versioning (ADR-022)**: Formalizes ADR-022, introducing a thin additive database migration (`0012_simulation_provenance.py`) and a quad-component provenance envelope (`engine_version`, `git_commit_sha`, `contract_version`, `input_state_fingerprint`) derived from the canonical serialization of the final analytical input payload fed directly to `quantivis_core`.

---

## 2. Revised Dependency Graph

```
67C (Brand & Nav) ─────────┐
                           ▼
                    67A (Profile & Budget) ─────┐
                                                ▼
67D (Runtime Protection) ─────────────────────► 67B (Executive Board Report)
                                                ▲
67E (Provenance / ADR-022) ─────────────────────┘
```

| Slice | Hard Pre-requisites | Non-Blocking Concurrency | Downstream Enablers |
| :--- | :--- | :--- | :--- |
| **67C** | Master baseline (`91b3e2e`) | Can run parallel to 67D and 67E | Unlocks contextual routes for 67A and 67B |
| **67D** | Master baseline (`91b3e2e`) | Can run parallel to 67C and 67A | Protects Monte Carlo execution in 67B and What-If |
| **67A** | 67C (Navigation subnav) | Can run parallel to 67D and 67E | Supplies real `annual_cyber_budget` to 67B & What-If |
| **67E** | Master baseline (`91b3e2e`) | Can run parallel to 67C, 67A, 67D | Injects cryptographic provenance into 67B exports |
| **67B** | 67A, 67C, 67D, 67E | Culminating commercial artifact | Commercial deliverable for board presentations |

---

## 3. Final Architecture for 67A–67E

### 3.1. Slice 67A: Assessment Profile & Cyber Budget
- **Domain Separation**: Segregates assessment attributes into pure financial planning constraints (`annual_cyber_budget`) and operational scale inputs (`annual_revenue`, `avg_revenue_per_day`, `max_tolerable_outage_hours`, `customer_count`, `employees`, etc.).
- **Calibration Isolation**: Preserves the mathematical boundary that FAIR calibration in [`calibration_engine.py`](file:///home/oluleke/aeg8-portal/backend/app/calibration_engine.py#L117) operates strictly on control maturity answers and Knowledge Base mapping rules. Updating `annual_cyber_budget` dynamically recalculates Remaining Budget Headroom and Prospective Budget Surplus/Deficit in [`investment_analysis.py`](file:///home/oluleke/aeg8-portal/backend/app/investment_analysis.py#L190) without disturbing calibration status or invalidating approved reviews.
- **Scale Immutability**: Operational scale fields cannot be silently mutated on an approved assessment. Modifying operational metrics post-approval requires explicit administrative confirmation and audit logging.

### 3.2. Slice 67B: Executive Report / Board Artifact
- **Zero-Bloat Browser Print Engine**: Avoids heavyweight server-side PDF libraries (WeasyPrint, Playwright, Chromium binaries) that cause Docker container bloat (>500MB), font substitution bugs, and layout drift.
- **Dedicated Print Route**: Employs `/assessments/:id/executive-summary` with print-specific Tailwind CSS utilities (`@media print`, `@page { size: A4 landscape; margin: 12mm; }`, `break-inside: avoid`). Clicking "Print / Save as PDF" invokes `window.print()`, generating high-contrast vector PDFs.
- **Authoritative Data Stream**: Provides `GET /api/assessments/{id}/export?format=csv|json` streaming executive loss statistics, scenario attributions, and provenance hashes directly from authoritative backend services.

### 3.3. Slice 67C: Product Navigation & Brand Hygiene
- **Brand Unification**: Replaces `AEG-8` with `Quantivis` across [`AppShell.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AppShell.tsx), header banners, metadata, and browser document titles.
- **In-Assessment Stepper**: Implements [`AssessmentSubNav.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/components/AssessmentSubNav.tsx) rendering an accessible, status-aware tab bar across all `/assessments/:id/*` views:
  `Profile & Budget` $\rightarrow$ `Questionnaire` $\rightarrow$ `Review Gate` $\rightarrow$ `Results & Value` $\rightarrow$ `Investments` $\rightarrow$ `What-If Analysis` $\rightarrow$ `Executive Report`.
- **Dashboard Workspace Overhaul**: Removes the stale "Milestone 1" placeholder from [`Dashboard.tsx`](file:///home/oluleke/aeg8-portal/frontend/src/pages/Dashboard.tsx#L58-L65); renders an active workspace overview summarizing organization risk metrics and assessment progress.

### 3.4. Slice 67D: Runtime Protection (Provider Abstraction)
- **Extensible Architecture**: Introduces abstract `SimulationLockProvider` and `RateLimiterProvider` interfaces located in `app/runtime_protection/`.
- **MVP Implementation**: Uses a robust in-memory provider (`InMemorySimulationLockProvider` and `InMemoryTokenBucketLimiter`) with monotonic millisecond clocks, per-lock TTLs (30 seconds) for automatic crash recovery, and thread-safe operations.
- **Future-Proofing**: Clean dependency injection allows swapping to `RedisSimulationLockProvider` and `RedisTokenBucketLimiter` when scaling to multiple workers or Kubernetes pods without altering router logic or API schemas.
- **HTTP Semantics**: Guarantees deterministic `HTTP 409 Conflict` (when a simulation is currently active for the target assessment) and `HTTP 429 Too Many Requests` (when user/organization rate limits are exceeded, with standard `Retry-After` headers).

### 3.5. Slice 67E: Analytical Provenance & Versioning (ADR-022)
- **Comprehensive Final Input State Hashing**: Rather than hashing raw questionnaires, the engine extracts a canonical dictionary of the **final analytical state** consumed directly by [`run_simulation`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/simulation.py#L26) (calibrated scenarios, baseline scenarios, cascade uplifts, correlation coefficients, FX rates, random seed, and trial count).
- **Additive Database Schema**: Implements migration `0012_simulation_provenance.py` adding `git_commit_sha`, `contract_version`, and `input_state_fingerprint` to [`simulation_runs`](file:///home/oluleke/aeg8-portal/backend/app/simulation_models.py#L29-L60) as nullable columns, maintaining total backward compatibility.
- **What-If Transience**: Ephemeral prospective evaluations return the provenance envelope in the API response payload without persisting to the database.

---

## 4. Exact Provenance Model (Correction 1)

### 4.1. Investigation of the Real Execution Path
Tracing the execution in [`run_and_persist_simulation`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py#L53-L144) demonstrates that [`quantivis_core.simulation.run_simulation`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/simulation.py#L26) consumes:
1. **Calibrated Scenarios**: Extracted via [`load_simulation_inputs`](file:///home/oluleke/aeg8-portal/backend/app/simulation_adapter.py#L226) from [`CalibratedScenario`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L160) (incorporating control maturity answers, applied FAIR rules, and manual edits from [`calibration_edit_log`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L218)).
2. **Baseline Scenarios**: Extracted via [`load_baseline_simulation_inputs`](file:///home/oluleke/aeg8-portal/backend/app/simulation_adapter.py#L303) from [`RiskModel`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L47) for the pinned [`KnowledgeBaseVersion`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L26).
3. **Cascade Rules**: Extracted from [`CalibratedCascadeRule`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L173) and [`CascadeRuleDefault`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L82).
4. **Correlation Matrices**: Extracted from [`CalibratedCorrelation`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L180) and [`CorrelationDefault`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L96).
5. **Foreign Exchange Parameters**: `fx_min`, `fx_ml`, `fx_max`, `base_fx` from the pinned [`KnowledgeBaseVersion`](file:///home/oluleke/aeg8-portal/backend/app/knowledge_models.py#L26).
6. **Simulation Controls**: `n_trials=10000`, `seed=42`, `correlated=True`, `reg_multiplier=1.0`, `stress_multiplier=1.0`.

Hashing only the raw control-response list is insufficient: it ignores manual analyst adjustments in the Review Gate, cascade adjustments, correlation overrides, baseline definitions, and FX parameters.

### 4.2. Canonical Representation of the Final Analytical Input State
The input state fingerprint is computed immediately prior to executing `run_simulation()` by serializing the exact parameters passed into the engine into a canonical dictionary structure:

```python
canonical_input_payload = {
    "simulation_config": {
        "trials": 10000,
        "seed": 42,
        "correlated": True,
        "reg_multiplier": 1.0,
        "stress_multiplier": 1.0,
    },
    "fx_parameters": {
        "fx_min": round(fx_min, 6),
        "fx_ml": round(fx_ml, 6),
        "fx_max": round(fx_max, 6),
        "base_fx": round(base_fx, 6),
    },
    "calibrated_scenarios": [
        {
            "code": s.code,
            "sequence_number": s.sequence_number,
            "tef_min": round(s.tef_min, 6),
            "tef_ml": round(s.tef_ml, 6),
            "tef_max": round(s.tef_max, 6),
            "vulnerability": round(s.vulnerability, 6),
            "primary_loss_min": round(s.primary_loss_min, 6),
            "primary_loss_ml": round(s.primary_loss_ml, 6),
            "primary_loss_max": round(s.primary_loss_max, 6),
            "fx_share": round(s.fx_share, 6),
            "secondary_probability": round(s.secondary_probability, 6),
            "secondary_loss_min": round(s.secondary_loss_min, 6),
            "secondary_loss_ml": round(s.secondary_loss_ml, 6),
            "secondary_loss_max": round(s.secondary_loss_max, 6),
        }
        for s in sorted(calibrated_inputs["scenarios"], key=lambda x: x.sequence_number)
    ],
    "baseline_scenarios": [
        {
            "code": s.code,
            "sequence_number": s.sequence_number,
            "tef_min": round(s.tef_min, 6),
            "tef_ml": round(s.tef_ml, 6),
            "tef_max": round(s.tef_max, 6),
            "vulnerability": round(s.vulnerability, 6),
            "primary_loss_min": round(s.primary_loss_min, 6),
            "primary_loss_ml": round(s.primary_loss_ml, 6),
            "primary_loss_max": round(s.primary_loss_max, 6),
            "fx_share": round(s.fx_share, 6),
            "secondary_probability": round(s.secondary_probability, 6),
            "secondary_loss_min": round(s.secondary_loss_min, 6),
            "secondary_loss_ml": round(s.secondary_loss_ml, 6),
            "secondary_loss_max": round(s.secondary_loss_max, 6),
        }
        for s in sorted(baseline_inputs["scenarios"], key=lambda x: x.sequence_number)
    ],
    "calibrated_cascade_rules": [
        {
            "trigger": r.trigger_code,
            "affected": r.affected_code,
            "uplift": round(r.uplift, 6),
            "seq": r.sequence_number,
        }
        for r in sorted(calibrated_inputs["cascade_rules"], key=lambda x: x.sequence_number)
    ],
    "baseline_cascade_rules": [
        {
            "trigger": r.trigger_code,
            "affected": r.affected_code,
            "uplift": round(r.uplift, 6),
            "seq": r.sequence_number,
        }
        for r in sorted(baseline_inputs["cascade_rules"], key=lambda x: x.sequence_number)
    ],
    "correlation_matrix": [
        [round(float(val), 6) for val in row]
        for row in calibrated_inputs["correlation_matrix"]
    ],
}
```

- **Hashing Protocol**: The dictionary is serialized to JSON with `sort_keys=True, separators=(',', ':')` and hashed using `hashlib.sha256(canonical_bytes).hexdigest()`.
- **Properties**: 
  - Produces an exact 64-character hexadecimal digest (`input_state_fingerprint`).
  - Does NOT persist 10,000 raw simulation samples.
  - Guarantees that any variation in calibration rules, baselines, manual edits, or simulation arguments alters the fingerprint.

---

## 5. Exact Versioning Model (Correction 1)

### 5.1. Definition and Relationships of Versioning Entities

```
┌───────────────────────────────────────────────────────────────────────────────────┐
│                           QUANTIVIS PROVENANCE ENVELOPE                           │
├──────────────────────────┬────────────────────────────────────────────────────────┤
│ Entity                   │ Meaning & Scope                                        │
├──────────────────────────┼────────────────────────────────────────────────────────┤
│ engine_version           │ Semantic package version of quantivis_core (e.g. 1.0.0)│
│ git_commit_sha           │ Exact git commit hash of deployed backend build        │
│ contract_version         │ Golden regression contract version (e.g. v1.0)         │
│ kb_version               │ Semantic release name of pinned Knowledge Base data    │
│ input_state_fingerprint  │ SHA-256 hash of canonical final analytical inputs      │
└──────────────────────────┴────────────────────────────────────────────────────────┘
```

1. **`engine_version`** (Code Logic Version):
   - **Definition**: The version of the numerical Monte Carlo engine (`quantivis_core.__version__`, starting at `"1.0.0"`).
   - **Scope**: Identifies the code algorithms (e.g., PERT sampling formulas, correlation shock application, matrix cholesky decomposition).
2. **`git_commit_sha`** (Source Tree Provenance):
   - **Definition**: The full 40-character (or 7-character short) git commit hash of the build artifact (injected via `GIT_COMMIT_SHA` environment variable or build manifest).
   - **Scope**: Direct technical audit trail to the source repository.
3. **`contract_version`** (Methodology & Regression Contract):
   - **Definition**: Architectural specification binding the execution to a formal golden regression contract.
   - **Scope**: `"v1.0"` refers to the 8 canonical Reference Model scenarios and numerical identity tolerances (`rel=1e-5`) codified in ADR-020 and ADR-021.
4. **`kb_version`** (Domain Knowledge Data Version):
   - **Definition**: Pinned UUID and semantic string (`knowledge_base_versions.version`, e.g., `"1.0.0"`).
   - **Scope**: Encompasses FAIR mapping rules, default baselines, default correlations, and FX assumptions.
5. **`model_version` / Methodology Framework**:
   - Resolved as the formal coupling of `contract_version` (`v1.0`) and `kb_version` (`1.0.0`). To avoid unnecessary abstraction layers, Quantivis Reference Model v1 is formally defined by this pair.

### 5.2. Exposure & Persistence Matrix

| Provenance Component | Database Persistence | API Exposure | Executive Report Exposure | Internal Log Only |
| :--- | :--- | :--- | :--- | :--- |
| **`engine_version`** | `simulation_runs.engine_version` (`VARCHAR(50)`) | Yes (`SimulationRunOut`) | Yes (Header / Footer) | No |
| **`git_commit_sha`** | `simulation_runs.git_commit_sha` (`VARCHAR(40)`) | Yes (`SimulationRunOut`) | Yes (Short 7-char hash) | No |
| **`contract_version`** | `simulation_runs.contract_version` (`VARCHAR(20)`)| Yes (`SimulationRunOut`) | Yes (Audit badge) | No |
| **`kb_version_id`** | `simulation_runs.knowledge_base_version_id` (`UUID`) | Yes (`SimulationRunOut`) | Yes (Release label) | No |
| **`input_state_fingerprint`**| `simulation_runs.input_state_fingerprint` (`VARCHAR(64)`)| Yes (`SimulationRunOut`) | Yes (Verification badge)| No |

---

## 6. Runtime Protection Abstraction (Correction 2)

### 6.1. Architecture & Provider Interfaces
To prevent locking Quantivis into a single-process architecture while maintaining simplicity for today's deployment, runtime protection is structured behind two abstract protocols in `app/runtime_protection/base.py`:

```python
from typing import Protocol
import uuid

class SimulationLockProvider(Protocol):
    """Abstract interface for assessment-level simulation execution locks."""
    async def acquire_lock(self, assessment_id: uuid.UUID, ttl_seconds: float = 30.0) -> bool:
        """Attempt to acquire an exclusive execution lock for assessment_id."""
        ...

    async def release_lock(self, assessment_id: uuid.UUID) -> None:
        """Release the execution lock for assessment_id."""
        ...

    async def is_locked(self, assessment_id: uuid.UUID) -> bool:
        """Check if assessment_id currently has an active, unexpired lock."""
        ...


class RateLimiterProvider(Protocol):
    """Abstract interface for request throttling across users and organisations."""
    async def check_rate_limit(
        self, key: str, max_requests: int, window_seconds: float
    ) -> tuple[bool, int, float]:
        """
        Check rate limit for key.
        Returns: (is_allowed, remaining_quota, retry_after_seconds)
        """
        ...
```

### 6.2. In-Memory Implementation (Current VPS Deployment)
- **`InMemorySimulationLockProvider`**:
  - Maintains an in-memory dictionary mapping `assessment_id` to `(worker_thread_id, expiration_timestamp)`.
  - Uses `time.monotonic()` to guarantee immunity to system wall-clock adjustments.
  - Thread-safe via `asyncio.Lock`.
- **`InMemoryTokenBucketLimiter`**:
  - Sliding-window / token-bucket counter per `org_id` and `user_id`.
  - Configured default: 5 simulation evaluations per minute per user/organization.

### 6.3. Crash Resilience & Lock TTL
- **Worker Crash Safety**: Every lock acquisition requires an explicit `ttl_seconds` (default: 30.0s). If an unhandled worker crash or thread termination occurs while holding a lock, subsequent calls to `acquire_lock` evaluate `time.monotonic() >= expiration_timestamp`. An expired lock is treated as automatically released.
- **Context Manager**: Routers acquire the lock via an asynchronous context manager ensuring release in a `finally` block:

```python
@asynccontextmanager
async def simulation_runtime_guard(
    assessment_id: uuid.UUID,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    lock_provider: SimulationLockProvider,
    rate_limiter: RateLimiterProvider,
):
    # 1. Rate limiting check (user/org level)
    allowed, remaining, retry_after = await rate_limiter.check_rate_limit(
        key=f"sim_rate:{org_id}:{user_id}", max_requests=5, window_seconds=60.0
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Simulation rate limit exceeded. Retry in {int(retry_after)} seconds.",
            headers={"Retry-After": str(int(retry_after))},
        )

    # 2. Concurrency lock check (assessment level)
    acquired = await lock_provider.acquire_lock(assessment_id, ttl_seconds=30.0)
    if not acquired:
        raise HTTPException(
            status_code=409,
            detail="A simulation is currently in progress for this assessment. Please wait.",
        )
    try:
        yield
    finally:
        await lock_provider.release_lock(assessment_id)
```

### 6.4. Protection Policy: `/simulate` vs. `/investment-analysis`
- **`POST /api/assessments/{id}/simulate`**:
  - Mutating, persistent operation that appends to `simulation_runs`.
  - Enforces **Exclusive Assessment Lock** (HTTP 409 if duplicate simulation triggered).
  - Enforces User/Org Rate Limiting (HTTP 429).
- **`POST /api/assessments/{id}/investment-analysis`** (What-If):
  - Read-only, transient counterfactual computation.
  - Does NOT take an exclusive lock on the assessment (multiple analysts can explore independent What-If scenarios simultaneously).
  - Enforces **User/Org Rate Limiting** (HTTP 429) to prevent CPU starvation on FastAPI worker pools.

### 6.5. Future Distributed Path
When Quantivis scales to multiple FastAPI containers behind a load balancer:
- Replace `InMemorySimulationLockProvider` with `RedisSimulationLockProvider` (using standard `SET key token NX PX 30000` and atomic Lua release scripts).
- Replace `InMemoryTokenBucketLimiter` with Redis token bucket.
- **Zero router changes, zero API contract changes, zero frontend changes**.

---

## 7. Post-Approval Field-Edit Governance (Correction 3)

### 7.1. Systematic Inventory of Assessment Fields

Every field on [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37-L79) is mapped below against its analytical consumption across Quantivis services:

| Field Name | Category | Calibration Input? | Simulation Input? | Programme Value Input? | Investment Analysis Input? | Informational Only? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`annual_cyber_budget`** | **Group A (Financial)** | No | No | No | **Yes** (Budget Headroom) | No |
| **`annual_revenue`** | **Group B (Scale Metric)** | No (v1) | No (v1) | No (v1) | No (v1) | Yes (v1) / Future Scale |
| **`avg_revenue_per_day`** | **Group B (Scale Metric)** | No (v1) | No (v1) | No (v1) | No (v1) | Yes (v1) / Future BI |
| **`max_tolerable_outage_hours`** | **Group B (Scale Metric)** | No (v1) | No (v1) | No (v1) | No (v1) | Yes (v1) / Future BI |
| **`customer_count`** | **Group B (Scale Metric)** | No (v1) | No (v1) | No (v1) | No (v1) | Yes (v1) / Future Breach |
| **`employees`** | **Group B (Scale Metric)** | No (v1) | No (v1) | No (v1) | No (v1) | Yes (v1) / Future Scale |
| **`industry`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`country`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`business_units`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`cloud_providers`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`critical_applications`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`critical_third_parties`** | **Group C (Context Metadata)**| No | No | No | No | Yes |
| **`regulatory_frameworks`** | **Group C (Context Metadata)**| No | No | No | No | Yes |

### 7.2. Field-Level Governance & Edit Rules

```
Field Edit Governance Lifecycle:
┌────────────────────────────────────────────────────────────────────────┐
│ Group A: Pure Financial Planning Constraint (annual_cyber_budget)      │
│  - Freely editable in ALL states (draft, calibrated, approved).        │
│  - Never resets Review Gate; never invalidates simulations.            │
│  - Changes audit-logged to Assessment.updated_at.                      │
├────────────────────────────────────────────────────────────────────────┤
│ Group B: Operational Scale Metrics (revenue, outage hours, employees)  │
│  - Freely editable in draft.                                           │
│  - Editable in calibrated / in_review (retains calibration in v1).     │
│  - Once APPROVED: LOCKED by default. Modification requires explicit    │
│    CISO/Administrator action; records audit entry and flags assessment │
│    metadata without silently changing the approved operational profile.│
├────────────────────────────────────────────────────────────────────────┤
│ Group C: Contextual Profile Metadata (industry, country, vendors)      │
│  - Editable in draft, calibrated, in_review, approved.                 │
│  - Pure context; does not affect analytical calculations.              │
└────────────────────────────────────────────────────────────────────────┘
```

#### Detailed Rule Matrix:
1. **`annual_cyber_budget` (Group A)**:
   - *Editable before calibration?* Yes.
   - *Editable after calibration?* Yes.
   - *Editable after approval?* Yes.
   - *Does editing require recalibration?* **No.** Calibration models threat frequency and vulnerability from control maturity; it is independent of budget constraints.
   - *Does editing require re-review?* **No.**
   - *Does editing invalidate existing simulations?* **No.**
   - *Does editing require a new assessment?* **No.**
   - *Audit logging*: Logged with timestamp and updating user ID.

2. **Operational Scale Metrics (Group B: `annual_revenue`, `avg_revenue_per_day`, `max_tolerable_outage_hours`, `customer_count`, `employees`)**:
   - *Editable before calibration?* Yes.
   - *Editable after calibration?* Yes.
   - *Editable after approval?* **Restricted / Requires Warning.** While Reference Model v1 does not scale parameters from these fields today, allowing silent alteration of organizational scale on an approved assessment undermines board auditability.
   - *Policy*: Updating Group B fields on an `approved` assessment requires `Role.CISO` or `Role.ADMINISTRATOR`, generates a structured audit log entry in `calibration_edit_log`, and preserves the existing simulation results. If a future Reference Model v2 binds these fields to calibration math, post-approval edits will automatically transition status to `in_review`.

---

## 8. Database / Migration Recommendation

### Recommendation: Thin Additive Migration (`0012_simulation_provenance.py`)
We explicitly reject overloading `engine_version` (Option A). Storing git commit SHAs, contract versions, and 64-character SHA-256 fingerprints inside a single string violates first-normal-form relational design, creates parsing fragility, and exceeds the existing `VARCHAR(50)` column size.

A clean, additive migration is recommended:
- **Migration Script**: `backend/alembic/versions/0012_simulation_provenance.py`
- **Schema Changes**:
  ```python
  def upgrade() -> None:
      op.add_column("simulation_runs", sa.Column("git_commit_sha", sa.String(40), nullable=True))
      op.add_column("simulation_runs", sa.Column("contract_version", sa.String(20), nullable=True))
      op.add_column("simulation_runs", sa.Column("input_state_fingerprint", sa.String(64), nullable=True))

  def downgrade() -> None:
      op.drop_column("simulation_runs", "input_state_fingerprint")
      op.drop_column("simulation_runs", "contract_version")
      op.drop_column("simulation_runs", "git_commit_sha")
  ```
- **Invariants**:
  - **100% Additive & Nullable**: Historical simulation runs created prior to this migration retain `NULL` for these columns without invalidation.
  - **Zero Database Downtime**: Non-blocking `ADD COLUMN` in PostgreSQL.
  - **Fully Reversible**: Clean `downgrade()` implementation.

---

## 9. API Changes

### 9.1. Profile & Cyber Budget (`routers/assessments.py`)
- **`PATCH /api/assessments/{assessment_id}`**
  - **Authorization**: `RISK_ANALYST`, `CISO`, `ADMINISTRATOR`.
  - **Request Schema (`AssessmentUpdateIn`)**:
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
  - **Response Schema (`AssessmentDetailOut`)**:
    Returns full assessment representation including ID, status, timestamps, and all populated profile/budget fields.

### 9.2. Executive Export Data Stream
- **`GET /api/assessments/{assessment_id}/export`**
  - **Query Parameter**: `format: Literal["json", "csv"] = "json"`
  - **Authorization**: All authenticated members (`EXECUTIVE`, `RISK_ANALYST`, `CISO`, `ADMINISTRATOR`).
  - **Response**:
    - `format=json`: Complete structured JSON including assessment profile, simulation baseline vs. residual percentiles, scenario distributions, actual investments, programme value metrics, and provenance record.
    - `format=csv`: Multi-table CSV export designed for financial modeling and board audit packets.

### 9.3. Simulation Schemas (`schemas.py` / `simulation_reader.py`)
- Extend [`SimulationRunOut`](file:///home/oluleke/aeg8-portal/backend/app/simulation_reader.py#L59):
  ```python
  engine_version: str | None = None
  git_commit_sha: str | None = None
  contract_version: str | None = None
  input_state_fingerprint: str | None = None
  ```

---

## 10. Frontend Changes

### 10.1. Routes & Pages
- **`/assessments/:id/executive-summary`** (New Page):
  - Executive summary presentation page built specifically for board review and `@media print` export.
- **`/assessments/:id/profile`** (New Drawer or View):
  - Assessment Profile & Cyber Budget form allowing authorized users to edit budget and operational parameters.
- **`DashboardPage.tsx`**:
  - Retire Milestone 1 banner.
  - Display active workspace posture card.

### 10.2. Navigation Components
- **`AppShell.tsx`**:
  - Replace `AEG-8` with `Quantivis`.
  - Enable top-level navigation links (`Dashboard`, `Assessments`).
- **`AssessmentSubNav.tsx`**:
  - Contextual subnav stepper for assessment workspaces displaying assessment ID, status badge, and deep links across the 7 sub-views.

---

## 11. Test Strategy

```
========================================================================================
Test Expansion Matrix
========================================================================================
1. Slice 67E (Analytical Provenance & ADR-022):
   - test_provenance_determinism:
     * Assert identical final input states produce identical SHA-256 fingerprints.
   - test_provenance_sensitivity:
     * Change single parameter (e.g. TEF by 0.001, seed, or FX rate) -> assert fingerprint changes.
   - test_provenance_persistence:
     * Assert run_and_persist_simulation stamps engine_version, git_commit_sha, contract_version,
       and input_state_fingerprint into Postgres.
   - test_legacy_runs_backward_compatibility:
     * Assert simulation runs with NULL provenance fields serialize cleanly in SimulationRunOut.
   - test_what_if_transience:
     * Assert Investment Analysis returns provenance envelope in response body without DB writes.

2. Slice 67D (Runtime Protection):
   - test_concurrency_lock_prevents_duplicate_runs:
     * Simultaneous POST /simulate calls -> second call receives HTTP 409 Conflict.
   - test_rate_limiter_throttling:
     * Calling /simulate 6 times in 1 minute -> 6th call receives HTTP 429 with Retry-After.
   - test_lock_ttl_expiration_recovery:
     * Simulate worker crash (lock not released) -> after 30s TTL, new run succeeds.
   - test_what_if_rate_limiting:
     * Rapid What-If evaluations throttled via 429 without database lock contention.

3. Slice 67A (Profile & Cyber Budget):
   - test_patch_assessment_permissions:
     * EXECUTIVE role rejected with HTTP 403; RISK_ANALYST/CISO/ADMINISTRATOR accepted.
   - test_budget_update_preserves_status:
     * Update annual_cyber_budget on 'approved' assessment -> status remains 'approved'.
   - test_budget_headroom_reactive_update:
     * Update budget from None to 50M -> What-If headroom updates accordingly.
   - test_operational_scale_audit_log:
     * Update annual_revenue on approved assessment -> assert calibration_edit_log entry created.

4. Slice 67B & 67C (Frontend & Reporting):
   - ExecutiveReport.test.tsx: Verifies print CSS classes and loss figures rendering.
   - AppShell.test.tsx: Verifies Quantivis branding and active navigation.
========================================================================================
```

---

## 12. ADR Requirements

### Repository ADR Check
- Verified sequence in `docs/adr/`: `ADR-001` through `ADR-021` exist.
- **Strictly assignable number is ADR-022**.

### Scope of ADR-022: Analytical Provenance, Versioning, and Assessment Field Governance
- **Title**: `ADR-022: Analytical Provenance Envelope, Golden Contract Versioning, and Assessment Field Governance`
- **Scope**:
  1. Mandates the quad-component provenance envelope (`engine_version`, `git_commit_sha`, `contract_version`, `input_state_fingerprint`).
  2. Codifies the Canonical Final Input State Hashing protocol for Monte Carlo runs.
  3. Formally establishes the two-tier field governance separating pure financial constraints (`annual_cyber_budget`) from operational scale metrics on [`Assessment`](file:///home/oluleke/aeg8-portal/backend/app/assessment_models.py#L37-L79).
  4. Ratifies the additive migration `0012_simulation_provenance.py` and legacy non-invalidation policy.

---

## 13. Parallelisation Opportunities

```
Track 1: Interface & Deliverables (Frontend Lead)
  67C: Brand Hygiene & Navigation Subnav (0.5 day)
         ↓
  67A: Profile & Budget UI Drawer (1.0 day)
         ↓
  67B: Executive Board Report Page & Print CSS (1.5 days)

Track 2: Governance & Infrastructure (Backend Lead)
  67D: Runtime Protection Provider Abstraction (1.0 day)
         ↓
  67E: ADR-022 & Provenance Migration 0012 (1.0 day)
         ↓
  67B: Authoritative Export Endpoint (CSV/JSON streaming) (0.5 day)
```

---

## 14. Recommended Implementation Sequence

1. **Step 1: Slice 67C (Brand Hygiene & Navigation Subnav)**
   - Immediate visual elevation to `Quantivis`.
   - Clear Dashboard Milestone 1 banner.
   - Establishes container layout for subsequent pages.
2. **Step 2: Slice 67D (Runtime Protection Abstraction)**
   - Implement `SimulationLockProvider` and `RateLimiterProvider`.
   - Protect `/simulate` and `/investment-analysis` endpoints against concurrency and spam.
3. **Step 3: Slice 67A (Assessment Profile & Cyber Budget)**
   - Add `PATCH /api/assessments/{id}` and two-tier field governance.
   - Add frontend profile and budget form.
4. **Step 4: Slice 67E (Analytical Provenance & ADR-022)**
   - Execute thin additive migration `0012_simulation_provenance.py`.
   - Implement canonical final input state hashing and persistence stamping.
   - Draft and commit `ADR-022`.
5. **Step 5: Slice 67B (Executive Report / Board Artifact)**
   - Build `/assessments/:id/executive-summary` print-first view.
   - Implement `GET /api/assessments/{id}/export` CSV/JSON streaming.

---

## 15. Definition of Done for Each Slice

### Slice 67A (Profile & Cyber Budget)
- [ ] `PATCH /api/assessments/{id}` allows authorized updates to budget and profile.
- [ ] `annual_cyber_budget` updates do not reset calibration or review gate status.
- [ ] Post-approval updates to operational scale fields record structured audit entries.
- [ ] Budget changes immediately reflect in the Investment Analysis headroom calculation.

### Slice 67B (Executive Report / Board Artifact)
- [ ] `/assessments/:id/executive-summary` renders clean board presentation mode.
- [ ] `window.print()` outputs vector-clean A4 landscape PDF with navigation elements stripped.
- [ ] `GET /api/assessments/{id}/export?format=csv` downloads valid multi-table CSV matching authoritative numbers.

### Slice 67C (Navigation & Brand Hygiene)
- [ ] Zero instances of legacy brand `AEG-8` in customer-facing UI.
- [ ] `AssessmentSubNav` enables seamless navigation across all assessment sub-views.
- [ ] Dashboard Milestone 1 card replaced with active workspace overview.

### Slice 67D (Runtime Protection)
- [ ] `SimulationLockProvider` and `RateLimiterProvider` interfaces active.
- [ ] Concurrent simulation requests on same assessment return HTTP 409 Conflict.
- [ ] Request rate exceeding 5/min returns HTTP 429 with `Retry-After`.
- [ ] Lock TTL guarantees recovery from simulated worker crash.

### Slice 67E (Analytical Provenance & ADR-022)
- [ ] Migration `0012_simulation_provenance.py` applied cleanly.
- [ ] Canonical final input state hashing produces deterministic 64-char SHA-256 fingerprint.
- [ ] All new simulation runs persist complete provenance envelope.
- [ ] Historical runs without provenance remain valid and queryable.
- [ ] ADR-022 committed in `docs/adr/`.

---

## 16. Risks and Trade-offs

| Decision / Trade-off | Chosen Approach | Rejected Alternative | Strategic Rationale |
| :--- | :--- | :--- | :--- |
| **Provenance Input Hashing** | Hash canonical final analytical state fed to `run_simulation()` | Hash raw questionnaire control answers | Hashing raw questionnaire misses manual review gate edits, cascade rules, correlations, baselines, and FX parameters. |
| **Provenance Schema** | Thin additive migration `0012` (3 nullable columns) | Overload `engine_version` string | A 64-char hash physically cannot fit in `VARCHAR(50)`; overloading strings creates debt and parsing fragility. |
| **Runtime Concurrency** | Abstract interface + thread-safe in-memory provider | Heavy Redis / Celery cluster | Keeps current deployment lightweight without external daemon dependencies; enables zero-code distributed swap later. |
| **Field Edit Governance** | Two-tier model (Budget free; scale fields audited post-approval) | Lock all fields OR unlock all fields | Unlocking scale fields breaks auditability; locking budget creates frustrating administrative friction. |

---

## 17. Architecture Readiness Status

### **IMPLEMENTATION READY**

The architecture reconciliation is complete:
1. **Analytical Provenance**: Solved via canonical serialization of the final engine input payload and thin additive migration `0012`.
2. **Runtime Protection**: Solved via provider protocol abstraction with resilient in-memory implementation and clean future distributed migration path.
3. **Field Edit Governance**: Solved via rigorous two-tier domain separation preserving both Review Gate audit integrity and financial planning flexibility.

All invariants from ADR-001 through ADR-021, the Reference Model v1 Golden Contract, and mathematical boundaries are preserved. Ready to proceed with implementation planning and ticket generation upon user authorization.
