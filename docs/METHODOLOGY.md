# Quantivis Methodology

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

## 1. Purpose

Quantivis is a cyber risk quantification platform built around the FAIR methodology. Its methodological purpose is to express cyber risk in financial terms and to connect that risk to the security programme that manages it.

The central product question is:

> **What is the financial value of our cybersecurity programme?**

Quantivis therefore separates four related analytical questions:

1. What is the organisation's inherent cyber risk?
2. What residual risk remains after the current security programme?
3. What financial risk reduction is represented by that programme, and what did it cost?
4. What could change if the organisation made a prospective security investment?

These questions use the same authoritative risk engine but have different accounting and interpretation boundaries.

## 2. FAIR Basis

Quantivis uses FAIR concepts to model cyber loss through frequency and magnitude rather than treating vulnerability counts, control counts or severity labels as financial loss in themselves.

At a high level, a scenario is represented through factors such as:

- Threat Event Frequency (TEF);
- Vulnerability;
- Loss Event Frequency (LEF); and
- Loss Magnitude (LM).

The simulation combines these factors with the configured cascade, correlation and financial-loss structures to produce a distribution of modelled loss outcomes.

Quantivis does not equate a vulnerability count, CVE count or remediation count directly with financial loss. Any financial interpretation requires the corresponding threat, frequency, vulnerability and loss context represented by the risk model.

## 3. Reference Model and Knowledge

The Knowledge Base provides organisation-agnostic reference knowledge, including risk scenarios, controls, FAIR reference values, mapping rules, cascade structures, correlation structures and cost benchmarks.

The Reference Model v1 provides the baseline analytical structure used to establish inherent risk.

The Knowledge Base is versioned. An assessment pins its Knowledge Base version, and a simulation run records the Knowledge Base version used for that execution so the analytical state remains reproducible.

Knowledge provides the reference structure. It does not represent an individual customer's final calibrated risk.

## 4. Calibration

Calibration converts reference knowledge into organisation-specific analytical assumptions.

The conceptual boundary is:

```text
Knowledge Base
    = reference structure and defaults

Calibration
    = organisation-specific magnitude

Quantivis Core
    = simulation
```

Control maturity and other assessment inputs can change the resulting calibrated parameters through the configured mapping rules.

Calibration outputs are persisted as assessment-scoped data. This allows the approved analytical state to be reviewed and reproduced rather than recalculated from an uncontrolled set of current inputs.

The same analytical adjustment must not be applied twice. In particular, prospective risk construction must begin from the defined baseline/reference state and apply the complete proposed maturity state once; it must not apply already-calibrated residual adjustments a second time.

## 5. Review Gate

Calibration is not considered ready for authoritative simulation merely because a calculation has been produced.

The Review Gate exists so authorised users can inspect and approve the calibrated analytical assumptions.

The intended sequence is:

```text
Assessment inputs
      ↓
Calibration
      ↓
Review / edit
      ↓
Approval
      ↓
Authoritative simulation
```

Approval is therefore an analytical governance boundary, not simply a user-interface status.

Operational assessment states are `draft`, `calibrated` and `approved`. Simulation execution is represented separately by `SimulationRun`.

## 6. Inherent / Baseline Risk

Baseline risk represents the reference state before the organisation's current security programme is applied.

Quantivis constructs baseline exposure using the Reference Model v1 and the relevant Knowledge Base scenarios, cascades and correlations.

The baseline produces a loss distribution from which Quantivis derives measures such as:

- Expected Annual Loss (EAL) mean;
- median loss;
- P95 loss; and
- P99 loss.

The baseline is not a prediction that the organisation will actually experience the median, P95 or P99 amount. These are points or statistics of the modelled distribution.

## 7. Residual Risk

Residual risk represents the organisation-specific state after its approved controls and calibrated assumptions are applied.

The conceptual comparison is:

```text
Baseline / inherent exposure
          ↓
Current security programme
          ↓
Residual exposure
```

The same authoritative Monte Carlo engine is used to evaluate the risk distribution.

## 8. Monte Carlo Simulation

Quantivis uses Monte Carlo simulation to represent uncertainty in frequency, vulnerability, loss magnitude and related model inputs.

The canonical regression configuration is:

```text
Seed:         42
Trials:       10,000
Correlation:  enabled
```

The seed and configuration form part of analytical provenance.

