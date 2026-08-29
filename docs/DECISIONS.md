# Engineering Decisions

Record significant engineering decisions in chronological order.

- ADR-004 — Cascade rules and correlation matrix split: structure
  (organisation-agnostic) lives in Knowledge Library, magnitude
  (organisation-specific) lives in Calibration Engine.
- ADR-005 — Cascade/correlation logic stays inside Quantivis Core as
  named modules, not a separate engine or service.
- ADR-006 — A visible human review gate sits between Calibration Engine
  and Quantivis Core; calibrated assumptions are never passed straight
  through to simulation without a checkpoint a person can see.
- ADR-007 — Incident History is per-organisation data (Assessment
  Module), not Knowledge Library content. Backtest is a Decision
  Analytics capability, not a Core calculation feature.
- ADR-008 — Deployment model: standalone install per customer for now;
  schema kept multi-tenant-ready (`organisation_id` scoping throughout)
  without building tenant isolation until a shared instance is actually
  planned.
- ADR-009 — Control ROI (individual controls) and Investment Analysis
  (bundled, budget-constrained portfolios of controls) are distinct
  Decision Analytics capabilities; What-if Analysis is the shared
  underlying simulation primitive both call, not a separate feature.
- ADR-010 — Insurance and Capital modelling out of scope for the MVP,
  deferred (not permanently removed). Mandatory: all MVP loss figures
  must be labeled gross of insurance to prevent misreading as net
  exposure.
- ADR-011 — Knowledge Base is versioned; every assessment is pinned to
  the version it was calibrated against. Knowledge Base changes (new
  scenarios, edited cascade/correlation defaults, anything) never
  retroactively affect an organisation's results — only an explicit
  re-calibration against a newer version does.
- ADR-012 — Cascade/correlation defaults are seeded as degenerate point
  anchors (min == max, the reference workbook's single value), not
  invented ranges — writing a fabricated spread around one
  organisation's already-calibrated point would repeat the
  manufactured-precision mistake the FAIR mapping citation work was
  built to avoid.
- ADR-013 — Scenario selection is evidence-first, not target-driven:
  the MVP ships 8 scenarios, not the informal ~10 target, because two
  researched candidates (AI-enhanced fraud, Shadow AI data leakage)
  didn't clear the same evidentiary bar the other 8 meet and were
  documented/deferred rather than force-filled with invented figures.
- ADR-014 — `risk_models` baseline FAIR values ("Reference Model v1")
  are sourced from the reference workbook and explicitly labeled as
  Quantivis's own internally-authored starting assumption, not an
  industry benchmark — chosen over eliciting raw baseline estimates
  from each organisation, which would have broken the Assessment
  Module's guided-questionnaire promise.
- ADR-015 — "Residual Exposure Fraction" is adopted as explanatory
  terminology for what a control's calibration adjustment computes,
  not a new persisted schema concept — only the resulting absolute
  FAIR values are stored; the fraction is computed transiently and
  must never be presented as a probability for TEF or Loss Magnitude,
  only for Vulnerability.
