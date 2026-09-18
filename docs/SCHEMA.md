# Quantivis MVP — Database Schema Reference

**Documentation Version:** 1.0  
**Status:** Current  
**Alembic Migration Head:** `0012` (`0012_simulation_provenance.py`)  
**Last Updated:** September 2026

This document is the authoritative database schema reference for Quantivis v1.0. It describes all persistent tables, column definitions, constraints, and epistemic boundaries implemented across Alembic migrations `0001` through `0012`.

---

## Architectural Principles & Boundaries

1. **Tenant Isolation:** Every customer-owned entity is scoped by `organisation_id` (or child foreign key to an assessment). Backend authorization is the authoritative security boundary (ADR-008).
2. **Knowledge vs. Calibration:** Knowledge Base content is shared reference knowledge; Assessment and Calibration data is organization-specific (ADR-002, ADR-004, ADR-011).
3. **Implemented ≠ Tested ≠ Verified ≠ Released:** The existence of a column or table in the schema defines physical persistence; it does not imply that historical records contain data introduced in later migrations. Specifically, historical `SimulationRun` records created prior to migration `0012` retain `NULL` across all provenance columns.
4. **Actual Ledger vs. Prospective What-If:** `security_investments` is the authoritative persistent ledger of actual organizational expenditure. Prospective What-If analysis is transient and in-memory; it never inserts or mutates rows in the persistent investment ledger.
5. **No Independent Persistence for Derived Analytics:** Programme Value, Leave-One-Out Control Contribution, and Budget Headroom are derived dynamic calculations over immutable simulation and investment states, not independently persisted database records.
6. **Legacy Schema Demarcation:** Physical tables created during early milestone scaffolding that have been superseded in runtime architecture remain in the database for migration stability, but are explicitly non-authoritative.

---

## 1. Identity & Organisation (Migrations 0001, 0007)

```
organisations
  id                  uuid (pk)
  name                varchar(255) not null
  industry            varchar(255) nullable
  country             varchar(255) nullable
  created_at          timestamp with time zone not null

users
  id                  uuid (pk)
  email               varchar(320) unique, not null, indexed
  full_name           varchar(255) nullable
  hashed_password     varchar(255) not null
  is_active           boolean not null (default true)
  created_at          timestamp with time zone not null

organisation_memberships
  id                  uuid (pk)
  user_id             uuid (fk -> users.id) not null
  organisation_id     uuid (fk -> organisations.id) not null
  role                enum ('executive', 'ciso', 'risk_analyst', 'administrator') not null
  created_at          timestamp with time zone not null

organisation_invitations   (QUAN-45, Migration 0007)
  id                  uuid (pk)
  organisation_id     uuid (fk -> organisations.id) not null
  email               varchar(320) not null
  role                enum ('executive', 'ciso', 'risk_analyst', 'administrator') not null
  token_hash          varchar(64) unique, not null, indexed (SHA-256 hex digest)
  invited_by          uuid (fk -> users.id) not null
  created_at          timestamp with time zone not null
  expires_at          timestamp with time zone not null
  accepted_at         timestamp with time zone nullable
  accepted_by         uuid (fk -> users.id) nullable
```

---

## 2. Knowledge Base — Versioned Reference Data (Migrations 0002, 0003, 0004, 0005, 0006, 0008)

Shared reference knowledge is organization-agnostic. Assessments pin to a specific `KnowledgeBaseVersion` at creation and do not automatically float to newer versions (ADR-011).

