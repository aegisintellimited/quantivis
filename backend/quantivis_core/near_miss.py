"""
Near-miss vulnerability adjustment, ported from
legacy-engine/cyber_loss_monte_carlo_finalv5.py's apply_near_miss_adjustment()
(QUAN-3), with no numeric changes.

Called before run_simulation, not from within it — same as validate_scenarios,
this is a pre-simulation calibration step, not part of the Monte Carlo loop
itself. It is purely deterministic: no RNG involvement at all, unlike
cascades/defence_failures, so there is no RNG-consumption question to verify
here — "bit-exact vs legacy" for this module means a plain deterministic
equality check against the legacy function's output.

near_miss_counts is a separate dict[str, int] keyed by Scenario.code, not a
field on Scenario itself, following the precedent set by BusinessInterruption
(types.py): an external calibration input with no home in the M3 schema
(docs/SCHEMA.md's CalibratedScenario has no near-miss field, same gap as
Business Interruption), kept as a loosely-coupled parallel structure rather
than growing Scenario's own field list for a feature whose long-term schema
placement isn't settled.
"""
from __future__ import annotations

import dataclasses

from quantivis_core.types import Scenario


@dataclasses.dataclass(frozen=True)
class NearMissAdjustment:
    """One scenario's vulnerability bump from crossing the near-miss threshold."""

    scenario_code: str
    near_miss_count: int
    old_vulnerability: float
    new_vulnerability: float


def apply_near_miss_adjustment(
    scenarios: list[Scenario],
    near_miss_counts: dict[str, int],
    threshold: int = 3,
    uplift: float = 0.10,
) -> tuple[list[Scenario], list[NearMissAdjustment]]:
    """Returns a NEW scenario list (package convention — see
    quantivis_core/__init__.py) with Vulnerability multiplied by (1 + uplift)
    for any scenario whose near-miss count meets `threshold`, capped at 1.0,
    plus a list of the adjustments actually made (for reporting).

    Unlike the legacy version, there is no manual `lef` recompute here —
    `dataclasses.replace()` only changes `vulnerability`, and Scenario.lef is
    a derived property (tef_ml x vulnerability), so it can never go stale.

    If near_miss_counts is empty, returns `scenarios` itself unchanged (not
    a copy) — safe because Scenario is frozen/immutable, so there's nothing
    to protect against by copying an untouched list.
    """
    if not near_miss_counts:
        return scenarios, []

    adjusted: list[Scenario] = []
    changes: list[NearMissAdjustment] = []
    for s in scenarios:
        count = near_miss_counts.get(s.code, 0)
        if count >= threshold:
            old_vuln = s.vulnerability
            new_vuln = min(old_vuln * (1 + uplift), 1.0)
            adjusted.append(dataclasses.replace(s, vulnerability=new_vuln))
            changes.append(
                NearMissAdjustment(
                    scenario_code=s.code,
                    near_miss_count=count,
                    old_vulnerability=old_vuln,
                    new_vulnerability=new_vuln,
                )
            )
        else:
            adjusted.append(s)

    return adjusted, changes
