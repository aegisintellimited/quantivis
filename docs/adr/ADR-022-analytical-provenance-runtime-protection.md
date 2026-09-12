# ADR-022

## Title
Analytical Provenance, Engine Versioning, and Runtime Simulation Protection (QUAN-70 & QUAN-71)

## Status
APPROVED / IMPLEMENTED

## Date
2026-09-12

## Context
As Quantivis transitions to production workloads and commercial MVP deployment, the platform faces two critical production operational and governance requirements:

1. **Analytical Provenance & Cryptographic Auditability (QUAN-71)**:
   - Financial risk quantification results must be verifiable, auditable, and traceable to exact analytical execution states.
   - Without explicit provenance metadata, results cannot definitively establish:
     - The exact underlying parameter state (calibrated scenarios, correlation matrix, cascade dependencies, Knowledge Base benchmarks, simulation configuration);
     - The analytical engine version that performed the computation;
     - The exact deployed codebase commit (Git SHA) that ran the container;
     - The contract interface version governing input/output representations.
   - Provenance tracking must guarantee backward compatibility for historical runs, maintain strict separation between transient What-If simulations and persisted runs, and provide deterministic canonicalization without making mathematically unsound claims (such as claiming SHA-256 is injective over unbounded input spaces).

2. **Runtime Protection, Rate Limiting & Mutex Locking (QUAN-70)**:
   - Monte Carlo simulations consume non-trivial CPU and memory resources (~10,000 trials across multiple correlated scenarios).
   - Without concurrency control, multiple overlapping requests against the same assessment can trigger race conditions, memory pressure, or duplicate database records.
   - Without multi-dimensional rate limiting, excessive requests from a single tenant or user could starve application resources.
   - Rate limiting across dual dimensions (User and Organisation) must be strictly atomic: evaluating one dimension cannot consume quota if a subsequent dimension rejects the request.
   - In-memory key tracking must be memory-bounded against synthetic key floods.
   - Interactive What-If simulation (`/investment-analysis`) must be independently rate-limited without being blocked by persistent assessment mutex locks.

## Decision

Quantivis implements a unified, layered architecture for **Analytical Provenance** (QUAN-71) and **Runtime Protection** (QUAN-70).

---

### 1. Analytical Provenance & Input Fingerprinting (QUAN-71)

#### A. Epistemic & Mathematical Boundaries
- **Canonical Serialization Injectivity**:
  The canonical serialization $S: \mathcal{D}_{\text{input}} \to \mathcal{B}^*$ is deterministic and injective over the supported analytical input representation.
- **Computational Collision Resistance**:
  SHA-256 provides a computationally collision-resistant fingerprint $\mathcal{H}(S(x))$ of that canonical representation. No mathematical claim of global injectivity or collision-freeness is asserted for SHA-256.
- **Float Sensitivity & Round-Trip Representation**:
  Any representable change to an analytically material float resulting in a distinct binary64 value produces distinct canonical bytes and therefore a distinct fingerprint.
  - Non-finite floats (`NaN`, `+Infinity`, `-Infinity`) are strictly rejected with HTTP 422 / `ValueError`.
  - Signed zero (`-0.0` and `+0.0`) intentionally normalizes to `0.0`.
  - Python 3.12 shortest round-trip float serialization preserves exact binary64 values.
- **Reproducibility Disclaimer**:
  The input state fingerprint guarantees exact input, parameter, and configuration parity. Cross-platform hardware variations in floating-point math (e.g. x86_64 vs ARM64 FMA or compiler SIMD flags) are outside the cryptographic scope of input hashing.

#### B. Canonical JSON v1 Structure
`build_canonical_analytical_state()` structures the analytical payload prior to execution:
- **Simulation Configuration**: `trials` (10,000), `seed` (42), `correlated` (True), `fx_min`, `fx_ml`, `fx_max`, `base_fx`.
- **Baseline State**: Scenarios sorted lexicographically by `code`, cascade rules sorted by `(trigger_code, affected_code)`, correlation matrix permuted to match canonical scenario order.
- **Calibrated State**: Calibrated scenarios, cascades, and aligned correlation matrix.
- **Execution Order**: Strictly enforces `CANONICALIZE -> HASH -> EXECUTE -> PERSIST`.

#### C. Versioning & Persistence
- **Authoritative Engine Version**: Exposed as `__version__ = "0.1.0"` directly in `backend/quantivis_core/__init__.py`.
- **Production Git Commit SHA**: Injected at Docker build time via `ARG GIT_COMMIT_SHA` / `ENV GIT_COMMIT_SHA`. Defaulted to `"unknown"` only in local development. Container smoke tests verify that production images record the deployed 40-character commit SHA.
- **Contract Version**: Locked to `"1.0.0"`.
- **Alembic Migration 0012**: Adds nullable columns `input_state_fingerprint` (String 64), `git_commit_sha` (String 40), and `contract_version` (String 32) to `simulation_runs`. Existing `engine_version` column is populated alongside these fields.
- **Historical Compatibility**: Historical `SimulationRun` records retain `NULL` in all provenance fields and load seamlessly.
- **Transient What-If Epistemic Boundary**: `POST /investment-analysis` remains purely in-memory and transient; no `SimulationRun` row is inserted.

