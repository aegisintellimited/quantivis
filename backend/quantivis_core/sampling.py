"""
Core sampling primitive, ported from legacy-engine/cyber_loss_monte_carlo_finalv5.py
with no numeric changes (QUAN-3).

pert_sample is the smallest, purest piece of the engine — deterministic
given a seeded `numpy.random.Generator` — and was ported first specifically
as an early canary: if a seeded draw doesn't reproduce bit-for-bit here,
nothing built on top of it will either (see
quantivis_core/tests/test_sampling.py's golden-master comparison).

Correlation-specific sampling (nearest_valid_correlation_matrix,
draw_correlated_shocks) lives in quantivis_core/correlation.py, per
ADR-005's module naming, not here.
"""
from __future__ import annotations

import numpy as np


def pert_sample(rng: np.random.Generator, mn, ml, mx, size):
    """Modified-PERT (beta) sample between mn and mx, peaked at ml."""
    mn = np.asarray(mn, dtype=float)
    ml = np.asarray(ml, dtype=float)
    mx = np.asarray(mx, dtype=float)
    span = mx - mn
    if np.isscalar(span):
        span = np.array(span)
    if float(span) <= 0:
        return np.full(size, float(mn))
    alpha = 1 + 4 * (ml - mn) / span
    beta = 1 + 4 * (mx - ml) / span
    alpha = max(alpha, 1e-3)
    beta = max(beta, 1e-3)
    draws = rng.beta(alpha, beta, size=size)
    return mn + draws * span
