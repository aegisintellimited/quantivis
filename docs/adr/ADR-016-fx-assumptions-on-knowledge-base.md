# ADR-016

Decision: Global FX assumptions (fx_min, fx_ml, fx_max, base_fx) live
on KnowledgeBaseVersion, not on RiskModel or Assessment.

Reason: An FX rate is an organisation-agnostic market fact -- it isn't
something an organisation's security controls affect, and unlike TEF,
Vulnerability, or Loss Magnitude, it isn't specific to any one
scenario. quantivis_core.simulation.run_simulation() already reflects
this: fx_min/fx_ml/fx_max/base_fx are top-level parameters to a single
simulation run, applied uniformly across every scenario in that run,
not per-Scenario fields. Attaching them to RiskModel would incorrectly
imply a per-scenario FX assumption that doesn't exist in the model;
attaching them to Assessment would incorrectly imply they're
organisation-specific, when they're actually a shared market
assumption every assessment calibrated against the same Knowledge
Base version should see identically -- the same reasoning that
already puts cascade/correlation *structure* on the Knowledge Base
(ADR-004) rather than per-assessment.

These are "Reference Model v1" values, same honesty framing as
RiskModel's own baseline_* columns (ADR-014): Quantivis's own
internally-authored starting assumption, sourced from the reference
workbook's "FX Assumptions" sheet -- not a live market feed, not
empirically validated. To be replaced or supplemented (e.g. a live FX
data source, or per-assessment override) as real evidence or product
need accumulates -- not decided now, since no such need exists yet.

Consequence:
- knowledge_base_versions gains four nullable columns (migration
  0006), populated by a standalone seed script, same schema/data split
  as every other Knowledge-Base-level fixture value in this project.
- A future simulation adapter reads these once per run from the
  assessment's pinned knowledge_base_version_id (ADR-011), the same
  way it already reads cascade/correlation defaults from that version.
