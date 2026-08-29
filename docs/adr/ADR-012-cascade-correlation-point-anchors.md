# ADR-012

Decision: `cascade_rule_defaults.default_uplift_min/max` and
`correlation_defaults.default_coefficient_min/max` are seeded as
degenerate point anchors (`min == max`, the single value read from the
reference workbook), not as invented ranges.

Reason: `ADR-004` requires the Knowledge Base to hold organisation-
agnostic *structure and industry-typical ranges*, distinct from
Calibration Engine *organisation-specific magnitude*. The reference
workbook gives neither structure nor a range — it gives one
organisation's own already-calibrated point value (e.g. 0.4 uplift for
Ransomware → Core Banking Outage). Writing that value into both `min`
and `max` as if it were a genuine range would blur exactly the layer
`ADR-004` exists to keep separate. Inventing an artificial spread
(e.g. ±20%) around that point to make it look like a real range was
explicitly rejected — that repeats the manufactured-precision mistake
the FAIR mapping citation work (`ADR-011`, `QUAN-11`) was built to
avoid.

Verified before adoption, not assumed: the schema has no `CHECK`
constraint requiring `min < max`, and nothing in `quantivis_core`
samples a distribution from these columns — cascade and correlation
math always consume a single point value at simulation time. A
degenerate range is therefore safely representable today.

Consequence: every seeded `cascade_rule_defaults`/`correlation_defaults`
row is documented, in both the seed script and its commit message, as
a single reference-calibration anchor from one validated historical
calibration exercise — not an industry-benchmarked empirical range. To
be widened once real multi-organisation calibration data exists across
more than one customer.
