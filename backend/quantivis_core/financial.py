"""
Post-simulation financial adjustments: insurance recovery, discounting,
and capital-impact exceedance -- ported from
legacy-engine/cyber_loss_monte_carlo_finalv5.py (QUAN-3), with no numeric
changes. Deferred-but-extracted per ADR-010: no endpoint, no UI, no
wiring to anything yet.

All three operate purely on an already-computed loss array (or a dict of
per-scenario arrays shaped exactly like SimulationResult's own fields)
-- confirmed by direct source read, not assumed from names -- and never
call run_simulation, apply_cascade_rules, apply_defence_failures, or any
other stochastic Core function. None contain RNG or stochastic draws.
"""
from __future__ import annotations

import dataclasses

import numpy as np


def apply_insurance(gross_loss, deductible, limit, coinsurance_pct: float = 0.0):
    """Net loss after insurance recovery.

    Returns gross_loss unchanged -- as an independent copy, not the same
    array object -- if deductible or limit is not configured (exact
    legacy copy semantics: a caller mutating the return must not affect
    the input).
    """
    gross_loss = np.asarray(gross_loss, dtype=float)
    if deductible is None or limit is None:
        return gross_loss.copy()
    recoverable = np.minimum(np.maximum(gross_loss - deductible, 0.0), limit)
    insurer_payout = recoverable * (1 - coinsurance_pct)
    return gross_loss - insurer_payout


def apply_discounting(per_scenario_secondary, discount_rate, years=(0, 1, 2, 3)):
    """Returns (undiscounted_total, discounted_total).

    If discount_rate is zero/falsy, both values are numerically equal
    but independent array objects (exact legacy copy semantics) -- no
    discounting applied, but the two returned arrays don't alias.
    """
    undiscounted_total = (
        np.sum(list(per_scenario_secondary.values()), axis=0) if per_scenario_secondary else np.zeros(0)
    )
    if not discount_rate:
        return undiscounted_total, undiscounted_total.copy()

    n_years = len(years)
    share_per_year = 1.0 / n_years
    discount_factors = [1.0 / ((1 + discount_rate) ** y) for y in years]
    blended_factor = sum(share_per_year * df for df in discount_factors)
    discounted_total = undiscounted_total * blended_factor
    return undiscounted_total, discounted_total


@dataclasses.dataclass(frozen=True)
class CapitalParams:
    risk_appetite_pct: float | None
    capital_base: float | None
    tax_rate: float = 0.0


@dataclasses.dataclass(frozen=True)
class CapitalImpactResult:
    threshold: float
    tax_rate: float
    prob_exceedance: float
    after_tax_loss: np.ndarray
    exceeds_tolerance: bool
    """prob_exceedance > tolerance_pct -- surfaces the legacy code's
    inline `if prob_exceedance > 0.05: logger.warning(...)` signal via
    the return value instead of a dropped log call (package convention,
    quantivis_core/__init__.py), same treatment draw_correlated_shocks's
    repair flag already got."""


def run_capital_impact(
    net_loss,
    capital_params: CapitalParams,
    tolerance_pct: float = 0.05,
) -> CapitalImpactResult | None:
    """Returns None if risk_appetite_pct or capital_base is not
    configured, matching legacy exactly.

    tolerance_pct makes the legacy function's hardcoded 5% threshold an
    explicit parameter. Legacy never accepted this as an input at all --
    it was an inline literal (`prob_exceedance > 0.05`) with no
    validation of any kind applied to it. No bounds validation is added
    here either: legacy never validated this value (it was never a
    value, just a literal), so adding validation now would be a new
    behavioral restriction legacy never had, not a preserved one.
    """
    if capital_params.risk_appetite_pct is None or capital_params.capital_base is None:
        return None

    tax_rate = capital_params.tax_rate or 0.0
    after_tax_loss = net_loss * (1 - tax_rate)
    threshold = capital_params.risk_appetite_pct * capital_params.capital_base
    prob_exceedance = float((after_tax_loss > threshold).mean())

    return CapitalImpactResult(
        threshold=threshold,
        tax_rate=tax_rate,
        prob_exceedance=prob_exceedance,
        after_tax_loss=after_tax_loss,
        exceeds_tolerance=prob_exceedance > tolerance_pct,
    )
