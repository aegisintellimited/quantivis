# Quantivis MVP — Database Schema Design

Every table below traces to either an existing M1 model, an ADR decision,
or a real constraint in the current simulation engine. Where a design
choice was genuinely open, it's flagged at the end rather than decided
silently.

---

## 1. Identity & Organisation (M1 — already built, unchanged)

```
organisations
  id (uuid, pk)
  name
  industry
  country
  created_at

users
  id (uuid, pk)
  email (unique)
  full_name
  hashed_password
  is_active
  created_at

organisation_memberships
  id (uuid, pk)
  user_id (fk -> users)
  organisation_id (fk -> organisations)
  role (enum: executive, ciso, risk_analyst, administrator)
  created_at
```

No changes. Per ADR-008, `organisation_id` scoping is present on every
table below even though only one organisation's data will exist per
deployment for now.

---

## 2. Knowledge Base — versioned, organisation-agnostic (ADR-002, ADR-011)

```
knowledge_base_versions
  id (uuid, pk)
  label                     e.g. "v1.0"
  released_at
  is_current                bool — the version new assessments default to
  changelog                 text

risk_models
  id (uuid, pk)
  knowledge_base_version_id (fk)
  code                       e.g. "ransomware", stable across versions
  name                       e.g. "Ransomware / destructive malware"
  description
  sequence_number            int — see "Ordering contract" below

controls
  id (uuid, pk)
  knowledge_base_version_id (fk)
  code                       e.g. "mfa", "pam", "edr"
  name
  description
  category
  typical_implementation_cost_min / _ml / _max
  typical_operating_cost_min / _ml / _max

fair_mapping_rules
  id (uuid, pk)
  knowledge_base_version_id (fk)
  control_code               fk-by-code to controls
  maturity_level             enum: not_implemented, basic, intermediate, advanced
  target_parameter           e.g. "vulnerability", "tef"
  adjustment_type            e.g. "multiplier", "absolute"
  adjustment_value
  rationale                  text — required, not optional (ADR-002 intent:
                             knowledge must be inspectable, not a black box)
  source_citation            e.g. "Verizon DBIR 2025", "CIS Controls v8"

cascade_rule_defaults          (ADR-004 — structure & defaults only)
  id (uuid, pk)
  knowledge_base_version_id (fk)
  trigger_risk_model_id (fk -> risk_models)
  affected_risk_model_id (fk -> risk_models)
  default_uplift_min / _max
  sequence_number             int — ordering contract, see below

correlation_defaults           (ADR-004 — structure & defaults only)
  id (uuid, pk)
  knowledge_base_version_id (fk)
  risk_model_a_id (fk -> risk_models)
  risk_model_b_id (fk -> risk_models)
  default_coefficient_min / _max
```

**Ordering contract.** `risk_models.sequence_number` and
`cascade_rule_defaults.sequence_number` are not cosmetic. The engine's
random draws are data-dependent (cascade draws are skipped or taken
based on simulated triggers; draw shapes depend on prior draw results),
so scenario and cascade-rule order is part of the frozen numerical
contract established in Milestone 2. Every query that feeds Quantivis
Core **must** `ORDER BY sequence_number`, never by insertion order or
primary key.

---

## 3. Assessment Module — per-organisation (ADR-007, ADR-011)

```
assessments
  id (uuid, pk)
  organisation_id (fk)
  knowledge_base_version_id (fk)     -- pinned at creation, per ADR-011
  status                enum: draft, calibrated, in_review, approved, simulated
  industry, country, annual_revenue, employees, customer_count,
  business_units, cloud_providers, critical_applications,
  critical_third_parties, regulatory_frameworks
  avg_revenue_per_day
  max_tolerable_outage_hours
  annual_cyber_budget
  created_by (fk -> users)
  created_at, updated_at

assessment_risk_model_selections
  assessment_id (fk)
  risk_model_id (fk)
  -- fixed set for MVP (all org-relevant risk models selected by default,
  -- per the earlier decision) but modelled as a join table so opening
  -- scenario selection later is a UI change, not a schema change

assessment_control_responses
  assessment_id (fk)
  control_code
  maturity_level         enum: not_implemented, basic, intermediate, advanced

incident_history                      (ADR-007 — per-org, not Knowledge Library)
  id (uuid, pk)
  organisation_id (fk)
  risk_model_id (fk, nullable)
  incident_date
  description
  estimated_loss
  source
```

---

## 4. Calibration Engine output (ADR-004, ADR-006)

The complete, organisation-specific simulation model — one snapshot per
assessment, produced by applying `fair_mapping_rules` /
`cascade_rule_defaults` / `correlation_defaults` to this org's
`assessment_control_responses`.

