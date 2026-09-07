# Golden Scenario Specification (QUAN-57A)

This directory contains the canonical deterministic Golden Scenario configuration and reference dataset for Quantivis:
- `golden_scenario_v1.json`: The authoritative contract defining inputs, parameters, and metadata for the Gateway Bank Plc reference environment.

## Conceptual Separation: Contract vs Provenance

Per the accepted QUAN-57 architectural decision:
1. **Contract (`contract` block)**:
   - Defines the immutable mathematical and contextual regression contract.
   - Pinned Knowledge Base version (`v1.0`).
   - Deterministic simulation parameters (`trials=10000`, `seed=42`, `correlated=true`).
   - Reference organisation profile (Gateway Bank Plc).
   - 10 control responses across multiple functional domains.
   - 9 security investment line items (7 NGN actual spend, 1 NGN reference cost, 1 USD actual spend).
   - Expected numerical outputs (captured and validated in Slice B).
2. **Provenance (`provenance` block)**:
   - Describes generation context: ISO timestamp, generating Git commit SHA, and generator module.
   - Provenance metadata is strictly decoupled from the mathematical contract to ensure routine regeneration or metadata updates never trigger false regression test failures.

## Systemic Common Random Numbers (CRN) Boundary

In accordance with the accepted QUAN-53 architecture:
Both baseline and residual simulations use seed 42 and the same simulation configuration, providing deterministic paired execution and common-random-number alignment at the systemic simulation layer. Strict micro-level random-stream equivalence is not assumed.
