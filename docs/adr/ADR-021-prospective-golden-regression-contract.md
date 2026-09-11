# ADR-021

## Title
Prospective Golden Regression Contract and Invariants

## Status
APPROVED / IMPLEMENTED

## Date
2026-09-11

## Context
Following the completion of the prospective investment analysis lifecycle across QUAN-62 (Prospective Risk Engine), QUAN-63 (Prospective Cost Engine), QUAN-64 (Prospective Decision Synthesis & Headroom), and QUAN-65 (Prospective Interactive Presentation), the platform requires a permanent, deterministic regression contract to protect the end-to-end pipeline:

$$\text{Approved Assessment} \longrightarrow \text{Proposed Control Improvement} \longrightarrow \text{Prospective State} \longrightarrow \text{Monte Carlo} \longrightarrow \Delta\text{EAL} \longrightarrow \text{Prospective Cost} \longrightarrow \text{Modelled Net Benefit} \longrightarrow \text{Cost Effectiveness} \longrightarrow \text{Budget Headroom / Surplus / Deficit}$$

Without a formal, automated regression contract, the prospective analysis chain remains vulnerable to silent mathematical and epistemic drift:
1. Accidental alteration of the prospective control adjustment mapping or scenario multiplier computation;
2. Algorithmic regressions where multi-control packages are decomposed into sums of individual control deltas rather than simulated as a single unified prospective state;
3. Silent substitution of zero cost for unconfigured candidate costs in decision metrics;
4. Distortions or artificial clamping of negative Net Benefit or budget deficits;
5. Silent foreign currency conversion violating symmetrical currency isolation;
6. Accidental persistence or side-effects mutating approved assessments, actual security investments, or simulation run tables during transient What-If analysis;
7. Conflation of retrospective golden scenario expectations with prospective What-If proposals.

QUAN-66 establishes the formal **Prospective Golden Regression Contract** and invariants as an immutable measuring stick for the prospective investment domain.

## Decision
Quantivis adopts a formal, multi-layered **Prospective Golden Regression Contract** anchored by the canonical Gateway Bank Plc prospective fixture (`backend/tests/fixtures/golden_scenario/prospective_golden_v1.json`) and verified by an automated regression suite (`backend/tests/test_prospective_golden_regression.py`).

### 1. Epistemic & Architectural Boundary: Production Generates, Contract Judges
- **Production Code NEVER Reads Expected Outputs**: Production services (`prospective_risk.py`, `prospective_cost.py`, `investment_analysis.py`) compute all outputs dynamically from assessment state, KB benchmarks, and proposal inputs.
- **Fixture Independence**: The prospective golden fixture (`prospective_golden_v1.json`) is stored independently of the retrospective fixture (`golden_scenario_v1.json`). Existing retrospective contracts remain untouched.
- **Frozen Outputs**: Expected outputs are generated once from master commit `b8a3c8426ff840712b16aee1e791f83f567c7d6a` via `backend/scripts/generate_prospective_golden_contract.py` and frozen into git. Test runs never dynamically overwrite or regenerate expected values.
- **Zero Schema Migrations**: All regression assets exist purely in test and script domains. The database schema remains strictly at Alembic head `0011 (head)`.

### 2. Layered Contract Architecture
The regression contract is structured into six rigorous verification layers:

#### Layer 1: Fixture Schema, Versioning, and Provenance Isolation
- Validates the top-level structure of `prospective_golden_v1.json` separating `contract` from `provenance`.
- Asserts `contract_version == "1.0"`, `schema_version == "1.0"`, `knowledge_base_version == "v1.0"`.
- Validates canonical simulation parameters: `trials=10000`, `seed=42`, `correlated=true`.
- Asserts provenance completeness: `generating_git_commit == "b8a3c8426ff840712b16aee1e791f83f567c7d6a"`, `generator_module`, and `validation_context`.

#### Layer 2: Live Pipeline Execution
- Executes the full production prospective pipeline against `aeg8_test` without mocking.
- Uses outer-transaction savepoints (ADR-017) ensuring complete database rollback at teardown.

