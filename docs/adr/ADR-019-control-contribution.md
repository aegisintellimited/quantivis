# ADR-019

## Title
Control Contribution and Relative Contribution

## Status
APPROVED / IMPLEMENTATION READY

## Date
2026-09-07

## Context
Quantivis models the financial risk reduction achieved by an organisation's cybersecurity programme (QUAN-53, ADR-014, ADR-015) and connects this modelled reduction to organisation-recorded expenditure to determine Modelled Net Programme Value (QUAN-55, ADR-018).

Following the establishment of these foundations, executive leadership (CISOs and Boards) requires insight into the internal composition of the security programme:
> *"Within the overall modelled financial risk reduction achieved by the security programme, what is the relative contribution of each implemented control or control domain to the modelled outcome?"*

QUAN-56 addresses this question. The architectural objective is to establish an authoritative, transparent, and mathematically defensible method for evaluating the relative importance of individual controls and control domains within the active programme, while strictly avoiding false claims of causality, cash savings, or standalone control value.

QUAN-56 does **NOT** calculate or assert:
- Money saved by an individual control;
- Cash savings attributable to an individual control;
- Avoided loss caused by an individual control;
- Causal programme decomposition;
- Proven control synergy;
- Proven defence-in-depth savings.

## Problem
In a defence-in-depth cybersecurity architecture, security controls do not operate as isolated, additive investments. Controls operate simultaneously across multiple stages of an attack:
- Some controls reduce Threat Event Frequency (e.g. Secure Email Gateway);
- Some controls reduce Vulnerability (e.g. Multi-Factor Authentication, Privileged Access Management, Web Application Firewall);
- Some controls reduce Primary Loss Magnitude or contain incident blast radius (e.g. Endpoint Detection & Response, SIEM, Managed Detection & Response, Offline / Immutable Backups).

Because controls operate across interconnected layers, their combined impact on Expected Annual Loss ($\text{EAL}$) is fundamentally non-linear and sub-additive. Standard attribution approaches encounter significant theoretical and practical failure modes:
1. **Add-One-In (Standalone Assessment)**: Evaluates each control in isolation against an uncontrolled baseline. Because each perimeter control is credited with stopping attacks that downstream controls would also mitigate, the sum of standalone reductions severely exceeds total programme risk reduction ($\sum \Delta\text{EAL}_{\text{standalone}} \gg \Delta\text{EAL}_{\text{programme}}$, empirically summing to >175% in Reference Model v1). This creates massive double-counting and destroys board credibility.
2. **Shapley Value Attribution**: Evaluates marginal contributions across all $2^N$ possible control subsets. For a 10-control programme, Shapley requires $2^{10} = 1,024$ full Monte Carlo simulations (~7 minutes of CPU time on the host VPS), introducing excessive computational latency unviable for interactive web assessment.
3. **Synthetic Currency Allocations ($S_i \times \Delta\text{EAL}$)**: Multiplying a normalized relative share by total programme risk reduction creates an artificial currency number that bears no relation to the actual loss impact of removing that control (e.g. attributing ₦42.5B of risk reduction to MFA when removing MFA only increases modelled loss by ₦7.5B). Presenting two contradictory currency figures for the same control confuses executive stakeholders and fails quantitative risk audits.

## Decision
Quantivis adopts **Leave-One-Out (LOO) Marginal Importance Attribution** as the authoritative methodology for QUAN-56:
1. **Marginal Evaluation in Context**: Each implemented control is evaluated by measuring the increase in modelled Expected Annual Loss when that specific control is removed from the otherwise complete, active security programme ($N+1$ total simulations).
2. **Dynamic Read-Time Calculation**: Control contribution is computed dynamically on read over existing immutable simulation state, with in-memory LRU caching keyed by `simulation_run_id`.
3. **No Database Persistence / Zero Migrations**: No database tables or derived columns are created. The Alembic migration head remains strictly at `0011`.
4. **Primary Reporting at Control Domain Level**: Results are presented primarily grouped by authoritative Knowledge Base domain (`Control.category`), with secondary drill-down to individual controls.
5. **Separation of Raw Simulation Deltas from Allocation Shares**: Raw marginal simulation differences ($M_{\text{raw}, i}$) are preserved in full precision. Eligible non-negative marginals ($M_{\text{eligible}, i}$) serve solely as a derived mathematical basis for computing non-negative Relative Contribution Shares ($S_i$). Synthetic currency allocations are strictly prohibited.
6. **Non-Additive Residual Recognition**: The difference between total programme risk reduction and the sum of eligible marginal impacts is explicitly reported as the **Unallocated Programme Interaction Effect** ($I_{\text{prog}}$), defined as an unallocated mathematical residual rather than proven causal synergy.

