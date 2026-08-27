"""
Tests for quantivis_core.sampling.pert_sample — the RNG-canary step of the
QUAN-3 extraction. If this doesn't reproduce bit-for-bit, nothing built on
top of it will either.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pytest

from quantivis_core.sampling import pert_sample
from quantivis_core.tests._legacy_engine import load_legacy_engine

FIXTURE_DIR = pathlib.Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "golden_master"
GOLDEN_MASTER_LATEST = FIXTURE_DIR / "golden_master_v4_seed42_trials10000.npz"

# From legacy-engine/read_fx() against legacy-engine/Cyber_Loss_Model_fixed.xlsx's
# "FX Assumptions" tab — the exact inputs the golden-master fixture's
# `fx_draws` array was produced from (unchanged across v2/v3/v4 — none of
# those fixes touched read_fx). Update this filename whenever the golden
# master is recaptured to a new version. Hardcoded
# rather than re-read from the workbook here, since quantivis_core (and its
# tests) has no openpyxl/Excel dependency by design (ADR-003).
FX_MIN, FX_ML, FX_MAX = 1385, 1550, 2300
N_TRIALS = 10_000
SEED = 42


def test_pert_sample_reproduces_golden_master_fx_draws():
    """The real canary: pert_sample's very first call in run_simulation
    produces fx_draws, before anything else touches the rng. If this
    doesn't match the committed fixture exactly, the port has already
    drifted at the simplest possible function."""
    if not GOLDEN_MASTER_LATEST.exists():
        pytest.skip(f"golden master fixture not found at {GOLDEN_MASTER_LATEST}")

    rng = np.random.default_rng(SEED)
    fx_draws = pert_sample(rng, FX_MIN, FX_ML, FX_MAX, N_TRIALS)

    with np.load(GOLDEN_MASTER_LATEST) as data:
        expected = data["fx_draws"]

    np.testing.assert_array_equal(fx_draws, expected)


def test_pert_sample_matches_legacy_exact():
    rng_a = np.random.default_rng(123)
    rng_b = np.random.default_rng(123)
    legacy = load_legacy_engine()

    a = pert_sample(rng_a, 10.0, 50.0, 200.0, 5_000)
    b = legacy.pert_sample(rng_b, 10.0, 50.0, 200.0, 5_000)
    np.testing.assert_array_equal(a, b)


def test_pert_sample_degenerate_range_returns_constant():
    rng = np.random.default_rng(1)
    result = pert_sample(rng, 10.0, 10.0, 10.0, 100)
    assert np.all(result == 10.0)
