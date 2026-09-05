# ADR-018

## Title
Programme Value: Modelled Financial Value of Cybersecurity as a Programme

## Context
Quantivis measures the financial value of cybersecurity as a programme. Following the completion and verification of QUAN-53 (Baseline Simulation & Financial Risk Reduction) and QUAN-54 (Security Investment Ledger), the platform possesses:
1. Modelled inherent baseline exposure versus calibrated residual exposure ($\text{Baseline EAL}$, $\text{Residual EAL}$, $\Delta\text{EAL}$, $\Delta\text{P95}$, $\Delta\text{P99}$) generated via paired Monte Carlo simulation; and
2. Assessment-scoped cybersecurity expenditure ledger entries (`security_investments`) with structural validation, temporal bounds, amortisation parameters, and spend classification (organisation-recorded actual expenditure versus reference benchmark costs).

The core CISO and Board narrative requires connecting these two operational capabilities:
> *"Our modelled inherent exposure was X. Our current security programme leaves us with residual exposure of Y. The difference represents an Estimated Financial Risk Reduction of Z. Against our actual annualised security investment of A, the Modelled Net Programme Value is B."*

The purpose of this decision is to establish the permanent architectural specification for bridging QUAN-53 and QUAN-54 into an authoritative, auditable, and mathematically coherent financial valuation capability.

## Decision
Quantivis establishes a dedicated, read-time analytical domain—**Programme Value** (`backend/app/programme_value.py`)—that dynamically composes authoritative simulation results from QUAN-53 with organisation-recorded investment records from QUAN-54 into an executive financial comparison.

### 1. Epistemic & Methodological Boundary
Programme Value is explicitly defined and maintained across all documentation, APIs, and user interfaces as a:
$$\textbf{MODELLED ECONOMIC COMPARISON}$$

It is **NOT**:
- Statutory accounting profit or loss;
- GAAP/IFRS financial reporting;
- Audited financial reporting;
- Proof of actual savings or cash preserved;
- Proof of avoided loss;
- Proof that a specific security control caused a specific financial reduction;
- Proof that a specific expenditure caused the modelled risk reduction.

QUAN-55 represents the modelled economic value of the security programme based on the risk state and organisation-recorded investment data associated with the assessment. It does not imply or claim calendar-period accounting equivalence or realised cash savings.

### 2. Core Modelled Calculations

#### A. Inherent Baseline & Calibrated Residual Exposure (QUAN-53)
- **Baseline Exposure**: Produced by executing the Reference Model v1 scenario set (`ADR-014`) through the paired Monte Carlo simulation engine (`seed=42`, `trials=10000`, `correlated=True`), yielding `baseline_eal_mean`, `baseline_p95`, `baseline_p99`.
- **Residual Exposure**: Produced by executing calibrated organisation-specific scenarios (`ADR-015`) through the identical simulation execution, yielding `eal_mean`, `p95`, `p99`.

#### B. Estimated Financial Risk Reduction
$$\text{Estimated Financial Risk Reduction } (\Delta\text{EAL}) = \text{Baseline EAL} - \text{Residual EAL}$$
$$\Delta\text{P95} = \text{Baseline P95} - \text{Residual P95}$$
$$\Delta\text{P99} = \text{Baseline P99} - \text{Residual P99}$$

- **Terminology Restriction**: This quantity must strictly be termed "Estimated Financial Risk Reduction" ($\Delta\text{EAL}$). It must never be labelled "money saved", "actual savings", "avoided loss", or "realised savings".
- **Non-Clamping of Negative Outcomes**: If residual loss exceeds baseline loss ($\text{Residual EAL} > \text{Baseline EAL}$), $\Delta\text{EAL} < 0$ must be preserved and surfaced honestly. The architecture must never manufacture a positive programme benefit or clamp unfavourable outcomes to zero.

#### C. Security Investment Annualisation
Only organisation-recorded actual expenditures (`is_reference_cost = false`) are eligible for the primary actual investment calculation. Reference/benchmark costs (`is_reference_cost = true`) must remain separate and must never enter the actual investment denominator.