```
knowledge_base_versions
  id                  uuid (pk)
  label               varchar(20) unique, not null (e.g. "v1.0")
  released_at         timestamp with time zone not null
  is_current          boolean not null (default false)
  changelog           text nullable
  -- Reference Model v1 FX Assumptions (Migration 0006, ADR-016)
  fx_min              numeric nullable
  fx_ml               numeric nullable
  fx_max              numeric nullable
  base_fx             numeric nullable

risk_models
  id                          uuid (pk)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  code                        varchar(100) not null (e.g. "ransomware")
  name                        varchar(255) not null
  description                 text nullable
  sequence_number             integer not null  -- Ordering contract (see below)
  -- Reference Model v1 Inherent Baseline Parameters (Migration 0003)
  baseline_tef_min            numeric nullable
  baseline_tef_ml             numeric nullable
  baseline_tef_max            numeric nullable
  baseline_vulnerability      numeric nullable
  baseline_primary_loss_min   numeric nullable
  baseline_primary_loss_ml    numeric nullable
  baseline_primary_loss_max   numeric nullable
  baseline_fx_share           numeric nullable
  baseline_secondary_prob     numeric nullable
  baseline_secondary_loss_min numeric nullable
  baseline_secondary_loss_ml  numeric nullable
  baseline_secondary_loss_max numeric nullable
  baseline_confidence         varchar(50) nullable  (Migration 0005)

controls
  id                          uuid (pk)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  code                        varchar(100) not null (e.g. "mfa", "edr")
  name                        varchar(255) not null
  description                 text nullable
  category                    varchar(100) nullable (e.g. "access_control")
  typical_impl_cost_min/_ml/_max  numeric nullable
  typical_oper_cost_min/_ml/_max  numeric nullable

fair_mapping_rules
  id                          uuid (pk)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  control_code                varchar(100) not null
  maturity_level              varchar(20) not null ('not_implemented', 'basic', 'intermediate', 'advanced')
  target_parameter            varchar(50) not null ('vulnerability', 'tef')
  adjustment_type             varchar(20) not null ('multiplier', 'absolute')
  adjustment_value            numeric not null
  rationale                   text not null (audit defensibility)
  source_citation             varchar(500) not null (e.g. "Verizon DBIR", "CIS Controls")
  basis                       varchar(30) not null ('cited_research', 'modelling_judgment') (Migration 0004)
  tier_description            text not null (reviewer-facing guidance) (Migration 0008)

fair_mapping_rule_applicability   (QUAN-13, Migration 0004)
  id                          uuid (pk)
  fair_mapping_rule_id        uuid (fk -> fair_mapping_rules.id, ondelete CASCADE) not null
  risk_model_id               uuid (fk -> risk_models.id, ondelete CASCADE) not null, indexed
  unique (fair_mapping_rule_id, risk_model_id)

cascade_rule_defaults         (ADR-004 — structure & defaults only)
  id                          uuid (pk)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  trigger_risk_model_id       uuid (fk -> risk_models.id) not null
  affected_risk_model_id      uuid (fk -> risk_models.id) not null
  default_uplift_min          numeric not null
  default_uplift_max          numeric not null
  sequence_number             integer not null  -- Ordering contract

correlation_defaults          (ADR-004 — structure & defaults only)
  id                          uuid (pk)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  risk_model_a_id             uuid (fk -> risk_models.id) not null
  risk_model_b_id             uuid (fk -> risk_models.id) not null
  default_coefficient_min     numeric not null
  default_coefficient_max     numeric not null
```

### Ordering Contract
`risk_models.sequence_number` and `cascade_rule_defaults.sequence_number` define the canonical execution sequence for the Monte Carlo engine. Because pseudo-random draws are data-dependent, all database queries feeding `quantivis_core` must strictly execute `ORDER BY sequence_number`.

---

## 3. Assessment Module (Migrations 0002, 0008)

```
assessments
  id                          uuid (pk)
  organisation_id             uuid (fk -> organisations.id) not null
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  status                      varchar(20) not null ('draft', 'calibrated', 'in_review', 'approved')
  -- Context Metadata (Group C: editable post-approval without resetting analytical state)
  industry                    varchar(255) nullable
  country                     varchar(255) nullable
  business_units              text nullable
  cloud_providers             text nullable
  critical_applications       text nullable
  critical_third_parties      text nullable
  regulatory_frameworks       text nullable
  -- Operational Scale (Group B: hard-locked post-approval to prevent silent drift)
  annual_revenue              numeric nullable
  employees                   integer nullable
  customer_count              integer nullable
  avg_revenue_per_day         numeric nullable
  max_tolerable_outage_hours  numeric nullable
  -- Cyber Budget (Group A: editable without resetting calibration or approval)
  annual_cyber_budget         numeric nullable
  -- Metadata
  created_by                  uuid (fk -> users.id) not null
  created_at                  timestamp with time zone not null
  updated_at                  timestamp with time zone not null

assessment_risk_model_selections
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  risk_model_id               uuid (fk -> risk_models.id) not null

assessment_control_responses
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  control_code                varchar(100) not null
  maturity_level              varchar(20) not null ('not_implemented', 'basic', 'intermediate', 'advanced')

incident_history              (ADR-007 — per-org backtesting evidence, not shared KB)
  id                          uuid (pk)
  organisation_id             uuid (fk -> organisations.id) not null
  risk_model_id               uuid (fk -> risk_models.id) nullable
  incident_date               timestamp with time zone not null
  description                 text not null
  estimated_loss              numeric nullable
  source                      varchar(255) nullable
```

