# Quantivis Data Model

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

## 1. Purpose

This document describes the current Quantivis data model and the ownership boundaries of the principal persisted entities.

It is a **current data model reference**, not a proposal for future schema design. Historical schema proposals remain preserved in Documentation v0.1.

The model separates:

- organisation and user tenancy;
- assessment inputs;
- shared Knowledge Base reference data;
- organisation-specific calibration;
- Review Gate evidence;
- simulation results and provenance;
- actual security investment; and
- prospective decision analysis.

## 2. Core Ownership Model

At the highest level:

```text
Organisation
    │
    └── Assessment
          ├── Assessment Context
          ├── Risk Model Selections
          ├── Control Responses
          ├── Calibration
          ├── Review
          ├── Actual Security Investment
          └── Simulation Runs
                    └── Scenario Results
```

Shared reference data is held separately:

```text
Knowledge Base Version
    ├── Risk Models / Scenarios
    ├── Controls
    ├── FAIR Mapping Rules
    ├── Cascade / Correlation Structures
    └── Cost Benchmarks
```

The critical ownership distinction is:

> **Knowledge Base data is shared reference knowledge. Assessment and calibration data is organisation-specific.**

## 3. Organisation and Tenant Boundary

An organisation is the tenant boundary for customer data.

Assessment data, control responses, calibrated scenarios, simulation runs and actual security investments are associated with the relevant organisation/assessment and must not cross tenant boundaries.

Users belong to organisations through the application's membership/authorisation model. Backend authorisation is the security boundary; frontend role checks are not authoritative security controls.

## 4. Assessment

The `assessments` table represents an organisation's analytical assessment.

Principal fields include:

| Field | Purpose |
|---|---|
| `id` | Assessment identifier |
| `organisation_id` | Tenant ownership |
| `knowledge_base_version_id` | Knowledge Base version pinned to the assessment |
| `status` | Operational assessment state |
| `industry` | Organisation context |
| `country` | Organisation context |
| `annual_revenue` | Financial scale input |
| `employees` | Organisation scale input |
| `customer_count` | Organisation scale input |
| `business_units` | Context |
| `cloud_providers` | Technology context |
| `critical_applications` | Critical-system context |
| `critical_third_parties` | Third-party context |
| `regulatory_frameworks` | Regulatory context |
| `avg_revenue_per_day` | Business-impact input |
| `max_tolerable_outage_hours` | Business-impact input |
| `annual_cyber_budget` | Annual cybersecurity budget envelope |
| `created_by` | Assessment creator |
| `created_at` / `updated_at` | Lifecycle timestamps |

The current assessment model does not contain a separate assessment-name/title field.

### Assessment status

The operational lifecycle is:

```text
Draft → Calibrated → Approved
```

Simulation does not create a separate `simulated` assessment status. Simulation state is represented by `SimulationRun`.

## 5. Assessment Profile Governance

Current assessment profile fields have different governance semantics.

### Group A — Budget

`annual_cyber_budget` is the top-down annual cybersecurity budget envelope.

It can be edited without resetting calibration or approval.

### Group B — Operational Scale

The analytical scale inputs are:

- `annual_revenue`;
- `avg_revenue_per_day`;
- `max_tolerable_outage_hours`;
- `employees`; and
- `customer_count`.

These fields are editable before approval and hard-locked after approval to prevent silent analytical drift.

### Group C — Context Metadata

Context fields such as industry, country, business units, cloud providers, critical applications, third parties and regulatory frameworks may be edited without changing the approved analytical state.

## 6. Risk Model Selection

`assessment_risk_model_selections` is a real assessment-to-risk-model join table.

The current MVP selects every applicable risk model by default, but retaining the join table allows scenario-selection behaviour to evolve without requiring a new relationship structure.

## 7. Assessment Control Responses

`assessment_control_responses` records the organisation's control state for an assessment.

Principal fields are:

- `assessment_id`;
- `control_code`; and
- `maturity_level`.

These responses are inputs to calibration and prospective state construction.

They are not themselves financial results.

## 8. Incident History

`incident_history` contains organisation-specific historical incident evidence.

It is intentionally part of the Assessment domain rather than the shared Knowledge Base.

A record may include:

- incident date;
- description;
- related risk model;
- estimated loss; and
- source.

Incident History supports the separate backtesting/learning loop. It does not directly replace Monte Carlo simulation.