1. **OPEX Normalised Annual Run-Rate**:
   $$\text{Annualised Actual OPEX} = \text{amount} \times \left( \frac{365.25}{\text{period\_days}} \right)$$
   $$\text{period\_days} = (\text{period\_end} - \text{period\_start}).\text{days}$$
   - `period_end` is strictly an **exclusive boundary** ($[period\_start, period\_end)$) for elapsed-day calculation.
   - For example:
     - `2026-01-01` $\longrightarrow$ `2027-01-01` represents 365 elapsed days ($\text{amount} \times 365.25 / 365$).
     - `2026-01-01` $\longrightarrow$ `2026-12-31` represents 364 elapsed days ($\text{amount} \times 365.25 / 364$).
     - `2024-01-01` $\longrightarrow$ `2025-01-01` (leap year) represents 366 elapsed days ($\text{amount} \times 365.25 / 366$).
     - `2026-01-01` $\longrightarrow$ `2026-07-01` represents 181 elapsed days ($\text{amount} \times 365.25 / 181$).
     - `2026-01-01` $\longrightarrow$ `2029-01-01` represents 1096 elapsed days ($\text{amount} \times 365.25 / 1096$).
   - The $365.25$ factor is a deliberate modelling convention used to normalise varying contract lengths to the annual Expected Annual Loss (EAL) horizon. It is not statutory accounting depreciation or tax treatment.

2. **Annualised CAPEX Equivalent**:
   $$\text{Annualised CAPEX Equivalent} = \frac{\text{amount}}{\text{amortisation\_years}}$$
   - An internal economic annualisation allocating capital expenditure over the asset's configured amortisation lifetime for comparison against annual risk reduction. It is not statutory or tax depreciation.
   - Under the QUAN-54 data model, `period_end` is optional/informational and does not alter the annualised CAPEX rate.
   - Database constraint `ck_security_investments_capex_fields` guarantees `amortisation_years >= 1`, ensuring structural zero-division safety.

3. **Total Annualised Actual Investment**:
   $$\text{Annualised Actual Investment} = \sum \text{Annualised Actual OPEX} + \sum \text{Annualised Actual CAPEX Equivalent}$$

#### D. Modelled Net Programme Value & Cost Effectiveness
$$\text{Modelled Net Programme Value} = \text{Estimated Financial Risk Reduction} - \text{Annualised Actual Investment}$$
$$\text{Cost Effectiveness} = \frac{\text{Estimated Financial Risk Reduction}}{\text{Annualised Actual Investment}}$$

- **Zero / Missing Investment Handling**: If no eligible actual investment is recorded (`annualised_actual_investment == 0`), the API returns:
  `has_actual_investments = false` (or `true` if foreign-only actual spend exists),
  `has_matching_actual_investments = false`,
  `modelled_net_programme_value = null`,
  `cost_effectiveness = null`.
  The architecture prohibits manufacturing a denominator, reporting infinite ROI, or equating Net Programme Value to $\Delta\text{EAL}$.
- **Negative Outcomes**: If $\Delta\text{EAL} < 0$ and matching actual investment exists, Modelled Net Programme Value is negative and Cost Effectiveness is negative. Quantivis faithfully exposes unfavourable modelled outcomes.

### 3. Currency Architecture & Safety
- **Current Authoritative Simulation Currency**: For the current Quantivis implementation, the authoritative simulation currency is **`NGN`**. The Programme Value domain conceptually consumes this currency from the underlying simulation/risk model rather than treating NGN as an immutable universal product constraint.
- **No Arbitrary Currency Overrides**: The API endpoint parameter (`?currency=USD`) is prohibited. The primary calculation must use the authoritative currency basis of the underlying simulation.
- **Actual Foreign Spend Isolation**: Only actual investments matching the authoritative currency (NGN) enter the primary calculation. Foreign actual expenditures remain in their native currency, are annualised in their native currency, and are reported separately in `non_matching_annualised_actual_spend` (e.g. `{"USD": 45000.0}`). They are never silently converted and never blended into NGN.
- **Reference Cost Currency Safety**: Reference costs (`is_reference_cost = true`) are never summed across currencies into a single scalar. They are grouped and reported by currency in `annualised_reference_cost_by_currency` (e.g. `{"NGN": 40000000.0, "USD": 25000.0}`). Only matching-currency reference costs may be highlighted alongside the primary view.
- **No Live FX Engine**: QUAN-55 introduces no live or unverified FX conversion service. Macroeconomic simulation FX parameters on `KnowledgeBaseVersion` (`ADR-016`) remain loss shock parameters and are not ledger exchange rates.

