# Golden-master baseline (QUAN-6, Tier 1)

This is the Tier 1 "bit-for-bit exact" reference output for the Milestone 2
`quantivis_core` extraction. Once the pure-compute functions in
`cyber_loss_monte_carlo_finalv5.py` are extracted into `quantivis_core`, the
extracted code's output on these same inputs must match the arrays in
`golden_master_v4_seed42_trials10000.npz` exactly — not approximately. Any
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
| Engine commit | `2b1286b` |
| Workbook | `legacy-engine/Cyber_Loss_Model_fixed.xlsx` (commit `d1b6d657381b67395aa26db577dc7553f20ae3cb`) |
| Trials | 10,000 |
| Seed | 42 |
| Correlated | `True` (8x8 correlation matrix loaded) |
| Cascade rules loaded | 4 |
| Defence failures loaded | 6 |
| Scale factors loaded | 6 (was incorrectly 4 in v1-v3, see QUAN-34 below) |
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
`golden_master_v4_seed42_trials10000_summary.json`.

## Version history

**v1** (never committed to this repo) — captured before any fixes, against
the pre-genericization workbook. 3 cascade rules loaded. Not usable for
anything; no commit exists to point to.

**v2** (committed at `149efc6`, later removed from the tree at `f572ba7`) —
captured after **QUAN-30**'s fix: `read_cascade_rules()` and
`read_defence_failures()` started reading at row 6 instead of the real
data's row 5, silently dropping the first row of each tab on every run —
including the Ransomware -> Core Banking Outage cascade rule (0.4 uplift).
v2 fixed that (4 cascade rules loaded), but still only loaded 5 of the 6
real Defence Failures rows.

**v3** (committed at `ea3a16d`, later removed from the tree at `2b1286b`) —
captured after **QUAN-31**'s fix on top of QUAN-30's: the workbook's
Defence Failures tab has a row, "SOC Alert Fatigue" (base probability 0.10,
uplift 0.15), with `Affected = "ALL"`, meant to apply to every scenario.
`read_defence_failures()` was silently dropping this row, and even after
QUAN-30's row fix, nothing in `run_simulation` matched a scenario literally
named "ALL," so the row's effect was inert even when loaded. v3 fixed both
halves — defence failures loaded went from 5 to 6.

**v4** (this one) — captured after **QUAN-34**'s fix: `read_scale_factors()`
started reading at row 7 instead of the real data's row 5, silently
skipping the first two Scale Factors rows (Users, Digital Platforms — 30%
of total weight) on every run. Found during **QUAN-35**, a systematic audit
of every row-reading function prompted by three functions checked so far
(Cascade Rules, Defence Failures, Scale Factors) all turning out to have
this exact bug class. That audit also directly verified `read_scenarios`,
`read_fx`, and `read_correlation_matrix` against the real workbook's actual
cell contents (not just cross-referencing constants across scripts) and
found no bugs in any of the three — see QUAN-35 for the full per-function
verification detail.

**v4 vs v3 — bit-exact identical, verified, not assumed.** Every one of the
6 Scale Factors rows in the real workbook is currently rated "Medium"
(1.5x uniformly), so a weighted average over any subset of 6 identical
values still equals 1.5x — the bug was masked by data coincidence, not
correct by design. Diffed every array in v3 against v4 directly
(`np.array_equal` per key, not a summary-stats eyeball check): `total_loss`,
`fx_draws`, `events_by_scenario`, and every `scenario_loss__*` /
`scenario_secondary__*` array are bit-exact identical between v3 and v4.
The only real-world effect of the QUAN-34 fix is the audit-trail log line
changing from "Computed Scale Multiplier: 1.50x (based on 4 factors)" to
"... (based on 6 factors)" — a genuine data-integrity fix (a board-facing
figure's own computation log was wrong), with zero numeric impact today.
That will not remain true the moment any Scale Factor's rating stops being
uniformly "Medium" — this bug was one calibration edit away from producing
a silently wrong multiplier, which is why it was fixed rather than left
alone because "the number is currently right."

Nothing before v4 should be used for anything going forward.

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
- The scale multiplier (1.5x, now correctly computed from all 6 factors)
  and any other scenario-level inputs (FX range, business interruption
  params).
- The engine's own math (`pert_sample`, `draw_correlated_shocks`,
  `run_simulation`'s event/loss logic) — any bug fix or behavior change
  there invalidates this baseline by design; that's the point of a golden
  master, but it means recapturing is a deliberate, explicit step, not
  automatic.
- The trials count (10,000) and seed (42) used to generate it.

If any of the above changes, this fixture must be recaptured and this
README updated with the new commit hash and parameters — not silently
left stale.