## Methodology & Execution Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. Full Programme Residual Simulation (QUAN-53 Baseline)                    │
│    EAL_full = Authoritative mean annual loss from SimulationRun.eal_mean    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 2. Leave-One-Out (LOO) Simulations (For each implemented control i)          │
│    - Set control i maturity to "not_implemented" (adjustment factor = 1.0)   │
│    - Keep all other K - 1 controls at assessed maturity levels              │
│    - Execute simulation: seed=42, trials=10000, correlated=True             │
│    - Record simulated loss as EAL_without_control_i                         │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 3. Raw Marginal Risk Impact Calculation                                     │
│    M_raw,i = EAL_without_control_i - EAL_full                               │
│    • Authoritative simulation delta; preserved in API and diagnostics       │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ 4. Eligible Marginal Contribution Basis                                     │
│    M_eligible,i = max(0.0, M_raw,i)                                         │
│    • Derived non-negative allocation basis for share computation            │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
            ┌──────────────────────────┴──────────────────────────┐
            ▼                                                     ▼
┌──────────────────────────────────────┐  ┌───────────────────────────────────┐
│ 5. Relative Contribution Share       │  │ 6. Programme Interaction Residual │
│    S_i = M_eligible,i / Σ M_eligible │  │    I_prog = ΔEAL - Σ M_eligible   │
│    • Domain Share S_D = Σ S_i        │  │    • Non-additive remainder       │
│    • Sums to 100.0%                  │  │    • S_I = I_prog / ΔEAL          │
└──────────────────────────────────────┘  └───────────────────────────────────┘
```

## Mathematical Definitions

### 1. Modelled Programme Risk Reduction ($\Delta\text{EAL}$)
$$\Delta\text{EAL} = \text{EAL}_{\text{baseline}} - \text{EAL}_{\text{full\_programme}}$$
- **Meaning**: Total reduction in Expected Annual Loss achieved by the combined security programme relative to Reference Model v1 baseline exposure.
- **Terminology**: Must be termed "Modelled Financial Risk Reduction" or "Modelled Programme Risk Reduction". Must never be called "money saved", "cash savings", or "control savings".

### 2. Raw Marginal Risk Impact ($M_{\text{raw}, i}$)
For each implemented control $i$:
$$M_{\text{raw}, i} = \text{EAL}_{\text{without\_control\_}i} - \text{EAL}_{\text{full\_programme}}$$
- **Meaning**: The actual simulated increase in Expected Annual Loss if control $i$ is removed from the active programme.
- **Authoritative Status**: $M_{\text{raw}, i}$ is the unmanipulated numerical result of the Monte Carlo simulation.
- **Storage & Visibility**: Raw values are preserved in full precision internally and exposed through the API as `raw_marginal_contribution: float | None`.
- **Sign & Clamping**: $M_{\text{raw}, i}$ may be positive, zero, or negative. Raw values are **never clamped** in storage or diagnostic reporting.
- **Linguistic Restriction**: A negative raw result must NOT be described as "statistically negligible", "within simulation variance", "simulation noise", "negative savings", or "loss caused by the control".

### 3. Eligible Marginal Contribution ($M_{\text{eligible}, i}$)
$$M_{\text{eligible}, i} = \max\left(0.0, \, M_{\text{raw}, i}\right)$$
- **Nature**: A **derived allocation value**, not a replacement for the raw LOO simulation result.
- **Purpose**: Exists solely to construct a valid, non-negative mathematical basis for computing relative contribution shares.
- **Operational Rule**: Eligible Marginal Contribution must **never** be presented as though it were the original simulation output. Where the UI displays individual control currency impact, it must clearly distinguish between the raw simulation delta ($M_{\text{raw}, i}$) and the eligible allocation basis ($M_{\text{eligible}, i}$).

### 4. Relative Contribution Share ($S_i$)
When $\Delta\text{EAL} > 0$ and $\sum_{j=1}^K M_{\text{eligible}, j} > 0$:
$$S_i = \frac{M_{\text{eligible}, i}}{\sum_{j=1}^K M_{\text{eligible}, j}}$$
- **Meaning**: The control's proportion of total eligible marginal impact within the programme.
- **Invariants**: All $S_i \ge 0.0$. Across all implemented controls, $\sum_{i=1}^K S_i \equiv 1.0$ (100.0%).
- **Linguistic Restriction**: Must be termed "Relative Contribution Share". Must never be described as "percentage of savings caused by the control" or "causal attribution".

### 5. Control Domain Contribution
Controls group primarily by authoritative Knowledge Base domain (`Control.category`). If a control's category is null or empty, it falls back to `"General Security Controls"`.
- **Domain Eligible Contribution**:
  $$M_{\text{eligible}, D} = \sum_{i \in D} M_{\text{eligible}, i}$$
- **Domain Raw Marginal Impact**:
  $$M_{\text{raw}, D} = \sum_{i \in D} M_{\text{raw}, i}$$
- **Domain Relative Contribution Share**:
  $$S_D = \sum_{i \in D} S_i = \frac{M_{\text{eligible}, D}}{\sum_{j=1}^K M_{\text{eligible}, j}}$$

### 6. Unallocated Programme Interaction Effect ($I_{\text{prog}}$)
When $\Delta\text{EAL} > 0$ and attribution is available:
$$I_{\text{prog}} = \Delta\text{EAL} - \sum_{i=1}^K M_{\text{eligible}, i}$$
$$S_{I} = \frac{I_{\text{prog}}}{\Delta\text{EAL}}$$
- **Authoritative Definition**:
  > *"The residual portion of programme-level modelled financial risk reduction that is not represented by the sum of eligible individual control-removal impacts under the chosen LOO methodology."*
- **Bounded Interpretation**: $I_{\text{prog}}$ is a mathematical residual under the selected LOO allocation methodology. It is **NOT** a direct measurement of:
  - Causal control interaction;
  - Proven synergy;
  - Defence-in-depth reinforcement;
  - Controls working together to create savings.
- **Absorbed Factors**: Because negative raw marginals ($M_{\text{raw}, k} < 0$) are clamped to zero in $M_{\text{eligible}, k}$, their numerical difference is absorbed into $I_{\text{prog}}$. The residual reflects the combined influence of:
  - Non-additive programme behaviour;
  - Overlapping and layered control mechanisms;
  - Multiplicative parameter adjustments in the calibration engine;
  - Cascade and correlation model dynamics;
  - Model structure and scenario mappings;
  - The numerical treatment of non-positive raw marginal results.

### 7. Mathematical Allocation Identity
When $\Delta\text{EAL} > 0$ and attribution is available:
$$\Delta\text{EAL} \equiv \sum_{i=1}^K M_{\text{eligible}, i} + I_{\text{prog}}$$
This equation is a **mathematical residual identity** (or allocation identity). It explains how the modelled programme result is partitioned under the LOO methodology; it does not prove why the programme behaves that way or establish causal mechanics.

## Treatment of Negative & Non-Positive Marginal Results

When an implemented control's removal produces $M_{\text{raw}, i} \le 0$:
1. **Numerical Behaviour**:
   - $M_{\text{raw}, i}$ retains its exact numerical value (e.g. `-14250.0` or `0.0`).
   - $M_{\text{eligible}, i} = 0.0$.
   - $S_i = 0.0$ (when attribution is available).
2. **API Representation**:
   - `raw_marginal_contribution`: actual negative or zero float;
   - `eligible_marginal_contribution`: `0.0`;
   - `relative_contribution_share`: `0.0`;
   - `marginal_status`: `"negative"` (if $M_{\text{raw}} < 0$) or `"zero"` (if $M_{\text{raw}} == 0$).
   - **Prohibition on Significance Flags**: No field named `is_statistically_negligible` or similar may exist.
3. **UI Presentation**:
   - Relative Contribution Share: rendered as `0.0%`;
   - Impact Display: displays `₦0` (eligible contribution basis) with an adjacent label/badge indicating `"No positive isolated marginal impact detected"`;
   - Diagnostic Tooltip: reveals the raw numerical result without jargon:
     *"Under current active defences, removing this control did not increase modelled loss (raw difference: -₦X). No positive isolated marginal impact detected."*
4. **Linguistic Governance**:
   - Permitted: "Negative marginal result", "Non-positive marginal result", "No positive isolated marginal impact detected".
   - Prohibited: "Statistically negligible", "within simulation variance", "simulation noise", "negative savings", "loss caused by control", "ineffective control".

## Treatment of Zero or Negative Programme $\Delta\text{EAL}$

When the security programme as a whole achieves zero or negative risk reduction relative to baseline exposure, attribution is mathematically and product-wise not applicable:

### 1. When $\Delta\text{EAL} = 0.0$ (Zero Programme Risk Reduction)
- **Status**: `attribution_status = "zero_programme_reduction"`.
- **Reason**: `"Modelled programme risk reduction (ΔEAL) is zero. Relative contribution attribution is not applicable."`
- **Metrics**:
  - `programme_delta_eal = 0.0` (preserved authoritatively);
  - `unallocated_programme_interaction_effect = null` (never forced to 0.0);
  - `unallocated_programme_interaction_share = null`;
  - All $S_i = \text{null}$, all $S_D = \text{null}$;
  - `sum_eligible_marginal_contributions = 0.0`.
- **UI**: Suppresses attribution charts; renders informational card:
  *"No Modelled Financial Risk Reduction: The security programme currently models zero financial risk reduction relative to baseline exposure. Control attribution is not applicable."*

### 2. When $\Delta\text{EAL} < 0.0$ (Residual Loss Exceeds Baseline Exposure)
- **Status**: `attribution_status = "negative_programme_reduction"`.
- **Reason**: `"Modelled programme risk reduction (ΔEAL) is negative (residual EAL exceeds baseline EAL). Relative contribution attribution is disabled to prevent manufactured attribution."`
- **Metrics**:
  - `programme_delta_eal`: preserved as the actual negative float (e.g. `-15420000.0`);
  - `unallocated_programme_interaction_effect = null`;
  - `unallocated_programme_interaction_share = null`;
  - All $S_i = \text{null}$, all $S_D = \text{null}$.
- **UI**: Suppresses attribution charts; renders high-visibility warning banner:
  *"Modelled Exposure Warning: Residual modelled loss exceeds baseline exposure (ΔEAL is negative). Control contribution attribution is disabled."*

## Comprehensive Edge-Case Behaviour Matrix

| Case | Condition | Mathematical & Numerical Behaviour | API Contract (`attribution_status` & fields) | Executive UI Presentation |
| :--- | :--- | :--- | :--- | :--- |
| **A. Zero Controls** | All controls answered `not_implemented` or unanswered. | No LOO simulations run. $\Delta\text{EAL} = 0.0$. | `attribution_status: "no_active_controls"`, `programme_delta_eal: 0.0`, all $S_i = \text{null}$, $I_{\text{prog}} = \text{null}$, `domains: []`. | Informational card: *"No active controls implemented in assessment."* |
| **B. One Control** | Exactly 1 control implemented. | Baseline state equals without-control state ($\text{EAL}_{-1} = \text{EAL}_{\text{baseline}}$). Thus $M_{\text{raw}, 1} = \Delta\text{EAL}$. | If $\Delta\text{EAL} > 0$: `attribution_status: "available"`, $S_1 = 1.0$ (100%), $I_{\text{prog}} = 0.0$ (0.0%). | Single control at 100%. Interaction card shows 0.0% (single control has no interactions). |
| **C. Multiple Controls with Zero Marginal** | Multiple controls implemented, but every removal yields $M_{\text{raw}, i} = 0.0$. | $\Delta\text{EAL} > 0$, but $\sum M_{\text{eligible}} = 0.0$. Division by zero prevented. | `attribution_status: "zero_marginal_sum"`, all $S_i = \text{null}$, $I_{\text{prog}} = \Delta\text{EAL}$ (100%). | Notice: *"No individual control demonstrated positive marginal removal impact. Modelled risk reduction is entirely unallocated."* |
| **D. One or More Negative Raw Marginals** | $\Delta\text{EAL} > 0$. Control $k$ has $M_{\text{raw}, k} < 0$. | $M_{\text{raw}, k}$ preserved. $M_{\text{eligible}, k} = 0.0$. Shares computed from positive controls ($\sum S_i = 100\%$). | `attribution_status: "available"`, control $k$: `marginal_status: "negative"`, $S_k = 0.0$. | Control $k$ rendered with `0.0%` / `₦0` and badge `"No positive isolated marginal impact detected"`. Raw delta inspectable. |
| **E. All Raw Marginals Non-Positive** | $\Delta\text{EAL} > 0$, but all $M_{\text{raw}, i} \le 0$. | $\sum M_{\text{eligible}} = 0.0$. Division by zero prevented. | `attribution_status: "no_positive_marginals"`, all $S_i = \text{null}$, $I_{\text{prog}} = \Delta\text{EAL}$. | Notice: *"No individual control demonstrated positive marginal removal impact. Modelled risk reduction is entirely unallocated."* |
| **F. Positive Programme $\Delta\text{EAL}$** | $\Delta\text{EAL} > 0$ and $\sum M_{\text{eligible}} > 0$. | Standard LOO execution. | `attribution_status: "available"`, full metrics populated. | Standard 3-tier view: Programme Context $\rightarrow$ Domain Breakdown $\rightarrow$ Control Drill-down. |
| **G. Zero Programme $\Delta\text{EAL}$** | Full programme EAL equals baseline EAL ($\Delta\text{EAL} = 0.0$). | Attribution not applicable. No attribution fabricated. | `attribution_status: "zero_programme_reduction"`, `programme_delta_eal: 0.0`, $S_i = \text{null}$, $I_{\text{prog}} = \text{null}$. | Banner: *"No Modelled Financial Risk Reduction: Programme models zero risk reduction relative to baseline exposure."* |
| **H. Negative Programme $\Delta\text{EAL}$** | Residual EAL exceeds baseline ($\Delta\text{EAL} < 0.0$). | Attribution disabled. Actual negative $\Delta\text{EAL}$ preserved. | `attribution_status: "negative_programme_reduction"`, `programme_delta_eal: <negative>`, $S_i = \text{null}$, $I_{\text{prog}} = \text{null}$. | Warning banner: *"Modelled Exposure Warning: Residual modelled loss exceeds baseline exposure. Attribution disabled."* |
| **I. No Simulation** | Assessment has no completed simulation run. | Fast return without calculation. | `has_simulation: false`, `attribution_status: "no_simulation"`, `simulation_run_id: null`, all metrics `null`. | Placeholder: *"Simulation pending — run a simulation to view control contribution."* |
| **J. Unimplemented Controls** | Controls in KB answered `not_implemented` or unanswered. | Excluded from LOO execution. Included in response list with 0. | `maturity_level: "not_implemented"`, $M_{\text{raw}} = 0$, $M_{\text{eligible}} = 0$, $S_i = 0.0$, `marginal_status: "unimplemented"`. | Listed in drill-down table with maturity badge `"Not Implemented"` and `0.0%` share. |
| **K. Missing Control Category** | A control has `category = None` or `""` in KB. | Grouped under fallback category `"General Security Controls"`. | `category: "General Security Controls"`. | Displays under `"General Security Controls"` in domain view. |
| **L. Unmapped Control in KB** | Control code present in assessment but missing in KB. | Domain service detects mismatch and raises structured error. | HTTP 422 / Domain error `UnmappedControlError`. | Error boundary caught cleanly. |

## Executive Presentation Architecture

Presentation follows a strict three-tier cognitive hierarchy:

### Tier 1: Programme Context Card
Positioned immediately below the QUAN-55 Programme Value bridge:
- **Modelled Financial Risk Reduction ($\Delta\text{EAL}$)**: e.g. ₦125.31B
- **Sum of Eligible Individual Marginal Impacts**: e.g. ₦22.15B (17.7%)
- **Unallocated Programme Interaction Effect**: e.g. ₦103.16B (82.3%)
- **Explanatory Callout**:
  > *"The remaining modelled risk reduction (82.3%) is not explained by the sum of individual control-removal impacts and reflects the non-additive behaviour of the security programme."*
- **Prohibited Phrasing**: Must NOT use "controls reinforcing each other" or "controls working together to create savings".

### Tier 2: Control Domain Breakdown
Horizontal visual allocation representing relative marginal importance across functional security domains (`Control.category`):
- Identity & Access (59.1%)
- Email Security (20.5%)
- Application Security (12.4%)
- Human Layer (6.7%)
- Detection & Response (1.3%)
- Governance & Response (0.2%)
- Data Protection (<0.1%)

### Tier 3: Individual Control Drill-down
Collapsible table exposing control-level granularity:
- Control Name, Domain, Maturity Level, Targeted FAIR Parameter;
- Relative Contribution Share ($S_i$);
- Marginal Risk Impact in NGN;
- For zero or negative marginals: displays `₦0` on the eligible basis, `0.0%` share, a badge `"No positive isolated marginal impact detected"`, and an inspectable popover revealing the raw simulation delta ($M_{\text{raw}, i}$).

## Language Governance

| Term / Category | Status | Usage Scope / Rationale |
| :--- | :--- | :--- |
| **Modelled Financial Risk Reduction** | **Mandatory** | Canonical term for programme-level $\Delta\text{EAL}$. |
| **Modelled Programme Risk Reduction** | **Permitted** | Alternative canonical term for $\Delta\text{EAL}$. |
| **Raw Marginal Risk Impact** | **Mandatory** | Unmanipulated simulation delta ($M_{\text{raw}, i}$). |
| **Eligible Marginal Contribution** | **Mandatory** | Derived non-negative allocation basis ($M_{\text{eligible}, i}$). |
| **Relative Contribution Share** | **Mandatory** | Relative percentage importance ($S_i, S_D$). |
| **Domain Contribution** | **Mandatory** | Domain-level roll-up of relative shares. |
| **Unallocated Programme Interaction Effect** | **Mandatory** | Residual difference $\Delta\text{EAL} - \sum M_{\text{eligible}}$. |
| **Non-additive programme effect** | **Permitted** | Explanatory description for interaction residual. |
| **Marginal importance in programme context** | **Permitted** | Conceptual description of LOO evaluation. |
| **No positive isolated marginal impact detected** | **Mandatory** | Standard status description when $M_{\text{raw}, i} \le 0$. |
| **Negative marginal result** | **Permitted** | Technical description when $M_{\text{raw}, i} < 0$. |
| *Money saved by control* | **PROHIBITED** | Implies realised accounting cash flow. |
| *Control savings / cash savings* | **PROHIBITED** | Claims statutory or realised financial savings. |
| *Avoided loss caused by control* | **PROHIBITED** | Asserts counterfactual causal certainty. |
| *Causal contribution percentage* | **PROHIBITED** | LOO measures marginal sensitivity, not additive causality. |
| *Proven control synergy* | **PROHIBITED** | Misrepresents mathematical residual as proven synergy. |
| *Defence-in-depth savings* | **PROHIBITED** | Claims causal financial savings from layered defence. |
| *Controls reinforcing each other* | **PROHIBITED** | Asserts proven causal interaction mechanics. |
| *Statistically negligible* | **PROHIBITED** | No formal statistical significance test exists in simulation engine. |
| *Within simulation variance / noise* | **PROHIBITED** | Unsupported claim of quantified simulation error bounds. |
| *Negative savings / loss caused by control* | **PROHIBITED** | Misinterprets negative simulation deltas. |
| *Strict anti-double-counting decomposition* | **PROHIBITED** | Falsely implies an additive accounting decomposition. |

## Statistical Claims Boundary
Quantivis simulation operates via paired Monte Carlo sampling (`seed=42`, `trials=10,000`). While this provides deterministic reproducibility across identical inputs, the platform does **NOT** currently calculate:
- Formal confidence intervals on LOO deltas;
- Hypothesis tests or $p$-values;
- Standard errors for individual control removal differences;
- Formal Monte Carlo convergence bounds for marginal deltas.

Therefore, Quantivis makes **no claim of formal statistical significance** for small or negative marginal differences. The system reports raw and eligible numerical deltas neutrally without inventing statistical thresholds.

## Proposed API Contract

### Endpoints
- Primary: `GET /api/assessments/{assessment_id}/control-contribution`
- Alias: `GET /api/v1/assessments/{assessment_id}/control-contribution`
- Method: `GET` (read-only, parameterless).

### Conceptual Response Schema (`AssessmentControlContributionOut`)
```json
{
  "assessment_id": "5ba6b224-2f8a-448d-9733-2b712f7ca0ec",
  "has_simulation": true,
  "simulation_run_id": "892ff9ef-80b6-4ad9-9b01-24765f5c458f",
  "reporting_currency": "NGN",
  "attribution_status": "available",
  "attribution_reason": null,
  "programme_delta_eal": 125310006216.0,
  "sum_eligible_marginal_contributions": 22145315457.0,
  "sum_raw_marginal_contributions": 22145303007.0,
  "unallocated_programme_interaction_effect": 103164690759.0,
  "unallocated_programme_interaction_share": 0.8233,
  "domains": [
    {
      "name": "Identity & Access",
      "raw_marginal_contribution": 13088064379.0,
      "eligible_marginal_contribution": 13088064379.0,
      "relative_contribution_share": 0.5910,
      "controls_count": 2
    }
  ],
  "controls": [
    {
      "control_code": "mfa",
      "control_name": "Multi-Factor Authentication",
      "category": "Identity & Access",
      "maturity_level": "intermediate",
      "target_parameter": "vulnerability",
      "raw_marginal_contribution": 7501874907.0,
      "eligible_marginal_contribution": 7501874907.0,
      "relative_contribution_share": 0.3388,
      "marginal_status": "positive"
    },
    {
      "control_code": "offline_immutable_backups",
      "control_name": "Offline / Immutable Backups",
      "category": "Data Protection",
      "maturity_level": "intermediate",
      "target_parameter": "primary_loss_ml",
      "raw_marginal_contribution": -12450.0,
      "eligible_marginal_contribution": 0.0,
      "relative_contribution_share": 0.0,
      "marginal_status": "negative"
    }
  ]
}
```

## Performance & Caching Strategy
1. **Computational Profile**: A 10-control LOO execution runs 11 Monte Carlo simulations (~4.2 seconds CPU time on host VPS).
2. **Dynamic In-Memory Caching**:
   - Implemented via `@functools.lru_cache(maxsize=128)` keyed strictly by `str(simulation_run.id)`.
   - Initial read computes in ~4.2s; subsequent reads return from memory in < 1 millisecond.
3. **Cache Invalidation**:
   - A `SimulationRun` is immutable once completed.
   - Recalibration or re-simulation creates a new `SimulationRun` with a new UUID.
   - The cache key changes automatically; stale entries naturally expire via LRU eviction.
4. **No Persistence Requirement**: Because attribution is a deterministic derived analytical view over immutable simulation state, database persistence is unnecessary. Zero migrations are introduced; Alembic head remains at `0011`.

## Security & Tenancy Contract
1. **Authentication**: Enforced via JWT bearer token dependency (`get_current_user`).
2. **Tenant Scoping**: All operations resolve the assessment via `_load_assessment_for_user(assessment_id, user, db)`, strictly enforcing organisation membership. Cross-tenant requests return HTTP 404 or 403.
3. **Role Authorization**: Accessible to all standard assessment read roles (`RISK_ANALYST`, `CISO`, `EXECUTIVE`, `ADMINISTRATOR`) via `_require_role`.
4. **Side Effects**: Endpoint is strictly read-only (`GET`); zero database mutations.
5. **Frontend Boundary**: The React frontend is strictly a presentation consumer; zero financial math, annualisation, or normalization is executed on the client.

## Architectural Boundaries

### Permitted Implementation Scope
- Creation of `backend/app/control_contribution.py` (dedicated domain service);
- Creation of attribution Pydantic schemas in `backend/app/schemas.py`;
- Addition of read-only route in `backend/app/routers/assessments.py`;
- Creation of unit and integration test suite `backend/tests/test_control_contribution.py`;
- Creation of frontend API client `frontend/src/api/controlContribution.ts`;
- Creation of frontend presentation component `frontend/src/components/ControlContributionPanel.tsx`;
- Mounting of presentation panel in `frontend/src/pages/AssessmentResults.tsx`.

### Prohibited Scope (Strict Freeze)
- **Quantivis Core Simulation Engine**: [`backend/quantivis_core/simulation.py`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/simulation.py) must NOT be modified.
- **Legacy Control ROI**: [`backend/quantivis_core/control_roi.py`](file:///home/oluleke/aeg8-portal/backend/quantivis_core/control_roi.py) must NOT be touched or reused.
- **Simulation Adapter & Engine**: [`backend/app/simulation_adapter.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_adapter.py) and [`backend/app/simulation_engine.py`](file:///home/oluleke/aeg8-portal/backend/app/simulation_engine.py) must NOT be altered.
- **Calibration Engine**: [`backend/app/calibration_engine.py`](file:///home/oluleke/aeg8-portal/backend/app/calibration_engine.py) must NOT be modified.
- **Programme Value Domain**: [`backend/app/programme_value.py`](file:///home/oluleke/aeg8-portal/backend/app/programme_value.py) remains frozen.
- **Database Models & Migrations**: No database tables or columns may be added or modified. Alembic migration head remains strictly at `0011`.

## Dependencies
This decision builds upon and strictly preserves the following architectural lineage:
- **[ADR-009](file:///home/oluleke/aeg8-portal/docs/adr/ADR-009-control-roi-vs-investment-analysis.md)**: *Control ROI vs. Investment Analysis* — separation of individual control evaluation from bundled investment portfolio analysis; rejection of naive additive control savings.
- **[ADR-010](file:///home/oluleke/aeg8-portal/docs/adr/ADR-010-insurance-capital-deferred.md)**: *Insurance & Capital Modelling Deferred* — mandatory gross-of-insurance labelling across all loss and risk reduction figures.
- **[ADR-014](file:///home/oluleke/aeg8-portal/docs/adr/ADR-014-reference-model-v1.md)**: *Risk Models Reference Model v1 Baselines* — authoritative baseline exposure parameters.
- **[ADR-015](file:///home/oluleke/aeg8-portal/docs/adr/ADR-015-residual-exposure-fraction.md)**: *Residual Exposure Fraction Terminology* — transient calibration adjustment factors.
- **[ADR-018](file:///home/oluleke/aeg8-portal/docs/adr/ADR-018-programme-value.md)**: *Programme Value: Modelled Financial Value of Cybersecurity as a Programme* — authoritative baseline risk reduction ($\Delta\text{EAL}$), gross-of-insurance bounds, and executive presentation precedent.

## Alternatives Considered
1. **Add-One-In Attribution**: Rejected. Evaluates controls in isolation against an uncontrolled baseline, creating massive double-counting (>175% of total risk reduction in defence-in-depth programmes).
2. **Shapley Value Attribution**: Rejected for MVP. Requires $2^N$ simulations (1,024 runs for 10 controls), imposing unacceptable ~7-minute CPU execution delays.
3. **Synthetic Currency Allocation ($S_i \times \Delta\text{EAL}$)**: Rejected. Fabricates artificial currency figures that contradict actual control removal impacts, confusing boards and failing risk audits.
4. **Database Persistence of Attribution Results**: Rejected. Unnecessary migration overhead and stale data risks for a deterministic derived view over immutable simulation state. In-memory LRU caching achieves sub-millisecond read times with zero database complexity.

## Future Work (Post-MVP)
The following capabilities are explicitly deferred and documented as future architectural enhancements:
1. **Micro-Level CRN Stream Isolation**: Refactoring `quantivis_core/simulation.py` to assign independent PRNG streams per scenario to eliminate stream divergence across alternative scenario calibrations.
2. **Formal Statistical Uncertainty Bounds**: Computing standard errors and confidence intervals across Monte Carlo trials for individual LOO deltas.
3. **Background Attribution Precomputation**: Asynchronously pre-warming the LRU cache upon `SimulationRun` completion to eliminate the ~4.2s cold start for first-time viewers.
4. **Prospective Portfolio Optimization**: Evaluating prospective investment bundles under budget constraints (QUAN-17 / QUAN-57).

## Acceptance Criteria & Implementation Contract
The implementation must be validated against the following contract:
1. **Zero Controls**: When no controls are implemented, returns `attribution_status = "no_active_controls"`, $\Delta\text{EAL} = 0$, all $S_i = \text{null}$, $I_{\text{prog}} = \text{null}$, and empty domain list without zero-division errors.
2. **Single Control**: When exactly 1 control is implemented and $\Delta\text{EAL} > 0$, yields $M_{\text{raw}, 1} = \Delta\text{EAL}$, $S_1 = 1.0$ (100%), and $I_{\text{prog}} = 0.0$ (0.0%).
3. **Multiple Controls**: Implemented control shares sum to $1.0 \pm 10^{-6}$ (100.0%) whenever $\sum M_{\text{eligible}} > 0$.
4. **Sub-Additivity Invariant**: On Reference Model v1, $\sum M_{\text{eligible}} < \Delta\text{EAL}$ and $I_{\text{prog}} > 0$.
5. **Allocation Identity Invariant**: $I_{\text{prog}} \equiv \Delta\text{EAL} - \sum M_{\text{eligible}, i}$ whenever $\Delta\text{EAL} > 0$.
6. **Negative Marginal Handling**: When $M_{\text{raw}, i} < 0$, $M_{\text{raw}, i}$ is preserved as a negative float, $M_{\text{eligible}, i} = 0.0$, $S_i = 0.0$, `marginal_status = "negative"`, and no statistical significance is asserted.
7. **Zero Programme Delta**: When $\Delta\text{EAL} == 0.0$, `attribution_status = "zero_programme_reduction"`, $S_i = \text{null}$, and $I_{\text{prog}} = \text{null}$.
8. **Negative Programme Delta**: When $\Delta\text{EAL} < 0.0$, `attribution_status = "negative_programme_reduction"`, $S_i = \text{null}$, and $I_{\text{prog}} = \text{null}$.
9. **No Simulation**: When unsimulated, returns HTTP 200 with `has_simulation = false` and null metrics.
10. **Deterministic Reproducibility**: Sequential identical requests return bit-for-bit identical floats under `seed=42`.
11. **Tenant Isolation**: Cross-tenant requests return HTTP 404 or 403.
12. **Role Authorization**: All standard read roles (`RISK_ANALYST`, `CISO`, `EXECUTIVE`, `ADMINISTRATOR`) can read the endpoint.
13. **Regression Safety**: All existing test suites across QUAN-53, QUAN-54, and QUAN-55 pass without deviation.