### 4. Dual Investment Presence States
The contract defines two independent presence flags:
1. `has_actual_investments`: True if at least one organisation-recorded actual investment exists in any currency.
2. `has_matching_actual_investments`: True if at least one organisation-recorded actual investment exists in the authoritative simulation currency.

- **Case 1 (No actual spend)**: `has_actual_investments = false`, `has_matching_actual_investments = false`.
- **Case 2 (Foreign-only actual spend)**: `has_actual_investments = true`, `has_matching_actual_investments = false`. The UI communicates that actual investments exist but none match the reporting currency, rather than misleading the user with "no investment".
- **Case 3 (Matching actual spend)**: `has_actual_investments = true`, `has_matching_actual_investments = true`.

### 5. Temporal Eligibility & Data-Ownership Boundary
- **Repository Finding**: The `Assessment` model contains `created_at` and `updated_at`, but contains no `assessment_period_start`, `assessment_period_end`, `target_calendar_year`, or `effective_date`. `SimulationRun` models an abstract annual risk horizon ($\text{EAL}$) without calendar bounds.
- **Authoritative Rule**: Assessment association is the current system's authoritative data-ownership boundary for Programme Value investment eligibility. All qualifying `SecurityInvestment` records associated with `assessment_id` satisfying database constraints, actual classification, and currency matching are evaluated.
- **Explicit Limitation**: Assessment association is a data-ownership boundary, not proof of calendar-period equivalence. The current schema cannot independently prove that every investment line is temporally aligned with the simulated risk state because the `Assessment` model has no authoritative calendar period.
- **Prohibition on Wall-Clock Filtering**: Using `datetime.now()` or `assessment.created_at` to filter investments is strictly banned because an assessment may represent a retrospective or future posture, and wall-clock filtering would silently drop legitimate records.
- **Future Extension Point**: A future milestone may add `assessment_period_start` and `assessment_period_end` to `Assessment` to support automated temporal overlap filtering.

### 6. Architectural Domain Boundaries
```
+-----------------------------------------------------------------------------+
| SIMULATION DOMAIN (app/simulation_engine.py, app/simulation_reader.py)      |
| - Owns Monte Carlo execution, baseline/residual results, and percentiles.   |
| - Must NOT import or depend on SecurityInvestment.                          |
+-----------------------------------------------------------------------------+
                                       │
                                       ▼
+-----------------------------------------------------------------------------+
| PROGRAMME VALUE DOMAIN (app/programme_value.py)                             |
| - Dedicated composition and orchestration boundary.                         |
| - Reads SimulationRun and SecurityInvestment records dynamically on read.  |
| - Enforces currency matching, actual/reference separation, run-rate math.   |
| - Must NOT duplicate Monte Carlo logic or alter investment CRUD.            |
+-----------------------------------------------------------------------------+
                                       ▲
                                       │
+-----------------------------------------------------------------------------+
| INVESTMENT DOMAIN (app/investment_models.py, app/investments.py)            |
| - Owns SecurityInvestment schema, validation, and assessment scoping.       |
| - Must NOT depend on SimulationRun or simulation engine.                    |
+-----------------------------------------------------------------------------+
```

### 7. Dynamic Read-Time Calculation
- Programme Value is calculated dynamically on read.
- No `programme_value` database table is created.
- No derived metrics are persisted in PostgreSQL.
- Database migrations are not required; Alembic migration head remains at `0011`.
- Dynamic calculation guarantees zero stale data when investment line items are created, edited, or deleted.

### 8. Financial Precision Policy
- Preserves authoritative source precision where practical (`SecurityInvestment.amount` is `Numeric(18, 2)`).
- Avoids premature intermediate rounding during calculation.
- Separates calculation precision from presentation rounding (presentation rounding to whole currency units occurs strictly at the UI boundary).
- Monte Carlo-derived metrics contain statistical/sampling uncertainty and are not represented as accounting-level penny-exact measurements.
- No platform-wide Decimal migration is introduced.

