# ADR-015

Decision: "Residual Exposure Fraction" is adopted as the standard,
explicit, per-FAIR-parameter term for what a control's calibration
adjustment computes — but it is explanatory terminology, not a new
persisted schema concept. No `calibration_factor` column is added
anywhere. The fraction is computed transiently inside the Calibration
Engine and surfaced to the Review Gate as an explanation; only the
resulting absolute FAIR values are stored, in `calibrated_scenarios`'
already-existing columns.

Reason: direct investigation (prompted by a proposal to introduce a
normalised 0–1 calibration layer) found this was not a new mechanism —
`fair_mapping_rules.adjustment_value` with `adjustment_type=
"multiplier"` already computes exactly this, mathematically, for every
one of the 40 seeded rows. Adopting the concept meant adopting clearer
language and an explicit definition, not new data:

- **Precise definition**: for one FAIR parameter on one scenario, the
  fraction of that parameter's Reference Model v1 (`ADR-014`) baseline
  value that remains after applying the organisation's control
  environment. 1.0 = unadjusted (no applicable control found, or none
  in place).
- **Critical distinction, stated explicitly to prevent misreading**:
  this is not the same *kind* of quantity across every parameter. For
  Vulnerability — which FAIR already defines as a 0–1 probability — a
  residual-exposure-fraction of 0.34 genuinely does mean "34%
  probability, post-adjustment." For TEF (events/year) or Loss
  Magnitude (currency), 0.34 means "34% of the reference value for
  that parameter," never a probability of anything. Only Vulnerability
  is dimensionally a probability at all. This distinction must survive
  into Review Gate (`QUAN-14`) UI copy, not just internal documentation
  — logged as a requirement against that ticket specifically, since no
  Review Gate design exists yet to update directly.

No persisted schema concept, because a stored-but-derived value
duplicates the same failure mode already designed out of
`quantivis_core.types.Scenario.lef` (a derived property, not a stored
field, specifically to prevent the value going stale relative to its
inputs). Storing only the final absolute value keeps one source of
truth; anything transiently computed and re-displayed for
explainability can never drift out of sync with what produced it.

**Applicability**: `fair_mapping_rules` had no data linking a rule to
which risk models it adjusts — "MFA applies to BEC, Ransomware,
Third-party/API Compromise" existed only as prose. A new join table,
`fair_mapping_rule_applicability(fair_mapping_rule_id, risk_model_id)`,
records this — not a denormalized column repeating rationale/citation
text per scenario, so a future citation correction only needs to
change in one place. Status as of this writing: 4 of 10 controls'
applicability was already unambiguous in the source document (MFA, SAT,
Backups, EDR); the remaining 6 required an explicit Quantivis
modelling judgment call (PAM, WAF, SIEM, MDR, Secure Email Gateway,
Incident Response Plan), made and documented directly in
`fair_mapping_rules_final_v2.md`, visually and textually distinguished
from the citation-backed adjustment values themselves — these 6 are
architectural/product judgment, not sourced research, and must never
be presented to an examiner as equivalent in evidentiary weight.

**Control compounding**: when multiple rules target the same FAIR
parameter on the same scenario (confirmed to occur — e.g. MFA and
Security Awareness Training both adjusting Ransomware's Vulnerability),
effects compound multiplicatively, treated as independent risk-
reduction layers. This remains an explicit, stated Quantivis modelling
assumption, not an empirically validated fact — no citation supports
that two independently-measured control effects combine by simple
multiplication when the underlying mechanisms may overlap (e.g. MFA
and PAM both touching account-compromise-adjacent vulnerability could
overstate combined benefit). Not changed by the Residual Exposure
Fraction terminology; the arithmetic is identical either way.

Consequence: the Calibration Engine (`QUAN-13`) reads Reference Model
v1 baseline values (`ADR-014`), applies each parameter's applicable
`fair_mapping_rules` rows (via the new applicability join table) as a
multiplicative chain, and writes only the resulting absolute FAIR
values into `calibrated_scenarios`. The Review Gate (`QUAN-14`) must
show the organisation's answer, the applicable rule, the computed
Residual Exposure Fraction, the resulting absolute FAIR value, and the
rule's rationale/citation together — the fraction adds explanatory
context, it does not replace the absolute number that actually drives
the simulation.
