# Adapter reference baseline (QUAN-15 Phase 1)

This is the reference output for verifying `app.simulation_adapter` --
the module that maps Postgres's persisted per-assessment calibration
output (`CalibratedScenario`, `CalibratedCascadeRule`,
`CalibratedCorrelation`) into `quantivis_core`'s typed inputs (`Scenario`,
`CascadeRule`, a correlation matrix). Once
`app.simulation_adapter.load_simulation_inputs()` runs against a real
calibrated-and-approved assessment, its output must reproduce the
arrays in `adapter_reference_v1_seed42_trials10000.npz` exactly.

## Why this is a separate fixture from golden_master_v4, not a stale duplicate

`golden_master_v4` (in the sibling `golden_master/` directory) and this
fixture cover **different, non-overlapping scopes**, despite drawing on
the same 8 reference scenarios and the same reference workbook. A future
reader finding two "reference" numbers for what looks like the same
scenario set must be able to tell these apart -- here is exactly how and
why:

| | `golden_master_v4` | `adapter_reference_v1` (this fixture) |
|---|---|---|
| Proves | `quantivis_core` reproduces the **original legacy engine's full historical pipeline** bit-for-bit | `app.simulation_adapter`'s **Postgres -> quantivis_core mapping** introduces no transcription/ordering/lookup error |
| Scenario primary/secondary loss | **Scaled** by `read_scale_factors()`'s 1.5x multiplier | **Unscaled** -- the raw "Reference Model v1" baseline values, exactly as seeded on `risk_models` |
| Defence failures | 6 rows included (one "ALL"-wildcard) | **None** (QUAN-15 decision 4 -- explicitly out of scope, tracked as QUAN-43) |
| Business interruption | Included | **None** (same QUAN-43 deferral) |
| Cascade rules / correlation matrix | Same 4 rules / same pairs, read from the workbook directly | Same 4 rules / same pairs, read from `cascade_rule_defaults`/`correlation_defaults` (Postgres) |
| FX assumptions | Read from the workbook's "FX Assumptions" sheet directly | Read from `knowledge_base_versions.fx_min/fx_ml/fx_max/base_fx` (ADR-016) -- same underlying workbook values, sourced via Postgres instead |
| Input construction path | Legacy engine's own `read_*()` functions | Hand-written directly in `scripts/generate_adapter_reference_v1.py`, deliberately **not** using any of `app.simulation_adapter`'s own mapping functions -- the whole point is a reference the adapter didn't produce itself |

**The `scale_multiplier` is the key reason these can never be reconciled
into one number, and that's correct, not a gap to close.** It comes from
the legacy workbook's "Scale Factors" tab -- a weighted blend of an
organisation's own qualitative self-ratings (Low/Medium/High/Very High
across several factors), i.e. the *legacy engine's own mechanism* for
applying organisation-specific magnitude on top of the reference
baseline. The new platform's Calibration Engine (`fair_mapping_rules`,
per-control maturity) is the deliberate **replacement** for that
mechanism (ADR-004, ADR-012, ADR-014) -- not something layered on top of
it. Confirmed directly against Postgres before this fixture was built:
`risk_models.baseline_primary_loss_ml`/`baseline_secondary_loss_ml`
hold the **raw, unscaled** workbook values, not `x1.5`. Applying the
legacy scale factor here would test a mechanism the real product no
longer has.

Reproducing `golden_master_v4` bit-exact through the real product
pipeline is therefore not just currently blocked by missing
defence_failures/business_interruption sources (both real, both
QUAN-43) -- it was never the right target for this adapter's
verification in the first place, independent of those two gaps.

## Exact generation parameters

| Parameter | Value |
|---|---|
| Generator | `backend/scripts/generate_adapter_reference_v1.py` |
| Source data | Real seeded Knowledge Base v1.0 (`risk_models`, `cascade_rule_defaults`, `correlation_defaults`, `knowledge_base_versions`), read directly -- not via any Assessment/Calibration Engine row | 
| Trials | 10,000 |
| Seed | 42 |
| Correlated | `True` (8x8 correlation matrix, all 28 real pairs) |
| Cascade rules loaded | 4 (same 4 as `golden_master_v4`) |
| Defence failures | none (QUAN-43) |
| Business interruption | none (QUAN-43) |
| Scale multiplier | none applied (see above -- this is deliberate) |
| FX | `fx_min=1385, fx_ml=1550, fx_max=2300, base_fx=1385` (ADR-016, same workbook source as `golden_master_v4`) |
| `correlation_matrix_repaired` | `False` (asserted by the generator -- a repair would mean this isn't a clean comparison point) |

Scenario order (index 0-7 in every array, matching `risk_models.
sequence_number`):

1. `vendor_data_breach` -- Critical vendor data breach (customer PII)
2. `core_banking_outage` -- Core banking system outage (availability)
3. `ransomware` -- Ransomware / destructive malware
4. `insider_fraud` -- Insider-enabled fraud / data misuse
5. `ddos` -- DDoS against digital/USSD channels
6. `third_party_api_compromise` -- Third-party/API compromise (open banking)
7. `owasp_vulnerability` -- Exploitation of Unidentified OWASP Vulnerability on Critical Customer-Facing Applications
8. `bec_payment_fraud` -- Business email compromise / payment fraud

Reference stats (gross of insurance, per ADR-010) -- for a human sanity
check, not what any test asserts against directly (tests assert against
the raw arrays):

| Statistic | Value |
|---|---|
| Mean | ₦135.6bn |
| Median | ₦114.1bn |
| P95 | ₦352.9bn |
| P99 | ₦494.3bn |

These are materially lower than `golden_master_v4`'s reference stats
(mean ₦210.8bn) -- expected and correct, not a discrepancy: this
fixture omits the 1.5x loss scale multiplier and the defence-failure
vulnerability uplifts, both of which only ever increase loss.

## What this fixture actually proves, and what it doesn't

Proves: `app.simulation_adapter`'s mapping from real per-assessment
Postgres rows (`CalibratedScenario`/`CalibratedCascadeRule`/
`CalibratedCorrelation`) into `quantivis_core` typed objects is correct
-- no transcription error, no ordering-contract violation, no
cascade/correlation code-resolution mistake (the QUAN-30/31/34 bug
class, one layer downstream of where those bugs actually occurred).

Does not prove: that `quantivis_core`'s own math matches the original
legacy engine -- that is `golden_master_v4`'s job, already established
by the Milestone 2 extraction, and not re-litigated here. Does not
cover `business_interruption` or `defence_failures` -- QUAN-43, not
this phase.

## What invalidates this baseline

Same category of conditions as `golden_master_v4`'s own README, applied
to this narrower scope:

- The 8 real `risk_models` baseline values, or their `sequence_number`
  order.
- The 4 real `cascade_rule_defaults` rows, their order, or their
  point-anchor values.
- The 28 real `correlation_defaults` pairs or their point-anchor values.
- The real `knowledge_base_versions.fx_min/fx_ml/fx_max/base_fx` values
  (ADR-016).
- `quantivis_core`'s own math -- any change there invalidates this the
  same way it would invalidate `golden_master_v4`.
- The trials count (10,000) and seed (42).

If any of the above changes, re-run
`scripts/generate_adapter_reference_v1.py` and update this README with
the new stats -- not silently left stale.