### 9. Regulatory & Causality Discipline
- **Insurance (`ADR-010`)**: All loss and programme value figures are strictly gross of insurance / before insurance recovery.
- **Anti-Double-Counting (`ADR-009`)**: Programme-level $\Delta\text{EAL}$ is derived from system-level baseline and residual states. QUAN-55 does not claim individual controls produce independently additive savings.
- **Causality Restrictions**: Terms such as "money saved", "actual savings", "avoided loss", "control-caused savings", "audited expenditure", and "receipted expenditure" are banned. Permitted terminology: "Estimated Financial Risk Reduction", "Modelled Net Programme Value", "Cost Effectiveness", "Organisation-recorded actual expenditure".

### 10. Future Compatibility
- **QUAN-56 (Control Relative Contribution)**: Future Leave-One-Out (LOO) simulation will allocate the aggregate $\Delta\text{EAL}$ across individual controls without changing the fundamental Programme Value model. Terminology must be "Relative Contribution", not causal attribution.
- **QUAN-17 / QUAN-57 (Prospective Investment Analysis)**: QUAN-55 models the current recorded programme state. Future investment analysis will model hypothetical control portfolios under budget constraints. The two capabilities remain strictly decoupled.

### 11. Proposed Future API Contract
Endpoint: `GET /api/v1/assessments/{assessment_id}/programme-value` (read-only, parameterless currency).

Conceptual Response Schema (`ProgrammeValueOut`):
- Metadata: `assessment_id`, `reporting_currency`, `has_simulation`, `has_actual_investments`, `has_matching_actual_investments`, `simulation_run_id`, `simulation_completed_at`.
- Baseline Exposure: `eal_mean`, `eal_median`, `p95`, `p99`.
- Residual Exposure: `eal_mean`, `eal_median`, `p95`, `p99`.
- Risk Reduction: `estimated_financial_risk_reduction`, `delta_p95`, `delta_p99`.
- Investment Summary: `annualised_actual_opex`, `annualised_actual_capex`, `annualised_actual_investment`, `actual_investments_count`, `reference_investments_count`, `annualised_reference_cost_by_currency`, `non_matching_annualised_actual_spend`.
- Programme Value: `modelled_net_programme_value`, `cost_effectiveness`, `qualifier`.

### 12. Frontend Boundary
The frontend is strictly a presentation consumer. It does not perform annualisation, risk reduction calculations, Programme Value calculations, Cost Effectiveness calculations, currency filtering, or temporal filtering. Backend remains authoritative.
Executive presentation structure:
1. Baseline Exposure
2. Residual Exposure
3. Estimated Financial Risk Reduction
4. Annualised Actual Security Investment
5. Modelled Net Programme Value
6. Cost Effectiveness

### 13. Testing Contract Expectations
Future implementation must be verified against:
- Arithmetic correctness ($\text{Baseline} - \text{Residual} = \Delta\text{EAL}$, $\Delta\text{P95}$, $\Delta\text{P99}$).
- OPEX exclusive boundary date arithmetic across 365-day, 366-day, partial-year, multi-year, and 1-day spans.
- CAPEX straight-line amortisation and `period_end` rate independence.
- Reference cost exclusion from actual investment denominator and currency grouping in `annualised_reference_cost_by_currency`.
- Currency scoping (matching NGN spend vs isolated foreign spend).
- Presence flag permutations (`has_actual_investments` vs `has_matching_actual_investments`).
- Missing simulation handling (clean HTTP 200 with `has_simulation = false` and null modelled metrics).
- Zero investment handling (null net value and cost effectiveness).
- Negative $\Delta\text{EAL}$ non-clamping.
- Assessment-scoped temporal data ownership verification without wall-clock filtering.
- Multi-tenant organisation security and role enforcement (`RISK_ANALYST`, `CISO`, `EXECUTIVE`, `ADMINISTRATOR`).
- Regression pass on existing QUAN-53 and QUAN-54 test suites.

## Status
- **Architecture Status**: APPROVED / IMPLEMENTATION READY
- **Documentation Status**: DOCUMENTED
- **Implementation Status**: NOT YET IMPLEMENTED
