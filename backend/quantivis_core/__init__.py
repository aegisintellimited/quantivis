"""
Quantivis Core — the FAIR-based Monte Carlo simulation engine (ADR-003).

Independently testable, no Excel/openpyxl/DB dependency (ADR-003, ADR-005).
Extracted from legacy-engine/cyber_loss_monte_carlo_finalv5.py — see QUAN-3.

Package convention: functions return new values rather than mutating their
inputs (e.g. cascades.apply_cascade_rules returns a new events_by_scenario
array instead of mutating the one it's given). Established for
apply_cascade_rules specifically, then adopted as a standing convention for
everything in this package, not just that one function.
"""

__version__ = "0.1.0"


def get_engine_version() -> str:
    """Return authoritative analytical engine version for Quantivis provenance tracking."""
    return __version__
