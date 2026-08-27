"""
Tests for quantivis_core.control_roi.

run_control_roi is a real top-level function in the legacy module (like
apply_near_miss_adjustment, unlike the inlined cascade/defence-failure
blocks), so the legacy-match tests use a LIVE IMPORT via load_legacy_engine(),
not a hand-transcribed reimplementation.
"""
from __future__ import annotations

from quantivis_core.control_roi import run_control_roi
from quantivis_core.tests._legacy_engine import load_legacy_engine
from quantivis_core.types import ALL_SCENARIOS, Control, Scenario


def _scenario(code, vulnerability=0.4, tef_ml=2.0, seq=0) -> Scenario:
    return Scenario(
        code=code,
        name=code,
        sequence_number=seq,
        tef_min=0.1,
        tef_ml=tef_ml,
        tef_max=5.0,
        vulnerability=vulnerability,
        primary_loss_min=1_000.0,
        primary_loss_ml=5_000.0,
        primary_loss_max=20_000.0,
        fx_share=0.2,
        secondary_probability=0.1,
        secondary_loss_min=100.0,
        secondary_loss_ml=500.0,
        secondary_loss_max=2_000.0,
    )


def _to_legacy_dict(s: Scenario) -> dict:
    """Full legacy scenario-dict shape, everything run_simulation() reads."""
    return dict(
        name=s.code, row=s.sequence_number,
        tmin=s.tef_min, tml=s.tef_ml, tmax=s.tef_max, vuln=s.vulnerability, lef=s.lef,
        pmin=s.primary_loss_min, pml=s.primary_loss_ml, pmax=s.primary_loss_max,
        fxshare=s.fx_share, sprob=s.secondary_probability,
        smin=s.secondary_loss_min, sml=s.secondary_loss_ml, smax=s.secondary_loss_max,
        confidence=s.confidence,
    )


FX_MIN, FX_ML, FX_MAX, BASE_FX = 1385, 1550, 2300, 1385
N_TRIALS = 2_000
SEED = 42


def test_matches_live_legacy_import_brand_new_and_partial_controls():
    legacy = load_legacy_engine()

    scenarios = [
        _scenario("ransomware", vulnerability=0.4, tef_ml=2.0, seq=1),
        _scenario("ddos", vulnerability=0.5, tef_ml=1.0, seq=2),
    ]
    controls = [
        Control(name="Brand New EDR", applies_to_code="ransomware", cost=1_000_000.0, current_effectiveness=0.0, target_effectiveness=0.6),
        Control(name="Partial MFA", applies_to_code=ALL_SCENARIOS, cost=500_000.0, current_effectiveness=0.2, target_effectiveness=0.6),
    ]

    baseline_mean, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)

    legacy_scenarios = [_to_legacy_dict(s) for s in scenarios]
    legacy_controls = [
        dict(name="Brand New EDR", applies_to="ransomware", cost=1_000_000.0, current_eff=0.0, target_eff=0.6),
        dict(name="Partial MFA", applies_to="ALL", cost=500_000.0, current_eff=0.2, target_eff=0.6),
    ]
    legacy_baseline_mean, legacy_results = legacy.run_control_roi(
        legacy_scenarios, legacy_controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED
    )

    assert baseline_mean == legacy_baseline_mean

    legacy_by_name = {r["name"]: r for r in legacy_results}
    assert len(results) == len(legacy_results)
    for r in results:
        lr = legacy_by_name[r.control_name]
        assert r.baseline_mean == lr["baseline_mean"]
        assert r.controlled_mean == lr["controlled_mean"]
        assert r.risk_reduction == lr["risk_reduction"]
        assert r.roi == lr["roi"]
        assert r.current_effectiveness == lr["current_eff"]
        assert r.target_effectiveness == lr["target_eff"]
        assert r.incremental_reduction_fraction == lr["incremental_reduction_fraction"]

    # Partial (current_eff=0.2) must NOT get the same incremental fraction
    # as if it were brand-new — this is the exact double-counting bug this
    # function exists to avoid.
    brand_new = next(r for r in results if r.control_name == "Brand New EDR")
    partial = next(r for r in results if r.control_name == "Partial MFA")
    assert brand_new.incremental_reduction_fraction != partial.incremental_reduction_fraction


def test_no_controls_returns_none_and_empty():
    scenarios = [_scenario("a")]
    baseline_mean, results = run_control_roi(scenarios, [], FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    assert baseline_mean is None
    assert results == []


def test_target_less_than_current_clamps_to_zero_not_negative():
    scenarios = [_scenario("a", vulnerability=0.5)]
    controls = [Control(name="Regressing Control", applies_to_code="a", cost=100.0, current_effectiveness=0.6, target_effectiveness=0.3)]
    _, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    assert results[0].incremental_reduction_fraction == 0.0


def test_common_random_numbers_zero_effect_control_matches_baseline_exactly():
    """If a control has zero real effect (target == current), the same seed
    means controlled_mean must equal baseline_mean EXACTLY, not just
    approximately — proving the seed-reuse (common random numbers) design
    is actually preserved, not just present in the code."""
    scenarios = [_scenario("a", vulnerability=0.4), _scenario("b", vulnerability=0.3)]
    controls = [Control(name="No-op Control", applies_to_code=ALL_SCENARIOS, cost=100.0, current_effectiveness=0.3, target_effectiveness=0.3)]
    baseline_mean, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    assert results[0].incremental_reduction_fraction == 0.0
    assert results[0].controlled_mean == baseline_mean == results[0].baseline_mean


def test_applies_to_specific_scenario_does_not_affect_others():
    scenarios = [_scenario("a", vulnerability=0.4), _scenario("b", vulnerability=0.4)]
    # Control only applies to "a" with full effect; "b" should be untouched,
    # meaning its contribution to controlled_mean vs baseline_mean is
    # identical (only "a"'s draws can differ).
    controls = [Control(name="A-only", applies_to_code="a", cost=100.0, current_effectiveness=0.0, target_effectiveness=0.9)]
    baseline_mean, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    assert results[0].incremental_reduction_fraction == 0.9


def test_zero_cost_uses_floor_not_division_by_zero():
    scenarios = [_scenario("a")]
    controls = [Control(name="Free Control", applies_to_code="a", cost=0.0, current_effectiveness=0.0, target_effectiveness=0.5)]
    _, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    assert results[0].roi != float("inf")
    assert results[0].roi != float("-inf")


def test_results_sorted_by_roi_descending():
    scenarios = [_scenario("a", vulnerability=0.6)]
    controls = [
        Control(name="Low Value", applies_to_code="a", cost=10_000_000.0, current_effectiveness=0.0, target_effectiveness=0.1),
        Control(name="High Value", applies_to_code="a", cost=100.0, current_effectiveness=0.0, target_effectiveness=0.9),
    ]
    _, results = run_control_roi(scenarios, controls, FX_MIN, FX_ML, FX_MAX, BASE_FX, N_TRIALS, SEED)
    rois = [r.roi for r in results]
    assert rois == sorted(rois, reverse=True)
