# ADR-010

Decision: Insurance and Capital modelling are out of scope for the
Quantivis MVP, despite both existing today as working engine
functionality (`apply_insurance()`, `run_capital_impact()`) and despite
Insurance Optimiser being named a flagship feature in the original
platform brief.

Mandatory consequence: every loss figure the MVP's Reporting stage
displays (Expected Annual Loss, P95, P99, scenario-level losses) MUST be
explicitly labeled as gross of insurance — e.g. "Expected Annual Loss
(before insurance recovery): ₦39.8bn" — never presented as a bare
number that could be read as net exposure. The current workbook and
engine already compute net-of-insurance figures for organisations that
supply insurance terms; omitting insurance from the MVP without this
label risks an executive reading a gross figure as their actual
exposure, understating how much of that risk is already covered.

Reason: reducing MVP scope is reasonable discipline (Principle 11 — one
problem solved exceptionally well before the next). The mislabeling risk
this creates is not, and must be closed by a labeling rule rather than
left as an implicit gap.

Status: deferred to a post-MVP phase, not permanently removed from the
platform's scope. Revisit alongside Backtest/Incident History (ADR-007)
once the MVP's core Assessment → Calibration → Core → Decision
Analytics → Reporting path is validated with real users.