#### Layer 3: Authoritative Toleranced Numerical Contract
Asserts against frozen expected outputs across three canonical screening cases:
- **Case A (Single-Control Decision Ready)**: `pam` (intermediate $\to$ advanced) with complete candidate costs (CAPEX ₦5,000,000 amortised over 1 year, OPEX ₦2,000,000) in `DECISION_STRICT` mode. Asserts `decision_ready=True`, $\Delta\text{EAL}$, Net Benefit, Cost Effectiveness, Breakeven, Headroom, Surplus/Deficit, and all 8 scenario deltas within `rel=1e-5`.
- **Case B (Multi-Control Portfolio)**: `pam` (advanced) + `waf` (intermediate) evaluated as ONE unified state. Asserts `decision_ready=True`, portfolio risk reduction, combined annualised cost (₦11,500,000), Net Benefit, and scenario breakdowns within `rel=1e-5`.
- **Case C (Diagnostic / Incomplete Cost)**: `pam` (advanced) without candidate costs in `DIAGNOSTIC` mode. Asserts `decision_ready=False`, structured missing cost diagnostic, `modelled_net_benefit=None`, `cost_effectiveness=None`, `prospective_budget_surplus_deficit=None`, while preserving risk-derived breakeven and committed spend headroom.

#### Layer 4: Mathematical Identities & Invariant Contracts
Verified independently of specific expected constants:
1. **Risk Reduction Identity**:
   $$\Delta\text{EAL} = \text{EAL}_{\text{current}} - \text{EAL}_{\text{prospective}}$$
2. **Scenario Additivity Identity**:
   $$\Delta\text{EAL}_{\text{total}} = \sum_{s=1}^{8} \Delta\text{EAL}_s$$
3. **Candidate Cost Annualisation Identity**:
   $$\text{Annualised Cost} = \frac{\text{CAPEX}}{\text{amortisation\_years}} + \text{OPEX}$$
4. **Modelled Net Benefit Identity**:
   $$\text{NetBenefit} = \Delta\text{EAL} - \text{Prospective Annualised Cost}$$
5. **Cost Effectiveness Identity**:
   $$\text{CostEffectiveness} = \frac{\Delta\text{EAL}}{\text{Prospective Annualised Cost}}$$
6. **Breakeven Expenditure Identity**:
   $$\text{Breakeven} = \Delta\text{EAL}$$
7. **Split Budget Invariants (Case E1 vs Case E2)**:
   - **Case E1 (Configured Budget)**:
     $$\text{Remaining Headroom} = \text{Annual Cyber Budget} - \text{Committed Spend}$$
     $$\text{Prospective Surplus/Deficit} = \text{Remaining Headroom} - \text{Prospective Cost}$$
   - **Case E2 (Null Budget)**: Assessment where `annual_cyber_budget = None` produces `remaining_budget_headroom = None` and `prospective_budget_surplus_deficit = None`, while `breakeven_expenditure = Decimal(str(\Delta EAL))` remains fully populated (breakeven is risk-derived and unaffected by budget presence).
8. **Foreign Currency Isolation (Case F)**: Foreign candidate costs (e.g. $50,000 USD) are strictly isolated in `isolated_foreign_costs` without FX blending into primary reporting currency (`NGN`).

#### Layer 5: Portfolio Semantics & Behavioural Invariants
1. **Algorithmic Invariant**: Portfolio $\Delta\text{EAL}(P)$ MUST be computed from strictly ONE Monte Carlo simulation on the combined prospective state $\{ \text{pam}: \text{advanced}, \text{waf}: \text{intermediate} \}$, never by summing single-control deltas.
2. **Fixture Interaction Invariant (Gateway Bank)**:
   $$\Delta\text{EAL}(P) \ne \Delta\text{EAL}(\text{pam}) + \Delta\text{EAL}(\text{waf})$$
   ($₦2,556,248,628.80 \ne ₦1,858,569,158.69 + ₦3,470,331,198.55 = ₦5,328,900,357.24$) due to sub-linear risk reduction across shared risk scenarios.
3. **Portfolio Net Benefit Invariant**:
   $$\text{NetBenefit}(P) = \Delta\text{EAL}(P) - \text{TotalCost}(P) \ne \sum \text{NetBenefit}(C_i)$$