Deterministic execution is important for regression and reproducibility. It does not imply that the underlying cyber-risk model is certain; it means the same defined computational state can be reproduced.

### Common random-number alignment

Quantivis uses deterministic paired execution and aligned systemic inputs for baseline/residual comparisons. The architecture does **not** claim strict micro-level random-stream equivalence across every Leave-One-Out execution because dynamic event generation can consume different numbers of random draws.

This distinction is deliberate and is documented by the golden regression contract.

## 9. Financial Risk Reduction

The primary retrospective financial comparison is:

```text
Estimated Financial Risk Reduction
= Baseline EAL − Residual EAL
```

This is a modelled measure of financial risk reduction.

It must not be described as:

- money saved;
- savings;
- cash saved; or
- avoided loss,

unless a separate methodology explicitly supports that historical claim.

Quantivis reports these loss figures gross of insurance recovery.

## 10. Programme Value

Programme Value connects modelled financial risk reduction with actual security investment.

### Annualised investment

Actual security investment is separated into CAPEX and OPEX.

For OPEX, the annualised amount is based on the recorded amount and elapsed period using the defined 365.25-day annualisation convention, with `period_end` treated as exclusive.

For CAPEX, the annualised equivalent is:

```text
Annualised CAPEX
= Amount ÷ Amortisation Years
```

Actual annualised investment is the sum of annualised OPEX and annualised CAPEX.

### Modelled Net Programme Value

```text
Modelled Net Programme Value
= Estimated Financial Risk Reduction
− Annualised Actual Security Investment
```

### Cost Effectiveness

```text
Cost Effectiveness
= Estimated Financial Risk Reduction
÷ Annualised Actual Security Investment
```

These are modelled programme metrics. They are not accounting profit measures.

If there is no valid actual investment denominator, investment-dependent metrics are represented as undefined/null rather than by an artificial zero or infinite result.

Negative results are preserved.

## 11. Control Contribution

Quantivis distinguishes **contribution** from **causation**.

A control contribution analysis asks what changes in the modelled result when one control is removed while the other controls remain in place.

For a control:

```text
Marginal Impact
= EAL without the control
− EAL with the control
```

The resulting marginal effects are used to calculate Relative Contribution among eligible controls.

Because controls can interact, contribution is not assumed to be additive.

The difference between total programme-level financial risk reduction and the sum of eligible marginal contributions is represented as the interaction effect.

This means a contribution percentage should be read as:

> **Relative Contribution within the evaluated programme state**

not:

> **financial risk reduction caused by the control**.

## 12. Avoiding Double Counting

Quantivis deliberately avoids adding independent control savings together.

For controls operating within a common risk stage, their residual effects compound rather than simply adding as percentages.

Conceptually, where `REF_k` is the residual exposure fraction for control `k`:

```text
REF_k       = 1 − E_k
REF_bundle  = product(REF_k)
P_post      = P_base × REF_bundle
```

For example, 50% efficacy followed by 40% efficacy produces a combined residual fraction of:

```text
0.50 × 0.60 = 0.30
```

which represents a 70% combined reduction, not 90%.

Across different FAIR stages, effects apply to their appropriate parameters. Prevention effects can reduce the expected value available to downstream response controls.

Portfolio decisions therefore require a unified future state rather than arithmetic addition of independent control results.

## 13. Prospective Risk

Prospective analysis answers:

> **What would happen if the organisation changed its security programme?**

The analytical sequence is:

```text
Current approved residual state
        ↓
Proposed control maturity state
        ↓
Future security state
        ↓
One authoritative Monte Carlo simulation
        ↓
Future loss distribution
```

For a multi-control proposal, all proposed controls are applied to one unified future state and evaluated with one simulation.

The resulting prospective Estimated Financial Risk Reduction is the difference between the current residual state and the unified future state.

It is not the sum of separate single-control ΔEAL results.

## 14. Prospective Cost and Investment Analysis

Prospective cost is deliberately separate from actual accounting.

A prospective cost may originate from:

- a Knowledge Base benchmark;
- a customer override;
- a vendor quote; or
- a historical reference.

The source and any override must remain identifiable.

Prospective costs are transient and do not automatically create actual `SecurityInvestment` records.

Investment Analysis combines prospective risk and prospective cost to provide decision measures including:

