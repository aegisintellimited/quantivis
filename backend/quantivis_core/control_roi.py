"""
Control ROI — baseline-vs-controlled comparison, ported from
legacy-engine/cyber_loss_monte_carlo_finalv5.py's run_control_roi() (QUAN-3),
with no numeric changes.

Two behavioral facts, easy to miss from the signature alone, verified
against the legacy source directly before building this:

1. Every call into simulation.run_simulation() from here omits
   correlation_matrix/cascade_rules/defence_failures/business_interruption
   entirely (they stay at their None/empty defaults). Baseline and every
   controlled variant are therefore a simpler, independent-scenario
   simulation — not the fully-modeled run the main pipeline uses. This is
   deliberate legacy behavior, not an oversight, and must not be "improved"
   by passing those inputs through just because they're available to a
   caller.
2. Every run_simulation() call passes `seed` directly, never a shared `rng`
   object — so baseline and every controlled variant start from a FRESH
   np.random.default_rng(seed) using the SAME seed value. This is a
   common-random-numbers technique: it's what makes baseline_mean and
   controlled_mean differ only because of the control's actual effect, not
   independent random noise. Do not thread one rng across these calls.

apply_near_miss_adjustment is not called here at all — near-miss adjustment
happens once, upstream in the pipeline, before scenarios ever reach this
function (same pattern as validate_scenarios).
"""
from __future__ import annotations

import dataclasses

import numpy as np

from quantivis_core.simulation import run_simulation
from quantivis_core.types import ALL_SCENARIOS, Control, Scenario


@dataclasses.dataclass(frozen=True)
class ControlRoiResult:
    """One control's baseline-vs-controlled comparison."""

    control_name: str
    applies_to_code: str
    cost: float
    baseline_mean: float
    controlled_mean: float
    risk_reduction: float
    roi: float
    current_effectiveness: float
    target_effectiveness: float
    incremental_reduction_fraction: float
    """Fraction of the REMAINING vulnerability (after Current Effectiveness,
    already priced into the calibrated Vulnerability) that Target
    Effectiveness closes — not a fraction of the original uncontrolled
    vulnerability. See the module-level docstring on double-counting."""


def run_control_roi(
    scenarios: list[Scenario],
    controls: list[Control],
    fx_min,
    fx_ml,
    fx_max,
    base_fx,
    n_trials: int,
    seed: int,
    reg_multiplier: float = 1.0,
) -> tuple[float | None, list[ControlRoiResult]]:
    """Returns (baseline_mean, results). baseline_mean is None and results
    is [] if controls is empty. results is sorted by ROI descending.

    Accounts for a control's Current Effectiveness — how much of its
    benefit is already reflected in the calibrated Scenario Inputs
    Vulnerability — versus its Target Effectiveness once fully deployed.
    Scenario Inputs' Vulnerability is defined as "given your CURRENT
    controls, how likely is an attempt to succeed" — today's real control
    environment is already priced into that number. A control with Current
    Effectiveness > 0 is therefore ALREADY reducing the baseline
    Vulnerability; naively re-applying its full Target Effectiveness on top
    would double-count that existing benefit.

    The correct comparison: Baseline uses today's Vulnerability exactly as
    calibrated (current_eff plays no further role — it's already embedded).
    Controlled closes the REMAINING gap between Current and Target, not the
    full Target applied from zero. A brand-new control (current_eff=0)
    closes the full gap up to target, same as before; a partially-deployed
    control only gets credit for the remaining headroom.
    """
    if not controls:
        return None, []

    baseline_run = run_simulation(scenarios, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
    baseline_mean = float(np.mean(baseline_run.total_loss))

    results: list[ControlRoiResult] = []
    for control in controls:
        current_eff = control.current_effectiveness
        target_eff = control.target_effectiveness

        # Remaining headroom: how much MORE effective this control becomes
        # versus what's already reflected in today's calibrated Vulnerability,
        # expressed as a fraction of the vulnerability that still exists after
        # Current Effectiveness's (already-priced-in) reduction — NOT as a
        # fraction of the original, uncontrolled vulnerability. If
        # target_eff < current_eff, this clamps to 0 (no further improvement
        # modelled) rather than a negative uplift — the legacy code logs a
        # warning here; quantivis_core has no logging dependency, and the
        # clamp already produces the correct value regardless, so there's
        # nothing to surface via a return value either.
        remaining_vuln_after_current = max(1.0 - current_eff, 1e-9)
        remaining_vuln_after_target = max(1.0 - target_eff, 0.0)
        incremental_reduction_fraction = 1.0 - (remaining_vuln_after_target / remaining_vuln_after_current)
        incremental_reduction_fraction = min(max(incremental_reduction_fraction, 0.0), 1.0)

        variant = []
        for s in scenarios:
            applies = control.applies_to_code == ALL_SCENARIOS or control.applies_to_code == s.code
            if applies:
                new_vuln = max(s.vulnerability * (1 - incremental_reduction_fraction), 0.0)
                variant.append(dataclasses.replace(s, vulnerability=new_vuln))
            else:
                variant.append(s)

        controlled_run = run_simulation(variant, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
        controlled_mean = float(np.mean(controlled_run.total_loss))
        risk_reduction = baseline_mean - controlled_mean
        cost = control.cost if control.cost > 0 else 1e-9
        roi = (risk_reduction - control.cost) / cost

        results.append(
            ControlRoiResult(
                control_name=control.name,
                applies_to_code=control.applies_to_code,
                cost=control.cost,
                baseline_mean=baseline_mean,
                controlled_mean=controlled_mean,
                risk_reduction=risk_reduction,
                roi=roi,
                current_effectiveness=current_eff,
                target_effectiveness=target_eff,
                incremental_reduction_fraction=incremental_reduction_fraction,
            )
        )

    results.sort(key=lambda r: r.roi, reverse=True)
    return baseline_mean, results
