# Golden-master baseline (QUAN-6, Tier 1)

This is the Tier 1 "bit-for-bit exact" reference output for the Milestone 2
`quantivis_core` extraction. Once the pure-compute functions in
`cyber_loss_monte_carlo_finalv5.py` are extracted into `quantivis_core`, the
extracted code's output on these same inputs must match the arrays in
`golden_master_v3_seed42_trials10000.npz` exactly — not approximately. Any
divergence means the extraction changed behavior, not just structure.

## What this is

Raw NumPy arrays captured by running the legacy engine's own
`read_scenarios -> read_fx -> read_scale_factors -> read_correlation_matrix
-> read_cascade_rules -> read_defence_failures -> read_business_interruption
-> run_simulation` pipeline against the real reference workbook, with the
output captured directly as arrays rather than written into spreadsheet
cells. `wb.save()` was never called — the workbook was not modified to
produce this fixture.

## Exact capture parameters

| Parameter | Value |
|---|---|
| Engine file | `legacy-engine/cyber_loss_monte_carlo_finalv5.py` |
| Engine commit | `f572ba71ef4a8909f9d7111d0b964df3ea03172f` |
| Workbook | `legacy-engine/Cyber_Loss_Model_fixed.xlsx` (commit `d1b6d657381b67395aa26db577dc7553f20ae3cb`) |
| Trials | 10,000 |
| Seed | 42 |
| Correlated | `True` (8x8 correlation matrix loaded) |
| Cascade rules loaded | 4 |
| Defence failures loaded | 6 |
| Scale multiplier | 1.5x |

Scenario order (index 0-7 in every per-scenario array, and the order that
matters per the RNG ordering contract below):

1. Critical vendor data breach (customer PII)
2. Core banking system outage (availability)
3. Ransomware / destructive malware
4. Insider-enabled fraud / data misuse
5. DDoS against digital/USSD channels
6. Third-party/API compromise (open banking)
7. Exploitation of Unidentified OWASP Vulnerability on Critical Customer-Facing Applications
8. Business email compromise / payment fraud

Reference stats (gross of insurance, per ADR-010) — for a human sanity
check, not what the test asserts against (the test asserts against the raw
arrays):

| Statistic | Value |
|---|---|
| Mean EAL | ₦210.8bn |
| Median | ₦178.8bn |
| P95 | ₦540.5bn |
| P99 | ₦745.6bn |

Full detail, including the per-scenario means, the 4 loaded cascade rules,
and all 6 loaded defence failures, is in
`golden_master_v3_seed42_trials10000_summary.json`.

## Version history — why v3 supersedes v2 (and v2 superseded v1)

**v1** (never committed to this repo) — captured before any fixes, against
the pre-genericization workbook. 3 cascade rules loaded. Not usable for
anything; no commit exists to point to.

**v2** (committed at `149efc6ecc14f18bb6e01dc439172aa19ba578b1`, later
removed from the tree at `f572ba71ef4a8909f9d7111d0b964df3ea03172f`) —
captured after **QUAN-30**'s fix: `read_cascade_rules()` and
`read_defence_failures()` started reading at row 6 instead of the real
data's row 5, silently dropping the first row of each tab on every run —
including the Ransomware -> Core Banking Outage cascade rule (0.4 uplift).
v2 fixed that (4 cascade rules loaded), but still only loaded 5 of the 6
real Defence Failures rows.

**v3** (this one) — captured after **QUAN-31**'s fix on top of QUAN-30's:
the workbook's Defence Failures tab has a row, "SOC Alert Fatigue" (base
probability 0.10, uplift 0.15), with `Affected = "ALL"` — meant to apply to
every scenario, the same convention `Controls.applies_to` already
supports. `read_defence_failures()` was silently dropping this row (its
inclusion filter only matched real scenario names), and even after
QUAN-30's row fix, nothing in `run_simulation` matched a scenario literally
named "ALL," so the row's effect was inert even when loaded. Both the
read-time filter and the consumption loop needed fixing. v3 reflects the
first baseline where this defence failure actually affects the simulation
— defence failures loaded went from 5 to 6, and per-scenario means shifted
across the board (not just for scenarios "ALL" applies to) because this
changes how many `rng.random()` draws happen before later scenarios'
sampling, per the RNG ordering/data-dependence contract below. That shift
is expected, not a sign something else broke.

Neither v1 nor v2 should be used for anything going forward.

## What invalidates this baseline

Per the RNG ordering contract (QUAN-5, `docs/SCHEMA.md`): the engine's
random draws are data-dependent — cascade draws are conditionally skipped,
and later draw shapes depend on earlier simulated results. This baseline
is only valid as a comparison target as long as **all** of the following
stay unchanged:

- The scenario list and its order (Scenario Inputs tab / eventual
  `risk_models.sequence_number` ordering).
- The cascade rule list, its order, and its 4 loaded rules.
- The defence failure list, its order, and its 6 loaded rows.
- The correlation matrix values.
- The scale multiplier (1.5x) and any other scenario-level inputs (FX
  range, business interruption params).
- The engine's own math (`pert_sample`, `draw_correlated_shocks`,
  `run_simulation`'s event/loss logic) — any bug fix or behavior change
  there invalidates this baseline by design; that's the point of a golden
  master, but it means recapturing is a deliberate, explicit step, not
  automatic.
- The trials count (10,000) and seed (42) used to generate it.

If any of the above changes, this fixture must be recaptured and this
README updated with the new commit hash and parameters — not silently
left stale.