---

## 4. Calibration Engine Output (Migrations 0002, 0005)

Represents the calibrated FAIR parameters for an assessment after applying mapping rules to questionnaire responses.

```
calibrated_scenarios
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  risk_model_id               uuid (fk -> risk_models.id) not null
  sequence_number             integer not null  -- Preserved from risk_models at calibration time
  tef_min, tef_ml, tef_max    numeric not null
  vulnerability               numeric not null
  primary_loss_min/_ml/_max   numeric not null
  fx_share                    numeric nullable
  secondary_probability       numeric nullable
  secondary_loss_min/_ml/_max numeric nullable
  confidence                  varchar(50) nullable

calibrated_cascade_rules
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  trigger_scenario_id         uuid (fk -> calibrated_scenarios.id) not null
  affected_scenario_id        uuid (fk -> calibrated_scenarios.id) not null
  uplift                      numeric not null  -- Organisation-specific magnitude
  sequence_number             integer not null

calibrated_correlations
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  scenario_a_id               uuid (fk -> calibrated_scenarios.id) not null
  scenario_b_id               uuid (fk -> calibrated_scenarios.id) not null
  coefficient                 numeric not null

calibration_applied_rules     (QUAN-13, Migration 0005)
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null, indexed
  calibrated_scenario_id      uuid (fk -> calibrated_scenarios.id) not null
  fair_mapping_rule_id        uuid (fk -> fair_mapping_rules.id) not null, indexed
  answer_source               varchar(30) not null ('explicit', 'defaulted_unanswered')
  unique (calibrated_scenario_id, fair_mapping_rule_id)
```

> [!NOTE]
> **Transient Residual Exposure Fraction:** Residual exposure fraction ($REF = \prod (1 - E_k)$) is a derived, transient calculation computed on demand and reproducible from `calibration_applied_rules`. It is not stored as an independent column or table.

---

## 5. Review Gate (ADR-006, Migration 0002)

Enforces that an assessment cannot be simulated without formal human sign-off (`status = 'approved'`).

```
calibration_reviews
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  reviewed_by                 uuid (fk -> users.id) not null
  status                      varchar(20) not null ('pending', 'approved', 'rejected')
  reviewed_at                 timestamp with time zone not null
  notes                       text nullable

calibration_edit_log
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  calibration_review_id       uuid (fk -> calibration_reviews.id) nullable
  edited_by                   uuid (fk -> users.id) not null
  edited_at                   timestamp with time zone not null
  table_name                  varchar(100) not null (e.g. "calibrated_scenarios")
  record_id                   uuid not null
  field_name                  varchar(100) not null
  old_value                   text nullable
  new_value                   text nullable
```

---

## 6. Simulation Execution & Analytical Provenance (Migrations 0002, 0010, 0012)

Records the authoritative Monte Carlo execution results and cryptographic provenance metadata.

```
simulation_runs
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id) not null
  status                      varchar(20) not null ('pending', 'running', 'completed', 'failed')
  trials                      integer not null (default 10,000)
  seed                        integer not null (default 42)
  correlated                  boolean not null (default true)
  knowledge_base_version_id   uuid (fk -> knowledge_base_versions.id) not null
  started_at                  timestamp with time zone nullable
  completed_at                timestamp with time zone nullable

  -- Analytical Provenance & Auditability (QUAN-71, ADR-022, Migration 0012)
  input_state_fingerprint     varchar(64) nullable  -- SHA-256 hex digest of canonical inputs
  git_commit_sha              varchar(40) nullable  -- Exact deployed Git commit SHA
  contract_version            varchar(32) nullable  -- Engine contract schema version (e.g. "1.0.0")
  engine_version              varchar(50) nullable  -- quantivis_core version (e.g. "0.1.0")

  -- Ordinary Residual Loss Results (Gross of insurance recovery, per ADR-010)
  eal_mean                    numeric nullable
  eal_median                  numeric nullable
  p95                         numeric nullable
  p99                         numeric nullable

  -- Reference Model v1 Inherent Baseline Metrics (QUAN-53, Migration 0010)
  baseline_eal_mean           numeric nullable
  baseline_eal_median         numeric nullable
  baseline_p95                numeric nullable
  baseline_p99                numeric nullable

simulation_scenario_results
  id                          uuid (pk)
  simulation_run_id           uuid (fk -> simulation_runs.id) not null
  risk_model_id               uuid (fk -> risk_models.id) not null
  -- Residual Scenario Metrics
  mean                        numeric not null
  median                      numeric not null
  p95                         numeric not null
  p99                         numeric not null
  contribution_pct            numeric nullable
  -- Reference Model v1 Baseline Scenario Metrics (QUAN-53, Migration 0010)
  baseline_mean               numeric nullable
  baseline_median             numeric nullable
  baseline_p95                numeric nullable
  baseline_p99                numeric nullable
```