4. **Negative Net Benefit Preservation (Case D)**: Deliberate excessive investment (₦500,000,000,000 CAPEX) asserts that negative Net Benefit, negative surplus (deficit), and sub-unitary Cost Effectiveness ($< 1.0$) are preserved without clamping to zero or None.
5. **Zero Cost Substitution Prohibition**: Candidate controls lacking costs must NEVER substitute ₦0 into financial synthesis metrics.

#### Layer 6: Accounting Isolation & Deterministic Repeatability
1. **Zero-Persistence / What-If Isolation**: Executing prospective analysis runs in-memory without mutating row counts on `SecurityInvestment`, `SimulationRun`, `SimulationScenarioResult`, `ControlRoiResult`, `AssessmentControlResponse`, `Assessment`, `KnowledgeBaseVersion`, or `Control`. Assessment status remains `approved` and `updated_at` remains unchanged.
2. **Deterministic Repeatability (Case H)**: Consecutive executions with identical inputs, seed (42), trials (10,000), and correlated=True on the identical environment produce bit-for-bit identical floats, Decimals, and scenario deltas.

### 3. Preservation of QUAN-53 CRN Boundary
Systemic reproducibility is enforced at the simulation level via fixed seed (`seed=42`, `trials=10000`, `correlated=True`). As established in ADR-014 and ADR-020, micro-level stream equivalence across divergent Poisson arrival sequences is not claimed or required.

### 4. Authoritative Canonical Baseline Targets (v1.0)
The canonical Gateway Bank Plc assessment (KB v1.0, 10,000 trials, seed 42, correlated=True) establishes:

| Metric | Case A (pam) | Case B (pam + waf) | Case C (pam diagnostic) |
| :--- | :--- | :--- | :--- |
| **Current Residual EAL** | ₦10,433,816,660.21 | ₦10,433,816,660.21 | ₦10,433,816,660.21 |
| **Prospective Future EAL** | ₦8,575,247,501.51 | ₦7,877,568,031.41 | ₦8,575,247,501.51 |
| **$\Delta$EAL Mean** | ₦1,858,569,158.69 | ₦2,556,248,628.80 | ₦1,858,569,158.69 |
| **$\Delta$P95** | ₦4,060,021,923.32 | ₦8,080,739,180.22 | ₦4,060,021,923.32 |
| **$\Delta$P99** | ₦5,841,055,006.69 | ₦5,376,049,832.98 | ₦5,841,055,006.69 |
| **Prospective CAPEX** | ₦5,000,000.00 | ₦8,000,000.00 | ₦0.00 |
| **Prospective OPEX** | ₦2,000,000.00 | ₦3,500,000.00 | ₦0.00 |
| **Prospective Annual Cost**| ₦7,000,000.00 | ₦11,500,000.00 | ₦0.00 |
| **Modelled Net Benefit** | ₦1,851,569,158.69 | ₦2,544,748,628.80 | None |
| **Cost Effectiveness** | 265.51x | 222.28x | None |
| **Breakeven Expenditure**| ₦1,858,569,158.69 | ₦2,556,248,628.80 | ₦1,858,569,158.69 |
| **Annual Cyber Budget** | ₦1,200,000,000.00 | ₦1,200,000,000.00 | ₦1,200,000,000.00 |
| **Committed Actual Spend**| ₦750,410,958.90 | ₦750,410,958.90 | ₦750,410,958.90 |
| **Remaining Headroom** | ₦449,589,041.10 | ₦449,589,041.10 | ₦449,589,041.10 |
| **Surplus / Deficit** | ₦442,589,041.10 | ₦438,089,041.10 | None |
| **Decision Ready** | True | True | False (1 diagnostic) |

## Consequences
### Positive
- Locks the complete prospective pipeline (QUAN-62 $\to$ QUAN-63 $\to$ QUAN-64 $\to$ QUAN-65) against silent regressions.
- Enforces strict portfolio unified state simulation, preventing fallbacks to naive additive delta summation.
- Guarantees epistemic honesty: missing candidate costs never silently synthesize decision metrics with zero denominators.
- Guarantees zero side-effects during What-If evaluations, protecting live assessment and investment records.
- Protects split budget semantics for configured vs unconfigured budget organizations.

### Negative / Trade-offs
- Future intentional changes to prospective risk calibration or cost annualisation require explicit governance procedures, human approval, and an updated golden contract.