## 9. Knowledge Base

The Knowledge Base contains shared reference data.

Relevant entities include, depending on the current schema/version:

- Knowledge Base versions;
- risk models/scenarios;
- controls;
- FAIR mapping rules;
- cascade rules;
- correlation structures; and
- cost benchmark fields.

An assessment pins a Knowledge Base version at creation. The pinned version does not change automatically.

This protects reproducibility when shared Knowledge Base content changes later.

## 10. Calibration Data

The calibration subsystem contains organisation-specific analytical outputs.

### CalibratedScenario

`calibrated_scenarios` stores assessment-specific FAIR parameters for a calibrated risk model, including:

- TEF minimum / most-likely / maximum;
- vulnerability;
- primary loss minimum / most-likely / maximum;
- FX share where applicable;
- secondary probability;
- secondary loss minimum / most-likely / maximum; and
- confidence.

`sequence_number` preserves the scenario ordering used at calibration time.

### CalibratedCascadeRule

`calibrated_cascade_rules` stores assessment-specific cascade relationships and their organisation-specific uplift values.

### CalibratedCorrelation

`calibrated_correlations` stores assessment-specific scenario correlation coefficients.

### CalibrationAppliedRule

`calibration_applied_rules` records which specific FAIR mapping rule contributed to a calibrated parameter and whether the assessment answer was explicit or defaulted.

This is provenance for a calibration run, not a second calibration-factor store.

The residual exposure fraction remains a derived/transient calculation rather than an independently persisted calibration factor.

## 11. Review Gate Data

`calibration_reviews` records Review Gate decisions.

Principal fields include:

- assessment;
- reviewer;
- review status;
- review timestamp; and
- review notes.

Review notes are internal review information. They are not part of the general assessment-detail or executive reporting contract unless a separately approved API contract explicitly requires them.

Executive/audit views may expose approved signoff metadata such as:

- reviewer name; and
- review timestamp.

### Calibration Edit Log

`calibration_edit_log` provides field-level review edit history where populated.

It records the actor, timestamp, affected table/record/field and old/new values.

This should not be confused with a general-purpose application audit framework.

## 12. Simulation Runs

`simulation_runs` records execution of the authoritative Quantivis Core simulation.

Principal fields include:

| Field | Purpose |
|---|---|
| `assessment_id` | Assessment being simulated |
| `status` | pending / running / completed / failed |
| `trials` | Number of Monte Carlo trials |
| `seed` | Deterministic random seed |
| `correlated` | Whether correlation is enabled |
| `engine_version` | Quantivis Core version |
| `input_state_fingerprint` | Canonical analytical input fingerprint |
| `git_commit_sha` | Implementation identifier |
| `contract_version` | Analytical contract version |
| `knowledge_base_version_id` | Knowledge version used for the run |
| timestamps | Execution timing |
| `eal_mean` | Residual/current EAL mean |
| `eal_median` | Residual/current median |
| `p95` | Residual/current P95 |
| `p99` | Residual/current P99 |
| baseline fields | Baseline/inherent distribution metrics |

Loss metrics are gross of insurance recovery.

## 13. Simulation Scenario Results

`simulation_scenario_results` stores scenario-level outputs associated with a simulation run.

Current outputs include:

- mean;
- median;
- P95;
- P99;
- contribution percentage where applicable; and
- corresponding baseline scenario metrics.

These results support scenario-level reporting and analysis without requiring the frontend to rerun analytical calculations.

## 14. Analytical Provenance

The simulation record is the principal persisted anchor for execution provenance.

The provenance chain is:

```text
Assessment
    ↓
Inputs / Control Responses
    ↓
Pinned Knowledge Base Version
    ↓
Mapping / Calibration Rules
    ↓
Approved Calibration State
    ↓
Simulation Configuration
    ↓
Engine Version
    ↓
Implementation Git SHA
    ↓
Input-State Fingerprint
    ↓
Simulation Result
    ↓
Financial Synthesis
```

The fingerprint represents the canonical analytical state consumed by the simulation path.

SHA-256 is used as a computationally collision-resistant fingerprint mechanism; it is not treated as mathematically collision-free.

## 15. Actual Security Investment

`security_investments` contains granular assessment-scoped investment line items.

Principal fields include:

