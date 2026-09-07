# Golden Scenario Specification (QUAN-57A / QUAN-57B)

This directory contains the canonical deterministic Golden Scenario configuration, authoritative expected outputs, and reference dataset for Quantivis:
- `golden_scenario_v1.json`: The authoritative contract defining inputs, parameters, authoritative expected outputs, and provenance for the Gateway Bank Plc reference environment.

## 1. Conceptual Separation: Contract vs Provenance

Per the accepted QUAN-57 architectural decision:
1. **Contract (`contract` block)**:
   - Defines the immutable mathematical and contextual regression contract.
   - `contract_version`: `"1.0"`
   - `schema_version`: `"1.0"`
   - Pinned Knowledge Base version: `v1.0`.
   - Deterministic simulation parameters: `trials=10000`, `seed=42`, `correlated=true`.
   - Reference organisation profile: Gateway Bank Plc (₦180B revenue, ₦1.2B annual cyber budget).
   - 10 control responses across multiple functional domains.
   - 9 security investment line items (7 NGN actual spend, 1 NGN reference cost, 1 USD actual spend).
   - `expected_outputs`: Full-precision authoritative numerical targets for Monte Carlo simulation, per-scenario losses, Programme Value, and Control Contribution.
2. **Provenance (`provenance` block)**:
   - Describes generation context: ISO timestamp, generating Git commit SHA, generator module, and validation context.
   - Provenance metadata is strictly decoupled from the mathematical contract to ensure routine metadata updates never alter regression assertions.

## 2. Authoritative Golden Outputs (Human-Readable Summary)

Full precision values are pinned in `golden_scenario_v1.json`. Executive summary:

### Simulation Metrics (10,000 Trials, Seed 42, Correlated)
- **Baseline EAL Mean**: ₦135.61B (₦135,609,334,969.17)
- **Baseline Median**: ₦114.14B (₦114,142,050,209.09)
- **Baseline P95**: ₦352.90B (₦352,902,389,635.39)
- **Baseline P99**: ₦494.26B (₦494,263,338,043.64)
- **Residual EAL Mean**: ₦10.43B (₦10,433,816,660.21)
- **Residual Median**: ₦157.29M (₦157,292,454.80)
- **Residual P95**: ₦80.82B (₦80,824,080,874.04)
- **Residual P99**: ₦140.36B (₦140,357,044,987.88)
- **Estimated Financial Risk Reduction ($\Delta\text{EAL}$)**: ₦125.18B (₦125,175,518,308.96)
- **$\Delta\text{P95}$**: ₦272.08B (₦272,078,308,761.35)
- **$\Delta\text{P99}$**: ₦353.91B (₦353,906,293,055.76)

### Programme Value (ADR-018)
- **Annualised Actual OPEX**: ₦600,410,958.90 (365.25-day convention, 5 NGN lines)
- **Annualised Actual CAPEX**: ₦150,000,000.00 (straight-line amortisation, 2 NGN lines)
- **Total Annualised Actual Investment**: ₦750,410,958.90
- **Modelled Net Programme Value**: ₦124.43B (₦124,425,107,350.06)
- **Cost Effectiveness**: 166.81 ($\Delta\text{EAL} / \text{Investment}$)
- **Reference Cost (Isolated)**: ₦50,034,246.58 NGN (excluded from actual investment denominator)
- **Foreign Spend (Isolated)**: $50,034.25 USD (not blended or converted)

### Control Contribution (ADR-019)
- **Sum of Eligible Marginals**: ₦13.44B (₦13,435,959,276.23, 10.73% of $\Delta\text{EAL}$)
- **Unallocated Programme Interaction Effect ($I_{\text{prog}}$)**: ₦111.74B (₦111,739,559,032.73, 89.27% of $\Delta\text{EAL}$)
- **Allocation Identity**: $\Delta\text{EAL} \equiv \sum M_{\text{eligible}} + I_{\text{prog}}$
- **Domain Breakdown**:
  - Identity & Access: 71.03% (₦9.54B eligible)
  - Application Security: 14.46% (₦1.94B eligible)
  - Email Security: 7.63% (₦1.02B eligible)
  - Human Layer: 4.59% (₦616M eligible)
  - Detection & Response: 1.74% (₦233M eligible)
  - Governance & Response: 0.56% (₦75M eligible)
  - Data Protection: 0.00% (raw = -₦0.00004196, eligible = ₦0, negative status)

## 3. Tolerance Policy

1. **Discrete & Structural Invariants (Exact)**:
   - String codes, booleans, counts, statuses (`positive`, `negative`, `unimplemented`).
2. **Monte Carlo Numerical Outputs (`rel=1e-5`)**:
   - Baseline and residual EAL mean, median, percentiles, marginal deltas, and relative shares.
   - Pinned to 0.001% relative tolerance to accommodate SIMD floating-point vectorization order across architectures while rejecting model drift.
3. **Algebraic Identities (`rel=1e-6`)**:
   - Risk reduction subtraction ($\Delta\text{EAL} = \text{Baseline} - \text{Residual}$).
   - Allocation identity ($\Delta\text{EAL} = \sum M_{\text{eligible}} + I_{\text{prog}}$).
   - Share normalisation ($\sum S_i = 1.0$, $\sum S_D = 1.0$).

## 4. Reproducibility & CRN Boundary

1. **Fixed Execution Path**: Deterministic bit-for-bit equivalence under identical code and execution configuration (`seed=42`, `trials=10000`, `correlated=true`).
2. **CRN Boundary**: In accordance with the accepted QUAN-53 architecture:
   Both baseline and residual simulations use seed 42 and the same simulation configuration, providing deterministic paired execution and common-random-number alignment at the systemic simulation layer. Strict micro-level random-stream equivalence across different LOO branches is not assumed.

## 5. Change Governance

The Golden Regression Contract is test/reference data, NOT production defaults. Production code NEVER reads `expected_outputs`.
Any intentional model change requires:
1. Approved ADR or RFC.
2. Explicit human approval from the Lead Architect / CISO.
3. Contract version bump (e.g. `1.1` or `2.0`).
4. Controlled regeneration and provenance recording.
