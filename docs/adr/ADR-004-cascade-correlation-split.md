# ADR-004

Decision: Cascade rules and the scenario correlation matrix are split
across two layers, following the same pattern already used for FAIR
variables (Knowledge Library holds structure, Calibration Engine holds
magnitude).

- **Knowledge Library** holds the *relationship*: which scenario pairs
  cascade into one another, and which scenarios correlate, expressed as
  industry-typical defaults (e.g. "Ransomware → Core Banking Outage:
  typical uplift range 0.3–0.5"). This is organisation-agnostic threat
  knowledge, true across any bank.
- **Calibration Engine** holds the *magnitude* actually used for a given
  organisation's simulation — accepted from the library default, or
  overridden. This is the per-organisation number (e.g. a specific
  organisation's confirmed 0.4 uplift), not shared across organisations.

Reason: Collapsing structure and magnitude into one shared value would
mean every organisation inherits one organisation's specific calibration
by default — wrong the moment a second organisation exists, and
inconsistent with how every other FAIR variable in this system already
works (Knowledge Library informs; Calibration Engine decides).

Superseded consideration: an earlier discussion considered a wholly
separate "cascade/correlation engine." Rejected — see ADR-005.
