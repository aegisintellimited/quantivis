"""
Correlation-structure sampling, ported from
legacy-engine/cyber_loss_monte_carlo_finalv5.py with no numeric changes
(QUAN-3). Named quantivis_core.correlation per ADR-005 — cascade and
correlation logic live as their own modules inside Core, not a separate
engine or service.
"""
from __future__ import annotations

import numpy as np


def nearest_valid_correlation_matrix(matrix, min_eigenvalue: float = 1e-8):
    """Repair a symmetric matrix that isn't quite a valid (positive
    semi-definite) correlation matrix into the nearest one that is.

    Hand-entered pairwise correlations can be mutually inconsistent for 3+
    scenarios (e.g. A-B=0.9, A-C=0.9, B-C=-0.9 is not jointly achievable),
    which makes the matrix invalid for the Cholesky decomposition a proper
    multivariate draw needs. Clips any negative eigenvalues to a small
    positive floor and reconstructs, then renormalises the diagonal back to
    exactly 1.0 — preserving the relative pattern of what was entered.

    Returns (repaired_matrix, was_modified: bool).
    """
    eigenvalues, eigenvectors = np.linalg.eigh(matrix)
    was_modified = bool(np.any(eigenvalues < -1e-8))
    if not was_modified:
        return matrix, False
    clipped = np.clip(eigenvalues, min_eigenvalue, None)
    repaired = eigenvectors @ np.diag(clipped) @ eigenvectors.T
    d = np.sqrt(np.diag(repaired))
    repaired = repaired / np.outer(d, d)
    np.fill_diagonal(repaired, 1.0)
    return repaired, True


def draw_correlated_shocks(rng: np.random.Generator, correlation_matrix, n_trials: int, n_scen: int):
    """Draw per-scenario, per-trial correlated 'shock multiplier' arrays via
    a Gaussian copula: correlated standard-normal draws (Cholesky), mapped to
    a multiplier in [0.2, 3.0] (1.0 = no effect).

    Falls back to nearest_valid_correlation_matrix() if the matrix isn't
    positive semi-definite. Callers are responsible for deciding what to do
    with a repair (e.g. logging it) — this function itself doesn't log (no
    logging dependency in quantivis_core).

    Returns (shock_multipliers, was_modified: bool) — was_modified surfaces
    the nearest_valid_correlation_matrix() repair flag to the caller,
    package convention (see quantivis_core/__init__.py): return new values /
    surface state via the return, not a side effect.
    """
    repaired, was_modified = nearest_valid_correlation_matrix(correlation_matrix)

    L = np.linalg.cholesky(repaired)
    independent_normals = rng.standard_normal((n_trials, n_scen))
    correlated_normals = independent_normals @ L.T

    shock_multipliers = np.clip(1.0 + 0.25 * correlated_normals, 0.2, 3.0)
    return shock_multipliers, was_modified