### Analytical Provenance vs. Ordinary Execution Results
- **Analytical Provenance** (`input_state_fingerprint`, `git_commit_sha`, `contract_version`, `engine_version`) guarantees cryptographic reproducibility via the canonical serialization pipeline (`CANONICALIZE -> HASH -> EXECUTE -> PERSIST`).
- **Historical Backward Compatibility:** Provenance columns are nullable. Historical simulation records executed prior to migration `0012` retain `NULL` in all provenance fields.
- **Epistemic Discipline:** SHA-256 is computationally collision-resistant; it is not claimed to be an injective bijection over unbounded domain spaces.

---

## 7. Actual Security Investment Ledger (Migrations 0009, 0011)

`security_investments` provides the persistent financial accounting ledger for actual organizational security expenditure.

```
security_investments
  id                          uuid (pk)
  assessment_id               uuid (fk -> assessments.id, ondelete CASCADE) not null, indexed
  name                        varchar(255) not null
  category                    varchar(50) not null
  cost_type                   varchar(20) not null ('OPEX', 'CAPEX')
  amount                      numeric(18, 2) not null
  currency                    varchar(3) not null (ISO 4217, e.g. "USD", "EUR", "GBP")
  period_start                date not null
  period_end                  date nullable       -- Required for OPEX
  amortisation_years          integer nullable    -- Required for CAPEX
  control_code                varchar(100) nullable, indexed
  is_reference_cost           boolean not null (default false)
  notes                       text nullable
  created_by                  uuid (fk -> users.id, ondelete RESTRICT) not null
  created_at                  timestamp with time zone not null
  updated_at                  timestamp with time zone not null
```

### Database Constraints (Migration 0011)
- `ck_security_investments_amount_positive`: `amount > 0`
- `ck_security_investments_cost_type_valid`: `cost_type IN ('OPEX', 'CAPEX')`
- `ck_security_investments_category_valid`: `category IN ('product_licence', 'internal_headcount', 'mssp', 'professional_services', 'infrastructure')`
- `ck_security_investments_currency_length`: `length(currency) = 3`

### Financial Accounting Semantics
- **Cost Denominator:** Establishes the authoritative financial cost basis for Programme Value:
  $$\text{Annualised Actual Investment} = \text{Annualised OPEX} + \text{Annualised CAPEX}$$
- **OPEX Annualisation:** Computed using the defined 365.25-day convention with `period_end` exclusive:
  $$\text{Annualised OPEX} = \text{Amount} \times \frac{365.25}{\text{period\_end} - \text{period\_start}}$$
- **CAPEX Amortisation:** Straight-line amortisation over explicit `amortisation_years`:
  $$\text{Annualised CAPEX} = \frac{\text{Amount}}{\text{amortisation\_years}}$$
- **Actual vs. Reference Benchmark:**
  - `is_reference_cost = false` represents verified actual spend.
  - `is_reference_cost = true` represents reference benchmarks and is strictly excluded from verified Programme Value calculations.

---

## 8. Epistemic Isolation: Transient Analysis & Derived Analytics

The following analytical domains do **not** have independent database persistence tables:

### Transient What-If Investment Analysis (QUAN-62, QUAN-63, QUAN-64, ADR-021)
- Prospective investment analysis (`POST /investment-analysis`) evaluates proposed control improvements and candidate costs entirely in-memory as a paired counterfactual future state.
- **Strict Ledger Isolation:** Running a What-If simulation does **not** insert or mutate rows in `security_investments`, `simulation_runs`, or `investment_bundles`. The persistent actual expenditure ledger remains completely uncontaminated by hypothetical decisions.