```
calibrated_scenarios
  assessment_id (fk)
  risk_model_id (fk)
  sequence_number            int — copied from risk_models at calibration
                             time, so re-ordering the Knowledge Base later
                             never silently reorders an already-calibrated
                             assessment
  tef_min / tef_ml / tef_max
  vulnerability
  primary_loss_min / _ml / _max
  fx_share
  secondary_probability
  secondary_loss_min / _ml / _max
  confidence

calibrated_cascade_rules
  assessment_id (fk)
  trigger_scenario_id (fk -> calibrated_scenarios)
  affected_scenario_id (fk -> calibrated_scenarios)
  uplift                     -- organisation-specific magnitude
  sequence_number

calibrated_correlations
  assessment_id (fk)
  scenario_a_id (fk -> calibrated_scenarios)
  scenario_b_id (fk -> calibrated_scenarios)
  coefficient
```

## 5. Review Gate (ADR-006)

```
calibration_reviews
  id (uuid, pk)
  assessment_id (fk)
  reviewed_by (fk -> users)
  status              enum: pending, approved, rejected
  reviewed_at
  notes

calibration_edit_log                   (decision #3 — built now)
  id (uuid, pk)
  calibration_review_id (fk -> calibration_reviews)
  edited_by (fk -> users)
  edited_at
  table_name          e.g. "calibrated_scenarios"
  record_id           the calibrated_scenarios / calibrated_cascade_rules
                       / calibrated_correlations row that was changed
  field_name          e.g. "vulnerability", "uplift"
  old_value
  new_value
```

Every field-level change made during a Review Gate session gets a row
here — not just "this assessment was approved," but the specific before
and after values a Risk Analyst changed on the way to approval. This is
the evidence that a review actually happened and what it caught,
answering "was this number always 0.4, or did someone change it" for
any historical assessment.

An assessment cannot move to a `simulation_run` while its latest
`calibration_reviews` row is anything other than `approved`. Enforced at
the API layer, not just implied by UI flow.

## 6. Quantivis Core execution (ADR-005)

```
simulation_runs
  id (uuid, pk)
  assessment_id (fk)
  status              enum: pending, running, completed, failed
  trials, seed, correlated (bool)
  engine_version                -- which quantivis_core build produced this
  knowledge_base_version_id (fk) -- redundant with assessment's, but frozen
                                  -- at run time for absolute reproducibility
  started_at, completed_at
  eal_mean, eal_median, p95, p99   -- gross of insurance, per ADR-010

simulation_scenario_results
  simulation_run_id (fk)
  risk_model_id (fk)
  mean, median, p95, p99
  contribution_pct
```

## 7. Decision Analytics (ADR-009)

```
control_roi_results                    -- individual controls
  simulation_run_id (fk)
  control_code
  baseline_mean, controlled_mean
  risk_reduction, cost, roi

investment_bundles                     -- portfolios of controls
  id (uuid, pk)
  assessment_id (fk)
  name
  created_by (fk -> users)
  created_at

investment_bundle_controls
  investment_bundle_id (fk)
  control_code
  target_effectiveness_override (nullable)

investment_bundle_results
  investment_bundle_id (fk)
  simulation_run_id (fk)
  combined_mean, combined_risk_reduction
  combined_cost, combined_roi, payback_period_months

control_prioritisation
  assessment_id (fk)
  control_code
  sequence_order
  planned_period          e.g. "2027-Q1"
  notes
```

## 8. Reporting

```
reports
  id (uuid, pk)
  assessment_id (fk)
  simulation_run_id (fk)
  report_type          enum: executive_summary, board_report, risk_register, ...
  generated_at
  file_path
```

---

## Design decisions (settled)

1. **Business impact fields** — columns directly on `assessments` (not a
   child table). They're 1:1 with a single assessment; a join would add
   overhead with no current payoff.
2. **`assessment_risk_model_selections`** — built as a join table even
   though the MVP always selects the full applicable scenario set by
   default. Cheapest of the four decisions to get right now; opening
   scenario selection later becomes a UI change instead of a migration
   on live data.
3. **Calibration edit audit log** — built now (`calibration_edit_log`,
   see §5 below). This is the one item that can't be retrofitted:
   reviews that happen before the log exists have no history, ever.
   Given ADR-006 exists specifically so a Risk Analyst's review is
   defensible, the log is the evidence that review actually happened
   and what it changed.
4. **`reports.report_type`** — incremental, not a full enum up front.
   Adding an enum value later is a one-line migration; committing to a
   report taxonomy before building any report is guessing.
