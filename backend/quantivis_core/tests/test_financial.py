"""
Tests for quantivis_core.financial.

All three functions are real top-level functions in the legacy module, so
comparisons use a LIVE IMPORT via load_legacy_engine() (same pattern as
sampling.py, near_miss.py, control_roi.py), not a hand-transcribed
reimplementation. No RNG anywhere in any of the three -- comparisons are
plain deterministic value equality, no RNG-consumption check needed.
"""
from __future__ import annotations

import numpy as np

from quantivis_core.financial import CapitalImpactResult, CapitalParams, apply_discounting, apply_insurance, run_capital_impact
from quantivis_core.tests._legacy_engine import load_legacy_engine

GROSS_LOSS = np.array([0.0, 500_000.0, 1_000_000.0, 5_000_000.0, 20_000_000.0])


# --- apply_insurance ---

def test_apply_insurance_not_configured_matches_legacy_and_copies():
    legacy = load_legacy_engine()

    result = apply_insurance(GROSS_LOSS, None, None)
    legacy_result = legacy.apply_insurance(GROSS_LOSS, None, None)

    np.testing.assert_array_equal(result, legacy_result)
    np.testing.assert_array_equal(result, GROSS_LOSS)
    assert result is not GROSS_LOSS  # copy semantics: independent object
    result[0] = 999.0
    assert GROSS_LOSS[0] == 0.0  # mutating the return must not affect the input


def test_apply_insurance_deductible_and_limit_matches_legacy():
    legacy = load_legacy_engine()
    deductible, limit = 1_000_000.0, 10_000_000.0

    result = apply_insurance(GROSS_LOSS, deductible, limit)
    legacy_result = legacy.apply_insurance(GROSS_LOSS, deductible, limit)

    np.testing.assert_array_equal(result, legacy_result)
    # Loss below deductible: fully retained (no recovery).
    assert result[1] == GROSS_LOSS[1]
    # Loss above deductible+limit: recovery caps at `limit`.
    assert result[4] == GROSS_LOSS[4] - limit


def test_apply_insurance_coinsurance_matches_legacy():
    legacy = load_legacy_engine()
    deductible, limit, coinsurance_pct = 1_000_000.0, 10_000_000.0, 0.2

    result = apply_insurance(GROSS_LOSS, deductible, limit, coinsurance_pct=coinsurance_pct)
    legacy_result = legacy.apply_insurance(GROSS_LOSS, deductible, limit, coinsurance_pct=coinsurance_pct)

    np.testing.assert_array_equal(result, legacy_result)
    # Coinsurance means the insurer pays less than 100% of the recoverable amount.
    no_coinsurance = apply_insurance(GROSS_LOSS, deductible, limit, coinsurance_pct=0.0)
    assert np.all(result >= no_coinsurance)


# --- apply_discounting ---

SECONDARY = {
    "ransomware": np.array([100_000.0, 200_000.0, 300_000.0]),
    "ddos": np.array([10_000.0, 20_000.0, 30_000.0]),
}


def test_apply_discounting_zero_rate_matches_legacy_and_copies():
    legacy = load_legacy_engine()

    undiscounted, discounted = apply_discounting(SECONDARY, 0.0)
    legacy_undiscounted, legacy_discounted = legacy.apply_discounting(SECONDARY, 0.0)

    np.testing.assert_array_equal(undiscounted, legacy_undiscounted)
    np.testing.assert_array_equal(discounted, legacy_discounted)
    np.testing.assert_array_equal(undiscounted, discounted)
    assert discounted is not undiscounted  # copy semantics: independent objects
    discounted[0] = -1.0
    assert undiscounted[0] != -1.0  # mutating one must not affect the other


def test_apply_discounting_nonzero_rate_matches_legacy():
    legacy = load_legacy_engine()
    discount_rate = 0.08

    undiscounted, discounted = apply_discounting(SECONDARY, discount_rate)
    legacy_undiscounted, legacy_discounted = legacy.apply_discounting(SECONDARY, discount_rate)

    np.testing.assert_array_equal(undiscounted, legacy_undiscounted)
    np.testing.assert_array_equal(discounted, legacy_discounted)
    assert np.all(discounted < undiscounted)  # discounting always reduces future secondary loss