- projected/future risk;
- Estimated Financial Risk Reduction;
- prospective annualised cost;
- Modelled Net Benefit;
- Cost Effectiveness;
- remaining budget headroom;
- prospective budget surplus/deficit; and
- breakeven / Maximum Justifiable Expenditure.

### Modelled Net Benefit

```text
Modelled Net Benefit
= Estimated Financial Risk Reduction
− Prospective Annualised Cost
```

### Budget semantics

```text
Remaining Budget Headroom
= Annual Cyber Budget
− Committed Actual Annualised Spend

Prospective Budget Surplus / Deficit
= Remaining Budget Headroom
− Prospective Cost

Breakeven / Maximum Justifiable Expenditure
= Estimated Financial Risk Reduction
```

These quantities answer different questions and must not be conflated.

## 15. Insurance Boundary

Quantivis reports financial loss figures gross of insurance recovery.

Insurance is therefore not subtracted from EAL, Estimated Financial Risk Reduction, Programme Value or prospective decision metrics within the current methodology.

This creates a consistent gross-risk basis for comparison.

## 16. Currency Boundary

The authoritative executive reporting basis for current Programme Value is NGN.

Foreign-currency investment remains identifiable in the investment record and is not silently converted into NGN without an approved FX methodology.

Prospective cost analysis follows the same principle: currency must be explicit, and an unsupported conversion must not be invented.

## 17. Provenance and Reproducibility

Analytical provenance is part of the result.

The conceptual chain is:

```text
Assessment
    ↓
Inputs / Control Responses
    ↓
Knowledge Base Version
    ↓
Mapping / Calibration Rules
    ↓
Approved Calibration State
    ↓
Simulation Configuration
    ↓
Engine Version
    ↓
Implementation Identifier
    ↓
Input-State Fingerprint
    ↓
Simulation Result
    ↓
Financial Synthesis
```

The current provenance contract records, as applicable:

- Knowledge Base version;
- engine version;
- contract version;
- implementation Git SHA;
- input-state fingerprint; and
- simulation configuration.

The input-state fingerprint is calculated from the canonical analytical state consumed by the simulation. SHA-256 is treated as computationally collision-resistant, not mathematically collision-free.

## 18. Golden Regression

Golden regression contracts protect the numerical and structural behaviour of the methodology.

The regression contract includes authoritative baseline/residual and prospective cases, together with mathematical invariants such as:

```text
ΔEAL = Baseline EAL − Residual EAL

Net Programme Value
= ΔEAL − Annualised Actual Investment

Net Benefit
= Prospective ΔEAL − Prospective Cost
```

The tolerance policy distinguishes structural exactness from numerical and accounting tolerances.

Expected-output fixtures are test assets. Production runtime does not load them or regenerate them automatically.

Analytical-output changes require explicit regression review and appropriate versioning/re-anchoring.

## 19. Epistemic Boundaries

Quantivis distinguishes modelled evidence from claims that require additional evidence.

### Quantivis can directly model

- probability/frequency distributions defined by the risk model;
- loss magnitude distributions;
- baseline and residual EAL;
- percentiles such as P95 and P99;
- modelled financial risk reduction;
- relative control contribution;
- actual investment annualisation;
- modelled programme value;
- prospective risk and cost; and
- budget impact.

### Quantivis should not infer without additional methodology/evidence

- that a vulnerability count equals a financial loss amount;
- that remediation produced a realised cash saving;
- that one control alone caused the entire observed risk reduction;
- that an investment will definitely prevent a future incident;
- that an insurance recovery changes the gross-risk figures; or
- that a modelled percentile is a guaranteed loss ceiling.

The product is intended to make these distinctions visible rather than hide uncertainty behind false precision.

## 20. Learning Loop

Incident History is organisation-specific evidence.

The learning loop is:

```text
Incident History
       ↓
Backtest
       ↓
Calibration / Model Improvement
       ↓
Future Assessments
```

Backtesting is separate from normal runtime simulation. It is used to evaluate and improve the model rather than replacing the authoritative simulation engine.

## 21. Methodology Governance

Methodological changes must preserve traceability.

A change that can alter numerical outputs requires appropriate analytical regression review and versioning. A documentation change must not silently redefine an existing analytical contract.

Where an architectural or methodological decision changes, the relevant ADR and current methodology documentation must be reconciled.

The objective is not to eliminate uncertainty. It is to make assumptions, evidence, calculations, limitations and changes inspectable.
