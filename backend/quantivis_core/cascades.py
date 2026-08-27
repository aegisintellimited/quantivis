"""
Cascade rule application, extracted from the cascade block inlined in
legacy-engine/cyber_loss_monte_carlo_finalv5.py's run_simulation() (QUAN-3,
ADR-005 — cascade logic lives in its own named module inside Core, not a
separate engine).

RNG consumption is ported exactly as written in the legacy source, verified
against it directly (not from memory) before implementing: for each cascade
rule, `extra_lam` is a SCALAR (base_lam * uplift, both plain floats — not a
per-trial array), and `rng.poisson(lam=extra_lam, size=n_trials)` draws one
Poisson sample for EVERY trial, triggered or not, in a single call. The
`triggered` mask is applied AFTER the draw via `np.where`, discarding
non-triggered trials' draws rather than avoiding drawing for them. This is
not a stylistic choice — an array-lambda approach (lambda=0 for
non-triggered trials) would very likely consume the underlying random
stream differently, which would make bit-exact golden-master comparison
fail even if the two approaches are distributionally equivalent.
"""
from __future__ import annotations

import numpy as np

from quantivis_core.types import CascadeRule, Scenario


class CascadeRuleOrderError(ValueError):
    """Raised when cascade_rules isn't sorted ascending by sequence_number."""


def apply_cascade_rules(
    rng: np.random.Generator,
    scenarios: list[Scenario],
    cascade_rules: list[CascadeRule],
    events_by_scenario: np.ndarray,
    stress_multiplier: float = 1.0,
) -> np.ndarray:
    """Returns a NEW events_by_scenario array with cascade-triggered extra
    events added — does not mutate the input array (package convention, see
    quantivis_core/__init__.py).

    Raises CascadeRuleOrderError if cascade_rules isn't already sorted by
    sequence_number — same "don't silently trust the caller" pattern
    validation.py uses for Scenario ordering (QUAN-5).
    """
    for i in range(len(cascade_rules) - 1):
        if cascade_rules[i].sequence_number > cascade_rules[i + 1].sequence_number:
            raise CascadeRuleOrderError(
                f"cascade_rules are not sorted by sequence_number: rule at index {i} "
                f"(seq {cascade_rules[i].sequence_number}) comes before index {i + 1} "
                f"(seq {cascade_rules[i + 1].sequence_number}). Every read feeding "
                f"quantivis_core must ORDER BY sequence_number (QUAN-5) — the caller "
                f"must sort before constructing this list."
            )

    result = events_by_scenario.copy()
    n_trials = result.shape[0]
    code_to_idx = {s.code: i for i, s in enumerate(scenarios)}

    for rule in cascade_rules:
        trig_idx = code_to_idx.get(rule.trigger_code)
        aff_idx = code_to_idx.get(rule.affected_code)
        if trig_idx is None or aff_idx is None:
            continue

        triggered = result[:, trig_idx] > 0
        if not np.any(triggered):
            continue

        base_lam = max(scenarios[aff_idx].lef, 0.0) * stress_multiplier
        extra_lam = base_lam * rule.uplift
        extra_events = rng.poisson(lam=max(extra_lam, 0.0), size=n_trials)
        result[:, aff_idx] += np.where(triggered, extra_events, 0)

    return result