### Derived Dynamic Analytics
- **Programme Value (ADR-018):** Dynamically computed on demand by synthesizing `SimulationRun` outputs with `SecurityInvestment` records (`Estimated Financial Risk Reduction = Baseline EAL - Residual EAL`; `Net Programme Value = Risk Reduction - Annualised Investment`).
- **Control Contribution (ADR-019):** Dynamically computed via Leave-One-Out (LOO) marginal simulations ($M_{\text{eligible}, i} = \max(0, \text{EAL}_{-i} - \text{EAL}_{\text{full}})$) and relative share ($S_i$), with unallocated programme interaction ($I_{\text{prog}}$), cached in-memory by `simulation_run_id` without database writes.
- **Budget Headroom (QUAN-64):** Dynamically computed from `Assessment.annual_cyber_budget`, actual investments, and candidate costs.

---

## 9. Legacy / Non-Authoritative Persisted Schema Objects

The following physical tables were created in migration `0002_m3_schema.py` and remain physically present in PostgreSQL at migration head `0012`:

```
control_roi_results
investment_bundles
investment_bundle_controls
investment_bundle_results
control_prioritisation
reports
```

### Architectural Demarcation
- **Physical Existence vs. Runtime Authority:** These tables exist in the physical PostgreSQL schema because no migration has dropped them. However, they are **not** part of the active Quantivis v1.0 runtime path.
- **Current Runtime Path:**
  - Prospective analysis uses the transient, in-memory QUAN-62/63/64 pipeline rather than `investment_bundles`.
  - Control contribution uses Leave-One-Out relative contribution (ADR-019) rather than `control_roi_results`.
  - Executive reporting generates reports dynamically via analytical domain services (`backend/app/export.py`) rather than storing file paths in `reports`.
- These tables remain preserved in PostgreSQL for migration stability until a formal post-v1.0 schema clean-up migration is scheduled.

---

## 10. Alembic Migration History (0001–0012)

| Revision | Name | Purpose |
|---|---|---|
| `0001` | `initial_schema` | Core tenancy: `organisations`, `users`, `organisation_memberships`. |
| `0002` | `m3_schema` | KB scaffolding, assessment models, calibration tables, simulation tables, and legacy decision tables. |
| `0003` | `risk_model_baselines` | Adds Reference Model v1 baseline FAIR parameters to `risk_models`. |
| `0004` | `fair_mapping_rule_applicability_and_basis` | Adds `basis` column and creates `fair_mapping_rule_applicability` join table. |
| `0005` | `calibration_applied_rules_and_baseline_confidence` | Adds `baseline_confidence` to `risk_models` and creates `calibration_applied_rules`. |
| `0006` | `knowledge_base_fx_assumptions` | Adds global FX market assumptions (`fx_min`, `fx_ml`, `fx_max`, `base_fx`) to `knowledge_base_versions`. |
| `0007` | `organisation_invitations` | Member invitation flow with high-entropy SHA-256 token hashing (`organisation_invitations`). |
| `0008` | `fair_mapping_rule_tier_description` | Adds reviewer-facing plain-language `tier_description` to `fair_mapping_rules`. |
| `0009` | `security_investments` | Foundational `security_investments` table for actual spend and benchmark costs. |
| `0010` | `simulation_baseline_metrics` | Adds inherent baseline summary metrics to `simulation_runs` and `simulation_scenario_results`. |
| `0011` | `security_investments_constraints` | Database-level CHECK constraints on `security_investments` (positive amount, valid cost_type, valid category, 3-char currency). |
| `0012` | `simulation_provenance` | **Current Alembic Head.** Adds nullable provenance columns (`input_state_fingerprint`, `git_commit_sha`, `contract_version`) to `simulation_runs`. |

---

## Settled Design Decisions

1. **Business impact fields:** Columns directly on `assessments` (1:1 relationship with assessment context).
2. **`assessment_risk_model_selections`:** Implemented as a join table; opening scenario selection beyond the default set is a UI change, not a schema migration.
3. **Calibration edit audit log:** Persisted as `calibration_edit_log` to record Review Gate before-and-after values for defensibility.
4. **`reports.report_type`:** Plain string column rather than PostgreSQL ENUM to avoid migrations for new report formats.