#### D. Engine SemVer Governance & Golden Regression Gate
- **PATCH (0.1.x)**: Internal refactoring, performance improvements, or dependency updates with strictly zero change to established numerical outputs under seed 42.
- **MINOR (0.x.0)**: Backwards-compatible analytical capability additions or model extensions.
- **MAJOR (x.0.0)**: Breaking changes to analytical contracts, mathematical semantics, or core simulation paradigms.
- **Standing Gate Invariant**: Any change that alters existing numerical results must trigger an explicit analytical regression review and formal re-anchoring of the Golden Regression Contracts (ADR-020, ADR-021), regardless of whether the bump is Patch, Minor, or Major.

---

### 2. Runtime Simulation Protection & Concurrency Control (QUAN-70)

#### A. Provider Lifecycle
- `SimulationLockProvider` and `RateLimiterProvider` are implemented as **process-wide singletons** (`InMemorySimulationLockProvider`, `InMemoryRateLimiterProvider`).
- Fast, thread-safe access is provided via FastAPI dependency injection (`Depends(get_simulation_lock_provider)`, `Depends(get_rate_limiter_provider)`), ensuring state is shared across all incoming requests in the process.

#### B. Ownership-Safe Simulation Lock
- **Monotonic TTL**: Locks auto-expire after 60 seconds using `time.monotonic()` to prevent leaks during unexpected worker aborts.
- **Ownership Safety**: `acquire_lock(assessment_id)` returns a unique UUIDv4 token.
- **Stale Owner Rejection**: If Lock 1 expires and Lock 2 is acquired by a new caller, a delayed release attempt with Token 1 fails and leaves Lock 2 held.
- **Concurrency Rejection**: Returns HTTP 409 Conflict with informative retry guidance if a simulation is already running for the target assessment.

#### C. Atomic Dual-Dimension Rate Limiting
- **Quota Dimensions**:
  - Persistent Simulation (`/simulate`): 5 requests/min per user, 15 requests/min per organisation.
  - What-If Simulation (`/investment-analysis`): 30 requests/min per user, 60 requests/min per organisation.
- **Atomic Two-Phase Quota Consumption**:
  $$\text{Evaluate All} \longrightarrow \text{Commit All OR Commit None}$$
  If the Organisation quota rejects a request, the User's quota is strictly unconsumed.
- **Sliding-Window Log**: Tracks monotonic timestamps in `collections.deque` per key.
- **Memory Boundedness & Cleanup**:
  - Opportunistic sweeping samples $K=8$ keys per call to delete empty/expired buckets.
  - Hard active-key ceiling of 10,000 keys with **fail-closed admission**: if total keys reach 10,000 and cannot be pruned, incoming requests with new keys are rejected (`allowed=False, retry_after=60`) to protect against memory exhaustion.
- **What-If Independence**: What-If endpoints enforce independent 30/60 rate limits but **do not acquire** the persistent assessment simulation lock, ensuring transient exploration is not blocked by running simulations.
- **Standard HTTP Semantics**: Exceeded limits return HTTP 429 Too Many Requests with integer `Retry-After: <seconds>` headers.

#### D. Emergency Observable Bypass
- In the event of unforeseen operational issues, runtime protection can be bypassed via environment flags without modifying route code:
  - `RATE_LIMITING_ENABLED=false`
  - `SIMULATION_LOCK_ENABLED=false`
- Any bypass emits an audited, structured log warning: `[RUNTIME_PROTECTION_BYPASS]`.

---

## Consequences

### Positive
1. **Mathematical Auditability**: Every simulation run persisted to PostgreSQL is bound to its exact input parameters via an SHA-256 fingerprint, engine version, git commit SHA, and contract version.
2. **Deterministic Reproducibility**: Re-running with identical inputs under seed 42 produces identical analytical outcomes with identical fingerprints.
3. **Robust Concurrency Control**: Double-click runs, automated retries, or concurrent analyst submissions against the same assessment are serialized cleanly with HTTP 409.
4. **Denial-of-Service Defense**: Dual-dimension atomic rate limiting with a 10,000-key ceiling guarantees bounded memory and fair resource sharing without requiring external Redis infrastructure.
5. **Epistemic Cleanliness**: What-If remains transient and fast; actual investment and persistent simulation tables remain uncontaminated.
6. **Reversible Schema**: Migration 0012 is additive and cleanly reversible without data loss.

### Neutral / Trade-offs
1. **Single-Worker In-Memory Scope**: In-memory locks and rate limits are process-local. If the application scales to multiple Uvicorn workers or hosts in the future, the abstract provider interfaces (`SimulationLockProvider`, `RateLimiterProvider`) will be backed by a distributed store (e.g. Redis) without altering route contracts.
2. **Computational Overhead**: Canonicalization and hashing adds ~1ms to simulation setup, which is negligible compared to the ~200ms Monte Carlo execution time.
