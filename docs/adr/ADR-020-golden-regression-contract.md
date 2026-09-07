# ADR-020

## Title
Golden Regression Contract and Numerical Invariants

## Status
APPROVED / IMPLEMENTED

## Date
2026-09-07

## Context
Quantivis establishes deterministic risk simulation (QUAN-53, ADR-014, ADR-015), macroeconomic FX assumptions (ADR-016), an executive financial valuation bridge (QUAN-55, ADR-018), and Leave-One-Out marginal control attribution (QUAN-56, ADR-019). Under QUAN-57A, the canonical Golden Scenario inputs, tenant profile (Gateway Bank Plc), and deterministic bootstrap seed script were published and verified on remote master (`a4ada6c5c2527400a495f308dd7dbe6e8b8131c6`).

Without an authoritative, automated, and permanent numerical regression contract, the platform remains vulnerable to silent model drift:
1. Accidental alterations to the Monte Carlo loop, PERT draws, scenario ordering, or cascade execution;
2. Unintended changes to calibration rules, multiplier formulas, or FAIR parameter adjustments;
3. Silent drift in financial run-rate calculations, investment amortisation, or currency isolation;
4. Distortions in Leave-One-Out counterfactual simulations, relative contribution shares, or the unallocated interaction residual;
5. Fragile test suites that either assert inappropriate bit-exact equality across differing microarchitectures or assert bounds so loose that meaningful model regressions go undetected.

QUAN-57B establishes the permanent, formal Golden Regression Contract and numerical invariants that act as an immutable measuring stick for Quantivis.

## Decision
Quantivis adopts a formal, multi-layered **Golden Regression Contract** anchored by the canonical Gateway Bank Plc Golden Scenario fixture (`backend/tests/fixtures/golden_scenario/golden_scenario_v1.json`) and verified by an automated regression suite (`backend/tests/test_golden_scenario_regression.py`).

### 1. Epistemic & Architectural Boundary: Production Generates, Contract Judges
The Golden Scenario is an independent test/reference standard, **NOT a source of production business logic**:
- **Production code NEVER reads or imports `expected_outputs`**: Production services (`simulation_engine.py`, `programme_value.py`, `control_contribution.py`) dynamically compute all figures from underlying database state.
- **No Golden Defaults or Fallbacks**: Golden values must never be used as application fallbacks, default dashboard numbers, or customer-facing assumptions.
- **Unidirectional Validation**:
  $$\text{Production Pipeline} \longrightarrow \text{Actual Computed Outputs} \longleftrightarrow \text{Golden Contract Assertions}$$

### 2. Layered Contract Architecture
The Golden Regression Contract is structured into four distinct analytical layers:

1. **Structural & Discrete Invariants (Exact)**:
   - String codes, booleans, counts, statuses, and categories.
   - Pinned Knowledge Base version: `v1.0`.
   - Simulation parameters: `trials=10000`, `seed=42`, `correlated=true`.
   - Scenario count (8), control count (10), investment lines (9), user personas (3).
   - Control statuses: positive (8 controls), negative (1 control: `offline_immutable_backups`), unimplemented (1 control: `mdr`).

2. **Authoritative Toleranced Numerical Contract (`rel=1e-5`)**:
   - Primary Monte Carlo simulation outputs: baseline and residual EAL mean, median, P95, P99, and risk reduction deltas ($\Delta\text{EAL}$, $\Delta\text{P95}$, $\Delta\text{P99}$).
   - Per-scenario baseline and residual loss means.
   - Leave-One-Out marginal risk impacts ($M_{\text{raw}}$, $M_{\text{eligible}}$), relative contribution shares ($S_i$), domain shares ($S_D$), and interaction metrics ($I_{\text{prog}}$, $S_I$).
   - A relative tolerance of $10^{-5}$ (0.001%) accommodates minor floating-point accumulation ordering differences across diverse CPU vector architectures (AVX2, AVX-512, ARM NEON) while strictly rejecting any meaningful model drift.

3. **Mathematical & Accounting Identities (`rel=1e-6` / Machine Epsilon)**:
   - Risk reduction definition: $\Delta\text{EAL} = \text{Baseline EAL} - \text{Residual EAL}$.
   - Tail reduction definitions: $\Delta\text{P95} = \text{Baseline P95} - \text{Residual P95}$, $\Delta\text{P99} = \text{Baseline P99} - \text{Residual P99}$.
   - Investment scoping: $\text{Annualised Actual Investment} = \text{Actual OPEX} + \text{Actual CAPEX}$.
   - Reference cost exclusion: Reference costs are excluded from the actual investment denominator and reported in native currency.
   - Currency isolation: Foreign expenditures (`USD`) are isolated and never blended or converted into `NGN`.
   - Financial valuation: $\text{Modelled Net Programme Value} = \Delta\text{EAL} - \text{Annualised Actual Investment}$, $\text{Cost Effectiveness} = \Delta\text{EAL} / \text{Annualised Actual Investment}$.
   - Control allocation identity: $\Delta\text{EAL} \equiv \sum M_{\text{eligible}} + I_{\text{prog}}$.
   - Normalisation: $\sum S_i \equiv 1.0$ (100.0%) and $\sum S_D \equiv 1.0$ (100.0%).
   - Negative marginal preservation: $M_{\text{raw}} < 0 \implies M_{\text{eligible}} = 0$, $S_i = 0$, `marginal_status = "negative"`.
   - Sub-additivity on Golden Model: $\sum M_{\text{eligible}} < \Delta\text{EAL} \implies I_{\text{prog}} > 0$.

