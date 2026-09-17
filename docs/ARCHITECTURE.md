# Quantivis Architecture

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

## 1. Overview

Quantivis is a cyber risk quantification platform built around the FAIR methodology. Its purpose is to translate an organisation's cyber risk profile, security controls and security investment into a financially understandable view of inherent risk, residual risk, estimated financial risk reduction, security programme investment, programme value, control contribution, prospective investment decisions and executive reporting.

> **Quantivis should measure the financial value of cybersecurity as a programme.**

Quantivis is implemented as a modular monolith. The architecture favours clear domain boundaries and replaceable components over premature distribution or service fragmentation.

## 2. Architectural Principles

1. Model before dashboard.
2. Evidence before assertion.
3. Knowledge is versioned.
4. Calibration is inspectable.
5. Review precedes simulation.
6. Reproducibility matters.
7. Avoid double counting.
8. Do not claim causality where the model only supports contribution.
9. Financial reporting is gross of insurance recovery.
10. The frontend presents authoritative analytical results; it does not recreate them.
11. Quantivis has one authoritative risk engine.
12. A portfolio of proposed controls is evaluated as one unified future state, not by adding individual control results.
13. Actual security investment accounting is separate from prospective investment analysis.
14. Analytical provenance is part of the result.
15. Prefer the simplest architecture that comfortably supports the next stage of the product.

## 3. System Architecture

```text
Assessment
    ↓
Knowledge Base
    ↓
Calibration Engine
    ↓
Review Gate
    ↓
Quantivis Core
    ↓
┌───────────────────────────────┐
│ Programme Value               │
│ Control Contribution          │
│ Simulation Results            │
└───────────────┬───────────────┘
                ↓
Decision Analytics
    ├── Prospective Risk
    ├── Prospective Cost
    ├── Investment Analysis
    ├── Budget Headroom
    └── What-If
                ↓
Executive Reporting
```

Analytical provenance and runtime protection operate across the analytical execution path.

## 4. Assessment Module

The Assessment Module represents the organisation being analysed. It contains the organisation-specific context required to construct and interpret the risk model, including financial scale, revenue, employees, customer population, outage tolerance, industry, country, business units, cloud environment, critical applications, third parties, regulatory context, controls, control maturity and security investment.

Assessment data is organisation-scoped.

### Assessment lifecycle

The operational assessment states are:

```text
Draft → Calibrated → Approved
```

Simulation does not introduce a separate `simulated` assessment state. Simulation executions are represented through `SimulationRun` records and their analytical results.

## 5. Knowledge Base

The Knowledge Base contains shared reference knowledge used to construct risk models, including risk scenarios, controls, FAIR reference values, control-to-risk mapping rules, cascade structures, correlation structures, regulatory/reference information and cost benchmarks.

Knowledge Base content is organisation-agnostic. It provides reference structure and defaults; it does not contain an individual customer's calibrated risk.

Knowledge Base content is versioned so analytical results can identify the knowledge version used to produce them.

## 6. Calibration Engine

The Calibration Engine converts reference knowledge into organisation-specific analytical assumptions. It may adjust FAIR parameters, control-related residual exposure fractions, cascade/correlation magnitude and other organisation-specific modelling assumptions.

The boundary is:

```text
Knowledge Base = reference structure and defaults
Calibration    = organisation-specific magnitude
Quantivis Core = simulation
```

The same analytical value must not be calibrated twice.

## 7. Review Gate

The Review Gate is an explicit execution boundary. Calibrated assumptions are generated, presented for review/editing, and approved by an authorised user before entering the authoritative simulation workflow.

This ensures model assumptions are inspectable rather than hidden inside the calculation engine.

## 8. Quantivis Core

`quantivis_core` is the authoritative FAIR-based Monte Carlo simulation engine. It performs frequency and loss-magnitude modelling and incorporates vulnerability, cascades, correlation, probability distributions and simulation configuration.

The application layer orchestrates the engine but does not create a competing risk engine.

### Deterministic execution

The canonical regression configuration uses:

```text
Seed:        42
Trials:      10,000
Correlation: enabled
```

Golden regression contracts establish deterministic analytical anchors without making expected-output fixtures part of production runtime logic.

## 9. Baseline and Residual Risk

### Baseline / Inherent Risk

The reference state before the organisation's current security programme is applied. It is constructed from Reference Model v1 and the corresponding Knowledge Base scenarios, cascade and correlation structures.

### Residual Risk

