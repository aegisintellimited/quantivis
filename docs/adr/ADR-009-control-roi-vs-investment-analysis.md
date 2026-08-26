# ADR-009

Decision: Control ROI and Investment Analysis are two distinct Decision
Analytics capabilities, not one feature described two ways.

- **Control ROI** evaluates individual controls, one at a time, against
  the same unmodified baseline. This is the existing `run_control_roi()`
  behaviour: for each control, apply only its own remaining
  Current→Target effectiveness gap, compare to baseline, rank by ROI.
  No engine change required.
- **Investment Analysis** evaluates combinations (portfolios) of
  controls, applying several controls' incremental reductions
  simultaneously in one simulation run, against a budget constraint.
  This is new engine work — the current engine has no function that
  stacks multiple controls' effects together; each is currently
  evaluated independently against the same baseline.
- **What-if Analysis** is not a third user-facing feature. It is the
  underlying simulation capability (run a variant scenario set, compare
  to baseline) that both Control ROI and Investment Analysis call under
  the hood — matching the engine's existing `--what-if` flag.

Reason: collapsing these into one feature or one label risks either
overstating what already exists (Control ROI's single-control ranking
is not the same computation as a budget-constrained bundle) or
underbuilding what a CISO actually needs (a ranked list of individual
controls doesn't answer "what should I fund this year with my actual
budget").

Consequence: Investment Analysis requires new engine code
(a bundled-control variant runner) before it needs any UI. Control ROI
ships as-is.