4. **Reproducibility Protocol (Deterministic / Bit-for-Bit on Fixed Path)**:
   - Sequential execution of the exact Golden Scenario pipeline on the same runtime environment produces bit-for-bit identical floats.

### 3. Preservation of the QUAN-53 CRN Boundary
In accordance with ADR-014, ADR-018, ADR-019, and the QUAN-53 architectural baseline:
- Paired simulation execution utilizes Common Random Numbers (CRN) anchored by `seed=42` and `correlated=true` at the systemic simulation run boundary.
- Quantivis does **NOT** claim strict micro-level random-stream equivalence across different calibration branches or across Leave-One-Out counterfactual branches. Because dynamic Poisson event arrivals consume variable counts of random variates per trial, counterfactual branches naturally diverge at the micro-stream level.
- The Golden Regression Contract verifies the stability of the aggregate output distributions and identities, without asserting or requiring micro-stream isolation across LOO deletions.

### 4. Contract Versioning and Provenance Separation
The fixture maintains an absolute separation between `contract` and `provenance`:
- `contract.contract_version`: Independent semantic version (e.g. `"1.0"`) tracking changes to the regression contract, separate from application version and Knowledge Base version (`"v1.0"`).
- `contract.expected_outputs`: Houses full-precision numerical regression targets.
- `provenance`: Houses execution metadata (`generated_at`, `generating_git_commit`, `generator_module`, `validation_context`).
- The test suite asserts against `contract.expected_outputs`; `provenance` is strictly informational and non-normative.

### 5. Intentional Model-Change Governance
The Golden Regression Suite must fail loudly when a protected contract changes unexpectedly. It must never auto-regenerate expected outputs.
Any intentional model change must follow this strict governance procedure:
1. **Architectural Justification**: An approved ADR or RFC documenting why the underlying mathematical or simulation model must change;
2. **Explicit Human Approval**: Written approval from Oluleke (Lead Architect / CISO);
3. **Controlled Regeneration**: Execution of the canonical seed script against the approved commit;
4. **Contract Version Bump**: Incrementing `contract.contract_version` (e.g. `1.1` or `2.0`) and updating `provenance.generating_git_commit`;
5. **Dual Review & Verification**: Verifying the new expected outputs against independent mathematical expectations before committing.

### 6. Test Database Isolation (ADR-017)
All Golden Regression tests execute exclusively against **`aeg8_test`** using outer-transaction savepoints that cleanly roll back all writes at test teardown. The primary development/demo database (`aeg8`) is completely protected from regression test mutations.

## Authoritative Golden Scenario Baseline (v1.0)
The canonical Golden Scenario (Gateway Bank Plc, KB v1.0, 10,000 trials, seed 42, correlated=True) establishes:

| Metric Category | Metric Name | Authoritative Value |
| :--- | :--- | :--- |
| **Simulation Baseline** | Baseline EAL Mean | ₦135,609,334,969.17 |
| | Baseline Median | ₦114,142,050,209.09 |
| | Baseline P95 | ₦352,902,389,635.39 |
| | Baseline P99 | ₦494,263,338,043.64 |
| **Simulation Residual** | Residual EAL Mean | ₦10,433,816,660.21 |
| | Residual Median | ₦157,292,454.80 |
| | Residual P95 | ₦80,824,080,874.04 |
| | Residual P99 | ₦140,357,044,987.88 |
| **Risk Reduction** | $\Delta\text{EAL}$ | ₦125,175,518,308.96 |
| | $\Delta\text{P95}$ | ₦272,078,308,761.35 |
| | $\Delta\text{P99}$ | ₦353,906,293,055.76 |
| **Programme Value** | Annualised Actual OPEX | ₦600,410,958.9041096 |
| | Annualised Actual CAPEX | ₦150,000,000.00 |
| | Total Annualised Actual Investment | ₦750,410,958.9041096 |
| | Modelled Net Programme Value | ₦124,425,107,350.0575 |
| | Cost Effectiveness | 166.8092887286272 |
| **Control Contribution** | Sum of Eligible Marginals | ₦13,435,959,276.233383 (10.73%) |
| | Unallocated Interaction Effect ($I_{\text{prog}}$) | ₦111,739,559,032.72823 (89.27%) |
| | Allocation Identity | $\Delta\text{EAL} \equiv \sum M_{\text{eligible}} + I_{\text{prog}}$ |

## Consequences
- Quantivis possesses an automated, durable, multi-layered regression safety net guarding all simulation, calibration, financial, and attribution math.
- Regression tests execute in ~15s against `aeg8_test` without database pollution.
- Accidental regressions in core math fail tests immediately.
- Production code remains completely decoupled from test data; zero schema migrations introduced (Alembic remains 0011).

## Dependencies & Lineage
This decision builds upon and unifies:
- **ADR-014**: *Risk Models Reference Model v1 Baselines*
- **ADR-015**: *Residual Exposure Fraction Terminology & Calibration*
- **ADR-016**: *Global FX Assumptions on KnowledgeBaseVersion*
- **ADR-017**: *Test Database Isolation Strategy (`aeg8_test`)*
- **ADR-018**: *Programme Value: Executive Financial Value of Cybersecurity*
- **ADR-019**: *Control Contribution and Relative Contribution (Leave-One-Out)*