The organisation-specific state after approved controls and calibrated assumptions are applied.

```text
Baseline exposure
       ↓
Current security programme
       ↓
Residual exposure
```

The primary financial comparison is:

```text
Estimated Financial Risk Reduction
= Baseline EAL − Residual EAL
```

This is modelled financial risk reduction, not historical cash savings.

## 10. Programme Value

Programme Value answers:

> **What has our security programme achieved?**

Core measures are:

```text
Estimated Financial Risk Reduction
= Baseline EAL − Residual EAL

Modelled Net Programme Value
= Estimated Financial Risk Reduction
− Annualised Actual Security Investment

Cost Effectiveness
= Estimated Financial Risk Reduction
÷ Annualised Actual Security Investment
```

Actual CAPEX and OPEX are annualised according to their defined financial semantics. Results are reported gross of insurance recovery. Negative results are preserved rather than hidden or clamped. Investment-dependent metrics are null when there is no valid investment denominator.

## 11. Control Contribution

Quantivis does not claim that a particular control caused a specific amount of financial risk reduction. Control Contribution uses marginal Leave-One-Out analysis to estimate **Relative Contribution**.

Conceptually:

```text
Full controlled state
        │
        ├── remove Control A → simulate
        ├── remove Control B → simulate
        ├── remove Control C → simulate
        └── ...
```

For a control:

```text
Marginal Impact
= EAL without control − EAL with control
```

Contribution is normalised among eligible controls. Individual contributions are not expected to sum to total programme risk reduction because controls interact. The remaining non-additive amount is represented as the programme interaction effect.

## 12. Actual Security Investment

`SecurityInvestment` records assessment-scoped financial facts such as product licences, internal headcount, MSSP, professional services and infrastructure.

Investment may represent actual expenditure or reference/benchmark information. Reference costs do not enter verified actual financial accounting.

CAPEX and OPEX have different annualisation semantics.

Actual investment contributes to realised Programme Value and is not silently reused as prospective expenditure.

## 13. Prospective Investment Analysis

Prospective Investment Analysis answers:

> **What would happen if we changed the security programme?**

```text
Current Residual State
        ↓
Proposed Control / Controls
        ↓
Future Security State
        ↓
Future Risk Simulation
        ↓
Estimated Financial Risk Reduction
        ↓
Prospective Cost
        ↓
Modelled Net Benefit
        ↓
Cost Effectiveness
        ↓
Budget Impact
```

Prospective analysis is transient and does not automatically create actual `SecurityInvestment` records.

## 14. Prospective Risk Orchestration

Single-control and portfolio analysis use the same prospective risk orchestration path.

For a proposed portfolio, all proposed controls are applied to one unified future security state and evaluated with one simulation. Quantivis does not calculate portfolio value by summing individual control ΔEAL results.

The prospective risk engine reuses Quantivis Core. There is no second risk engine.

## 15. Prospective Cost

Prospective costs are separate from actual financial accounting. Cost information may originate from a Knowledge Base benchmark, customer override, vendor quote or historical reference.

Cost provenance remains visible. A Knowledge Base benchmark may provide a suggested/default value; an authorised user may override it, with provenance distinguishing the benchmark from the adjusted value.

Prospective costs remain transient until actual investment is recorded separately.

## 16. Investment Decision Synthesis

Investment Analysis combines prospective risk and prospective cost.

Core outputs include current residual risk, future/projected risk, Estimated Financial Risk Reduction, prospective annualised cost, Modelled Net Benefit, Cost Effectiveness, annual cyber budget, committed actual spend, remaining budget headroom, prospective budget surplus/deficit and breakeven / Maximum Justifiable Expenditure.

Budget semantics are distinct:

```text
Remaining Budget Headroom
= Annual Cyber Budget
− Committed Actual Annualised Spend

Prospective Budget Surplus / Deficit
= Remaining Budget Headroom
− Prospective Cost

Maximum Justifiable Expenditure / Breakeven
= Estimated Financial Risk Reduction
```

Budget headroom is therefore not the same thing as economic value.

## 17. Executive Reporting

Executive Reporting is a presentation and export layer. It consumes authoritative outputs from Programme Value, Simulation Reader, Control Contribution, Investment Analysis and Provenance.

It does not independently recreate analytical calculations.

The executive narrative distinguishes:

### Retrospective

> What has our security programme achieved?

from:

### Prospective

> What could a proposed investment change?

