# AI Engineer Guide

**Documentation Version:** 1.0  
**Status:** Current  
**Last Updated:** September 2026

This guide is a concise operating guide for AI agents working on Quantivis. For the shortest safe orientation path, read `AGENT_START_HERE.md` first.

## Before changing code

Read, in order as relevant:

1. `README.md` — current product purpose and capabilities.
2. `PROJECT_PRINCIPLES.md` — engineering principles.
3. `ARCHITECTURE.md` — current architecture and domain boundaries.
4. `METHODOLOGY.md` — analytical methodology and epistemic boundaries.
5. `DATA_MODEL.md` — current data ownership and persistence model.
6. Relevant ADRs in `adr/` — canonical architectural decisions.
7. `DECISIONS.md` — decision index.
8. `ROADMAP.md` — product direction; use Linear for implementation status.

Historical material under `versions/` is context only and must not be treated as current implementation guidance.

## Always

- Respect the current architecture and all applicable ADRs.
- Prefer existing authoritative services over duplicate calculations or parallel code paths.
- Keep changes small and focused.
- Prefer readability over cleverness.
- Write or update tests with behavioural changes.
- Test mathematical changes against the established numerical contracts.
- Preserve analytical terminology and epistemic boundaries.
- Update documentation when architecture or externally meaningful behaviour changes.
- Verify claims against the system that actually owns the fact when practical.

## Never

- Introduce unnecessary frameworks or architectural complexity.
- Create a second risk or financial calculation engine.
- Independently recreate backend analytical calculations in the frontend.
- Treat historical documentation as current architecture.
- Modify an ADR silently to make an implementation fit; propose a new decision or reconciliation when architecture genuinely changes.
- Claim causality where the methodology supports only relative contribution.
- Describe modelled financial risk reduction as historical cash savings or avoided loss.
- Mix actual security investment accounting with prospective What-If costs.
- Treat a portfolio's prospective value as the sum of individual control ΔEAL results.
- Change Quantivis Core, FAIR mapping rules, authentication, database migrations, Knowledge Base versioning, or other high-risk analytical/security behaviour without following the repository's explicit approval and verification gates.

## Verification

Use the strongest practical evidence for the claim being made. Distinguish:

- **Implemented** — code exists.
- **Tested** — automated tests pass.
- **Verified** — behaviour was independently checked.
- **Architecturally Accepted** — architecture review is complete.
- **Closed** — implementation, verification and merge gates are complete.

A green unit test does not by itself prove real PostgreSQL behaviour, an API path, a deployment, or an end-to-end user journey.

## Git and delivery

- Work from the current `master` baseline unless an approved feature branch is required.
- Use Linear as the work-management record.
- Use ADRs as the canonical architectural decision record.
- Before a milestone is called closed, verify that the intended target branch actually contains the implementation and that the relevant tests and regression evidence pass.

For major or high-risk work, produce the implementation plan and wait for explicit approval before writing implementation code, as required by the repository's operating rules.
