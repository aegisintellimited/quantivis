# Quantivis Agent Start Here

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

This is the shortest safe orientation path for any human or AI agent working on Quantivis.

## 1. Read in this order

1. `README.md` — product purpose, current capabilities and developer entry point.
2. `docs/PROJECT_PRINCIPLES.md` — engineering and product principles.
3. `docs/ARCHITECTURE.md` — current system architecture and domain boundaries.
4. `docs/METHODOLOGY.md` — how Quantivis models and interprets cyber risk and financial value.
5. `docs/DATA_MODEL.md` — current data ownership, lifecycle and persistence boundaries.
6. Relevant ADRs in `docs/adr/` — canonical architectural decisions for the area being changed.
7. `docs/DECISIONS.md` — chronological decision index.
8. `docs/ROADMAP.md` — current product direction. Use Linear for implementation status and delivery sequencing.

Historical material under `docs/versions/` is context only. Do not treat it as current architecture.

## 2. Current product model

Quantivis connects:

```text
Assessment
  → Knowledge Base
  → Calibration
  → Review Gate
  → Quantivis Core
  → Simulation
  → Programme Value / Control Contribution
  → Investment Analysis / What-If
  → Executive Reporting
```

There is one authoritative risk engine. Do not create a competing calculation path.

## 3. Analytical rules that must not be casually changed

- Baseline and residual risk are distinct analytical states.
- Estimated Financial Risk Reduction is modelled baseline-minus-residual EAL, not historical cash savings.
- Programme Value is retrospective; Investment Analysis is prospective.
- Actual `SecurityInvestment` accounting is separate from prospective costs.
- Portfolio prospective analysis uses one unified future state and one simulation; do not sum individual control ΔEAL values.
- Control Contribution uses relative marginal contribution and does not establish causal attribution.
- Financial results are gross of insurance recovery.
- The frontend presents authoritative backend results and must not independently recreate analytical calculations.
- Provenance and deterministic regression contracts are part of the analytical safety model.

## 4. Change discipline

Before changing code:

- identify the owning domain and relevant ADRs;
- check whether an existing service already owns the calculation or behaviour;
- define the smallest safe scope;
- identify dependencies and blast radius;
- add or update tests with the implementation where behaviour changes.

For high-risk or architectural work, follow the plan-before-code and explicit-approval requirements in the repository's agent instructions.

Do not reopen settled architecture merely because an older document proposes a different design. If the architecture genuinely needs to change, record the decision through the ADR process.

## 5. Verification discipline

Distinguish clearly between:

- **Implemented** — code exists.
- **Tested** — automated tests pass.
- **Verified** — behaviour was independently checked.
- **Architecturally Accepted** — the design has been reviewed and accepted.
- **Closed** — implementation, verification and merge gates are complete.

A passing unit test is not proof of a real database, API, deployment or end-to-end path. Verify against the system that actually owns the fact when practical.

For analytical changes, protect the numerical contract and reproducibility. For database changes, verify real PostgreSQL behaviour. For deployed changes, verify the running deployment rather than relying only on git history.

## 6. Git and Linear

- `master` is the target branch.
- Linear is the authoritative work-management record.
- ADRs are the canonical architectural decision records.
- A commit on a feature branch is not a completed milestone.
- A mergeable PR is not a completed milestone.
- A milestone is closed only after the intended target branch contains the implementation and the relevant verification evidence has passed.

When changing architecture or a milestone contract, update the relevant Linear issue and documentation rather than leaving the reasoning only in chat.

## 7. Historical documentation

`docs/versions/v0.1/` preserves the pre-v1 documentation baseline. It is retained for provenance and historical understanding, not as implementation guidance.
