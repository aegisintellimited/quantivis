# ADR-014

Decision: `risk_models` carries baseline FAIR values (`baseline_tef_min/
ml/max`, `baseline_vulnerability`, `baseline_primary_loss_min/ml/max`,
`baseline_secondary_probability`, `baseline_secondary_loss_min/ml/max`,
`baseline_fx_share`) sourced from the genericized reference workbook,
via the already-verified `read_scenarios()` function — not a second
independent Excel-reading implementation. These are explicitly labeled
"Reference Model v1": Quantivis's own internally-authored starting
assumption, not an industry benchmark, not empirically validated
across multiple organisations.

Reason: this is the same structure-vs-magnitude problem `ADR-004` and
`ADR-012` already solved for cascade/correlation defaults, but for the
input that matters most — baseline FAIR values are the dominant driver
of every simulation output, more than any single adjustment. The only
real numbers available are one organisation's own already-calibrated
figures, not genuine industry benchmarks. Three options were
considered:

1. **A genuine industry-typical reference model**, sourced from
   external evidence at the same rigor as the FAIR mapping rules'
   citations (`ADR-011`). Most defensible long-term. Rejected for the
   MVP — TEF and loss-magnitude baselines specific enough to be
   meaningful, at this rigor, don't obviously exist in available
   literature the way individual control-efficacy studies did; this is
   a substantial future research program, not achievable at MVP
   timescale.
2. **Reference Model v1** — the reference workbook's own values,
   explicitly and permanently labeled as an internal starting
   assumption, not a benchmark. Adopted.
3. **Elicit each organisation's own baseline estimates** directly
   during the Assessment questionnaire, with no shared reference model.
   Rejected — this reintroduces exactly the raw-FAIR-variable input
   (asking a CISO for a raw TEF number) the Assessment Module's guided-
   maturity-questionnaire design was built to avoid. Keeping that
   promise for control adjustments while breaking it for baselines
   would be an inconsistent product, not a simpler one.

Verified before adoption: `quantivis_core.types.Scenario`'s fields are
all absolute floats, and `run_simulation` consumes them directly (e.g.
`lef = tef_ml × vulnerability`) — confirmed by reading the actual
dataclass and simulation code, not assumed. `calibrated_scenarios` was
already built during M3, before this decision, with concrete non-
nullable absolute-value columns — meaning the requirement for an
absolute reference value to exist somewhere was already fixed by the
schema, independent of how Reference Model v1 is sourced or framed.

Consequence: migration `0003` added the baseline columns to
`risk_models` as `nullable=True` (schema and data population kept as
separate steps — Alembic for structure, a standalone seed script for
data, never combined in one migration). Documentation of Reference
Model v1's actual epistemic status ("internally-authored starting
assumption... to be replaced or supplemented as real evidence
accumulates") appears in the migration comments, the model source, and
the seed script — the same honesty standard applied everywhere else
this platform's calibration content has been held to.