The report may include baseline exposure, residual exposure, Estimated Financial Risk Reduction, actual security investment, Modelled Net Programme Value, Cost Effectiveness, control contribution, significant risk scenarios, budget/headroom, prospective What-If analysis, approval/signoff evidence and analytical provenance.

MVP output mechanisms include browser print / Save as PDF, structured JSON and RFC 4180 CSV. Generated reports are not persisted as a separate analytical result.

## 18. Analytical Provenance

Every authoritative analytical result should be traceable to the state from which it was produced.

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

Current analytical provenance includes Knowledge Base version, engine version, contract version, implementation Git SHA, canonical input-state fingerprint and simulation configuration.

The input-state fingerprint is generated from the canonical analytical state consumed by the simulation path. SHA-256 is treated as computationally collision-resistant, not mathematically collision-free.

## 19. Runtime Protection

Quantivis protects expensive analytical operations with process-wide simulation locking, simulation and What-If rate limits, user- and organisation-level quotas, atomic quota evaluation, bounded in-memory state, stale-lock protection and fail-closed key-cardinality protection.

The provider boundary is designed so the underlying mechanism can later be replaced with distributed infrastructure without changing analytical business logic.

## 20. Learning Loop

Incident History is organisation-specific assessment data and does not belong in the shared Knowledge Library.

```text
Incident History
       ↓
Backtest
       ↓
Calibration / Model Improvement
       ↓
Future Assessments
```

Backtesting is distinct from normal runtime simulation.

## 21. Security and Tenant Boundaries

Organisation-scoped data is isolated through tenant-aware application boundaries. Authorisation is enforced by the backend. Frontend role checks are presentation conveniences, not security boundaries.

Analytical endpoints preserve authentication, authorisation, tenant isolation and assessment ownership boundaries.

## 22. Deployment Architecture

Quantivis follows a modular-monolith deployment model:

```text
Frontend
   ↓
API
   ↓
PostgreSQL
```

The analytical engine is integrated into the backend application boundary. Docker Compose is used for deployment.

The architecture is intentionally not split into microservices unless a genuine operational or architectural requirement emerges.

## 23. Testing and Verification

Quantivis treats tests as part of the analytical architecture.

Verification distinguishes:

- **Implemented** — code exists;
- **Tested** — automated tests pass;
- **Verified** — behaviour has been independently checked;
- **Architecturally Accepted** — architecture review is complete;
- **Closed** — implementation, verification and merge requirements are satisfied.

Evidence priority is:

```text
Code exists
    ↓
Unit tests
    ↓
Integration tests
    ↓
Real DB/API path
    ↓
Mathematical expected result
    ↓
Reproducibility
    ↓
Actual commit / remote merge evidence
```

Golden regression contracts provide deterministic analytical anchors.

## 24. Architectural Boundaries

| Boundary | Rule |
|---|---|
| Knowledge Base → Calibration | Knowledge provides reference values; calibration provides organisation-specific magnitude |
| Calibration → Core | Approved calibration precedes simulation |
| Core → Programme Value | Programme Value consumes authoritative simulation results |
| Core → Control Contribution | Attribution uses marginal simulations and preserves interaction effects |
| Actual Investment → Programme Value | Actual spend contributes to realised programme value |
| Prospective Cost → Actual Investment | Prospective costs do not automatically become actual spend |
| Prospective Risk → Investment Analysis | Investment Analysis consumes prospective risk; it does not create another risk engine |
| Backend → Frontend | Backend owns analytical calculations; frontend formats/displays |
| Simulation → Provenance | Analytical execution carries version and input-state provenance |
| Incident History → Knowledge Base | Customer incidents remain organisation-specific |
| ADR → Implementation | Architectural decisions govern implementation; implementation does not silently redefine architecture |

## 25. Current Architectural Position

Quantivis is evolving from a cyber risk calculation tool into a financial decision-support platform for cybersecurity leadership.

```text
Cyber Risk
    ↓
Financial Exposure
    ↓
Security Programme
    ↓
Programme Value
    ↓
Control Contribution
    ↓
Investment Decision
    ↓
Executive Evidence
```

The architecture prioritises financial interpretability, traceability, reproducibility and decision usefulness while preserving the FAIR-based modelling discipline.

## 26. Documentation Governance

This document is the current high-level architecture synthesis. It does not replace or modify the architectural decision records in `docs/adr/`.

Architectural decisions are recorded in ADRs. This document describes the current implemented architecture resulting from those decisions.

Historical documentation snapshots are preserved under `docs/versions/` and must not be treated as current architectural guidance.
