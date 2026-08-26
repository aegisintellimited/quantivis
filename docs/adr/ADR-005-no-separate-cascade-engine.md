# ADR-005

Decision: Cascade rules and correlated-shock simulation remain modules
inside Quantivis Core (e.g. `quantivis_core.cascades`,
`quantivis_core.correlation`), not a separate engine or service.

Reason: Both already exist as isolated, pure-compute functions with no
Excel or I/O coupling in the current implementation. Extracting them
into named modules within Core gives the testability and optional
runtime behaviour (already exposed today as `--correlated` /
`--no-correlated`) that motivated the "separate engine" idea, without
introducing a second codebase or service boundary. A second engine would
directly contradict ADR-001 (modular monolith: one API, one database,
one deployment).

Consequence: both remain toggleable at simulation time, but are owned,
tested, and versioned as part of Quantivis Core — not as independent
products.