def test_apply_discounting_custom_years_matches_legacy():
    legacy = load_legacy_engine()
    discount_rate, years = 0.05, (0, 1, 2, 3, 4, 5)

    undiscounted, discounted = apply_discounting(SECONDARY, discount_rate, years=years)
    legacy_undiscounted, legacy_discounted = legacy.apply_discounting(SECONDARY, discount_rate, years=years)

    np.testing.assert_array_equal(undiscounted, legacy_undiscounted)
    np.testing.assert_array_equal(discounted, legacy_discounted)


# --- run_capital_impact ---

NET_LOSS = np.array([1_000_000.0] * 90 + [50_000_000.0] * 10)  # 10% of trials exceed a mid threshold


def _legacy_capital_params(params: CapitalParams) -> dict:
    return dict(risk_appetite_pct=params.risk_appetite_pct, capital_base=params.capital_base, tax_rate=params.tax_rate)


def test_run_capital_impact_missing_params_returns_none_matches_legacy():
    legacy = load_legacy_engine()

    params = CapitalParams(risk_appetite_pct=None, capital_base=10_000_000.0)
    result = run_capital_impact(NET_LOSS, params)
    legacy_result = legacy.run_capital_impact(NET_LOSS, _legacy_capital_params(params))

    assert result is None
    assert legacy_result is None


def test_run_capital_impact_normal_calculation_matches_legacy_default_tolerance():
    legacy = load_legacy_engine()

    params = CapitalParams(risk_appetite_pct=0.3, capital_base=10_000_000.0, tax_rate=0.2)
    result = run_capital_impact(NET_LOSS, params)  # default tolerance_pct=0.05
    legacy_result = legacy.run_capital_impact(NET_LOSS, _legacy_capital_params(params))

    assert result.threshold == legacy_result["threshold"]
    assert result.tax_rate == legacy_result["tax_rate"]
    assert result.prob_exceedance == legacy_result["prob_exceedance"]
    np.testing.assert_array_equal(result.after_tax_loss, legacy_result["after_tax_loss"])
    # Legacy's hardcoded comparison is `prob_exceedance > 0.05` -- default
    # tolerance_pct=0.05 must reproduce that exact boolean.
    assert result.exceeds_tolerance == (legacy_result["prob_exceedance"] > 0.05)


def test_exceedance_below_tolerance():
    # Threshold set high enough that ~0% of trials exceed it.
    params = CapitalParams(risk_appetite_pct=10.0, capital_base=10_000_000.0)
    result = run_capital_impact(NET_LOSS, params, tolerance_pct=0.05)
    assert result.prob_exceedance <= 0.05
    assert result.exceeds_tolerance is False


def test_exceedance_above_tolerance():
    # Threshold set low enough that most trials exceed it.
    params = CapitalParams(risk_appetite_pct=0.05, capital_base=10_000_000.0)
    result = run_capital_impact(NET_LOSS, params, tolerance_pct=0.05)
    assert result.prob_exceedance > 0.05
    assert result.exceeds_tolerance is True


def test_custom_tolerance_pct_changes_the_flag_not_the_probability():
    params = CapitalParams(risk_appetite_pct=0.3, capital_base=10_000_000.0)
    default_result = run_capital_impact(NET_LOSS, params, tolerance_pct=0.05)
    custom_result = run_capital_impact(NET_LOSS, params, tolerance_pct=0.5)

    # Same underlying calculation regardless of tolerance_pct (prob_exceedance
    # is ~0.10 for this NET_LOSS/params combination)...
    assert default_result.prob_exceedance == custom_result.prob_exceedance
    assert default_result.threshold == custom_result.threshold
    # ...only the flag depends on the threshold: 0.10 > 0.05 is True,
    # 0.10 > 0.5 is False.
    assert default_result.exceeds_tolerance is True
    assert custom_result.exceeds_tolerance is False


def test_default_tolerance_pct_is_0_05():
    params = CapitalParams(risk_appetite_pct=0.3, capital_base=10_000_000.0)
    default_call = run_capital_impact(NET_LOSS, params)
    explicit_call = run_capital_impact(NET_LOSS, params, tolerance_pct=0.05)
    assert default_call.exceeds_tolerance == explicit_call.exceeds_tolerance
    assert default_call.prob_exceedance == explicit_call.prob_exceedance
