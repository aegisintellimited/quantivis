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
