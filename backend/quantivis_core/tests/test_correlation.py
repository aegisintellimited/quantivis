"""Tests for quantivis_core.correlation."""
from __future__ import annotations

import numpy as np

from quantivis_core.correlation import draw_correlated_shocks, nearest_valid_correlation_matrix
from quantivis_core.tests._legacy_engine import load_legacy_engine

SEED = 42


def test_nearest_valid_correlation_matrix_matches_legacy():
    legacy = load_legacy_engine()
    # Mutually inconsistent for 3 scenarios: two strong positive links and one
    # strong negative link between the same three cannot all be true at once.
    matrix = np.array([
        [1.0, 0.9, 0.9],
        [0.9, 1.0, -0.9],
        [0.9, -0.9, 1.0],
    ])
    repaired_a, modified_a = nearest_valid_correlation_matrix(matrix)
    repaired_b, modified_b = legacy.nearest_valid_correlation_matrix(matrix)
    assert modified_a == modified_b is True
    np.testing.assert_array_equal(repaired_a, repaired_b)


def test_nearest_valid_correlation_matrix_leaves_valid_matrix_unchanged():
    matrix = np.array([[1.0, 0.5], [0.5, 1.0]])
    repaired, was_modified = nearest_valid_correlation_matrix(matrix)
    assert was_modified is False
    np.testing.assert_array_equal(repaired, matrix)


def test_draw_correlated_shocks_matches_legacy_exact():
    legacy = load_legacy_engine()
    matrix = np.array([
        [1.0, 0.55, 0.05],
        [0.55, 1.0, 0.1],
        [0.05, 0.1, 1.0],
    ])

    rng_a = np.random.default_rng(SEED)
    shocks_a, modified_a = draw_correlated_shocks(rng_a, matrix, n_trials=1_000, n_scen=3)

    rng_b = np.random.default_rng(SEED)
    shocks_b = legacy.draw_correlated_shocks(rng_b, matrix, n_trials=1_000, n_scen=3)

    np.testing.assert_array_equal(shocks_a, shocks_b)
    assert modified_a is False


def test_draw_correlated_shocks_stays_within_bounds():
    rng = np.random.default_rng(7)
    matrix = np.eye(4)
    shocks, _ = draw_correlated_shocks(rng, matrix, n_trials=2_000, n_scen=4)
    assert shocks.min() >= 0.2
    assert shocks.max() <= 3.0
