"""
Defence-failure application, extracted from the block inlined in
legacy-engine/cyber_loss_monte_carlo_finalv5.py's run_simulation() (QUAN-3).
Given the same module-boundary treatment as cascades.py: this exact logic
already hid a real, shipped bug (QUAN-31 — the "ALL" wildcard was silently
dropped both at read time and at application time), so it gets the same
"independently testable, not just implicitly exercised" treatment.

RNG consumption is ported exactly as written in the legacy source: for
EVERY defence failure, `occurs = rng.random(n_trials) < base_probability`
is drawn UNCONDITIONALLY, before any check of whether `affected_code`
matches anything. A failure whose affected_code matches no scenario still
consumes an n_trials-sized draw — it just has no effect, since nothing
gets added to the result. This is a real difference from cascades.py's
apply_cascade_rules, which skips its rng.poisson() call entirely when a
rule matches no scenario or never triggers — do not "fix" this into a
skip-if-unmatched pattern, it would desynchronize the RNG stream from the
legacy engine's actual behavior.
"""
from __future__ import annotations

import numpy as np

from quantivis_core.types import ALL_SCENARIOS, DefenceFailure, Scenario


def apply_defence_failures(
    rng: np.random.Generator,
    scenarios: list[Scenario],
    defence_failures: list[DefenceFailure],
    n_trials: int,
) -> np.ndarray:
    """Returns a NEW (n_trials, n_scenarios) array of vulnerability-uplift
    values contributed by defence failures — one column per scenario, zero
    where no failure applies. Does not mutate any input (package
    convention, see quantivis_core/__init__.py).

    An "ALL" failure (affected_code == ALL_SCENARIOS) adds its uplift to
    every column using the SAME `occurs` draw for that failure — one
    systemic failure event per trial, not an independent coin-flip per
    scenario (matches Control.applies_to_code's "ALL" convention). A
    named-scenario failure adds only to its own column. Multiple failures
    affecting the same scenario accumulate additively (+=), exactly as the
    legacy code does — an "ALL" failure and a named failure targeting the
    same scenario both contribute, they don't overwrite each other.
    """
    n_scen = len(scenarios)
    result = np.zeros((n_trials, n_scen))
    code_to_idx = {s.code: i for i, s in enumerate(scenarios)}

    for failure in defence_failures:
        occurs = rng.random(n_trials) < failure.base_probability
        if failure.affected_code == ALL_SCENARIOS:
            for idx in range(n_scen):
                result[:, idx] += np.where(occurs, failure.vulnerability_uplift, 0.0)
        else:
            idx = code_to_idx.get(failure.affected_code)
            if idx is not None:
                result[:, idx] += np.where(occurs, failure.vulnerability_uplift, 0.0)

    return result