- `assessment_id`;
- `name`;
- `category`;
- `cost_type` (`OPEX` or `CAPEX`);
- `amount`;
- `currency`;
- `period_start`;
- `period_end`;
- `amortisation_years`;
- optional `control_code`;
- `is_reference_cost`;
- notes; and
- creation/audit metadata.

Current investment categories include:

- product licence;
- internal headcount;
- MSSP;
- professional services; and
- infrastructure.

### Actual versus reference

`is_reference_cost = false` represents actual organisational spend.

`is_reference_cost = true` represents a benchmark/reference figure and is excluded from verified actual financial accounting.

This distinction is important for Programme Value.

## 16. CAPEX and OPEX Semantics

### OPEX

OPEX represents recurring expenditure and requires a defined period.

Annualisation uses the defined 365.25-day convention:

```text
Annualised OPEX
= Amount × 365.25 ÷ elapsed days
```

`period_end` is exclusive.

### CAPEX

CAPEX represents a one-time expenditure and requires an explicit amortisation period.

```text
Annualised CAPEX
= Amount ÷ Amortisation Years
```

The amortisation period is not silently defaulted by the system.

## 17. Programme Value Data Boundary

Programme Value is calculated from authoritative simulation results and actual investment data.

Conceptually:

```text
Baseline EAL
    −
Residual EAL
    =
Estimated Financial Risk Reduction
```

and:

```text
Estimated Financial Risk Reduction
    −
Annualised Actual Security Investment
    =
Modelled Net Programme Value
```

Programme Value is therefore a synthesis of simulation and actual investment data, not a separate risk engine.

## 18. Prospective Decision Data Boundary

Prospective Investment Analysis is deliberately different from actual investment accounting.

Prospective controls and costs are evaluated transiently.

The prospective path is:

```text
Current Residual State
       ↓
Proposed Controls
       ↓
Unified Future State
       ↓
One Simulation
       ↓
Future Risk
       ↓
Prospective Cost
       ↓
Decision Metrics
```

A prospective proposal does not automatically create a `SecurityInvestment` record.

This prevents hypothetical expenditure from contaminating realised Programme Value.

## 19. Prospective Cost Provenance

Prospective cost may come from:

- Knowledge Base benchmark;
- customer override;
- vendor quote; or
- historical reference.

The source context must remain identifiable.

Where a Knowledge Base benchmark is overridden, the resulting provenance should distinguish the benchmark from the adjusted value.

Prospective costs are transient and do not become actual accounting records merely because a What-If analysis is run.

## 20. Legacy / Non-Authoritative Persisted Structures

The current database schema contains some structures that originated in earlier architecture phases, including persisted decision-analysis/reporting tables.

Their physical existence does not automatically make them the authoritative current runtime path.

In particular:

- current Investment Analysis uses the QUAN-62/63/64 prospective orchestration rather than relying on the old persisted bundle model;
- current executive reporting is assembled from authoritative analytical services and does not require persisted report documents;
- historical tables should not be treated as permission to introduce a second analytical path.

Any future removal or migration of such structures must be handled as a deliberate schema change with the appropriate review and migration discipline.

## 21. Data Model Rules

The following rules are architectural boundaries:

1. Tenant-owned analytical data must remain organisation-scoped.
2. Knowledge Base data is shared reference knowledge, not customer calibration.
3. Assessment status is not simulation status.
4. Approved calibration is the authoritative input state for normal residual simulation.
5. Actual investment and prospective cost are separate domains of meaning.
6. Reference investment costs do not enter verified actual Programme Value accounting.
7. Prospective analysis must not mutate actual investment records.
8. A portfolio proposal is represented analytically as one future state and one simulation.
9. Provenance belongs with the analytical execution result.
10. Historical schema structures must not be mistaken for current runtime architecture.
11. The frontend does not become a second data or analytical layer by deriving financial/risk metrics from raw records.
12. Changes to analytical meaning require corresponding methodology, ADR and regression review where applicable.

## 22. Relationship to Other Documentation

This document should be read alongside:

- `docs/ARCHITECTURE.md` — how the system is structured;
- `docs/METHODOLOGY.md` — how Quantivis reasons about risk and value;
- `docs/DECISIONS.md` — chronological decision index;
- `docs/adr/` — canonical architectural decisions; and
- `README.md` — product and developer entry point.

The database schema and implementation remain authoritative for exact physical column definitions. This document provides the architectural meaning and ownership boundaries of those structures.
