# ADR-011

Decision: The Knowledge Base is versioned (v1.0, v1.1, ...), and every
assessment is pinned to the version it was calibrated against. Adding,
removing, or changing a scenario, cascade rule, correlation default, or
any other Knowledge Base content does not change an existing
organisation's results until that organisation is explicitly re-run
against the newer version.

Reason: Without pinning, an organisation's Expected Annual Loss can
change between reporting periods for two entirely different reasons —
their actual risk posture changed, or the platform's Knowledge Base
changed underneath them — with no way for the organisation (or Claude,
or a future engineer) to tell which happened from the numbers alone.
That ambiguity is fatal for a board-facing or examiner-facing FAIR
number: the whole point of this platform is that a CISO can defend
where a figure came from. Pinning to a version makes every historical
result reproducible indefinitely (same org, same version, same seed →
same numbers, forever) and turns "why did our number move" into an
answerable question: either the organisation re-calibrated against a
new Knowledge Base version (traceable, dated, attributable to specific
content changes), or their own assessment answers changed.

Consequence:
- Every assessment record stores a `knowledge_base_version` reference.
- Knowledge Base changes ship as a new version; they do not retroactively
  affect any assessment already calibrated against an earlier version.
- Moving an organisation to a newer Knowledge Base version is an
  explicit, visible action (re-run assessment / re-calibrate), not an
  automatic side effect of the platform being updated.
- This applies uniformly — no distinction is made between adding new
  content (e.g. a new scenario) and changing existing content (e.g. a
  cascade uplift). Both require an explicit re-calibration to take
  effect for an already-assessed organisation.

Context: chosen over auto-applying Knowledge Base updates to every
organisation's next simulation. Auto-apply was rejected because the
single-tenant-now deployment model (ADR-008) means there's currently no
scale pressure that would make version-pinning operationally expensive
(no large customer base to coordinate a rollout across), so the
reproducibility benefit is available now at low cost — and retrofitting
versioning onto assessments after the fact would be materially more
expensive than including it from the start.
