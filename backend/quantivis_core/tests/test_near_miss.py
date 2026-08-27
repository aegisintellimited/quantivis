"""
Tests for quantivis_core.near_miss.

No RNG involved in this function at all — the legacy source has zero rng
calls in apply_near_miss_adjustment(), so unlike cascades.py/
defence_failures.py there is no RNG-consumption-order property to verify.

Unlike cascades/defence_failures (whose logic is inlined inside
run_simulation, with no standalone function to import), apply_near_miss_
adjustment() IS a real top-level function in the legacy module — so the
legacy-match test imports and calls it directly via load_legacy_engine(),
the same pattern test_sampling.py uses for pert_sample, rather than a
hand-transcribed reimplementation. There's no RNG check to catch a subtle
transcription error here, which makes a live import more important, not
less.
"""
from __future__ import annotations

from quantivis_core.near_miss import apply_near_miss_adjustment
from quantivis_core.tests._legacy_engine import load_legacy_engine
from quantivis_core.types import Scenario


def _scenario(code, vulnerability=0.4, tef_ml=2.0) -> Scenario:
    return Scenario(
        code=code,
        name=code,
        sequence_number=0,
        tef_min=0.1,
        tef_ml=tef_ml,
        tef_max=5.0,
        vulnerability=vulnerability,
        primary_loss_min=1.0,
        primary_loss_ml=2.0,
        primary_loss_max=3.0,
        fx_share=0.0,
        secondary_probability=0.0,
        secondary_loss_min=0.0,
        secondary_loss_ml=0.0,
        secondary_loss_max=0.0,
    )


def test_matches_live_legacy_import_when_threshold_crossed():
    legacy = load_legacy_engine()

    scenarios = [_scenario("ransomware", vulnerability=0.4, tef_ml=2.0), _scenario("ddos", vulnerability=0.5, tef_ml=1.0)]
    counts = {"ransomware": 5, "ddos": 1}

    adjusted, changes = apply_near_miss_adjustment(scenarios, counts)

    # Legacy expects dicts with (at least) "name", "vuln", "tml" — the only
    # fields its apply_near_miss_adjustment() actually reads.
    legacy_scenarios = [dict(name=s.code, vuln=s.vulnerability, tml=s.tef_ml) for s in scenarios]
    legacy_adjusted, legacy_changes = legacy.apply_near_miss_adjustment(legacy_scenarios, counts)

    assert adjusted[0].vulnerability == legacy_adjusted[0]["vuln"]
    assert adjusted[0].lef == legacy_adjusted[0]["lef"]
    assert adjusted[1].vulnerability == legacy_adjusted[1]["vuln"]  # below threshold, unchanged
    assert len(changes) == len(legacy_changes) == 1
    assert changes[0].scenario_code == legacy_changes[0][0] == "ransomware"
    assert changes[0].near_miss_count == legacy_changes[0][1]
    assert changes[0].old_vulnerability == legacy_changes[0][2]
    assert changes[0].new_vulnerability == legacy_changes[0][3] == legacy_adjusted[0]["vuln"]


def test_matches_live_legacy_import_with_custom_threshold_and_uplift():
    legacy = load_legacy_engine()

    scenarios = [_scenario("a", vulnerability=0.5)]
    counts = {"a": 1}

    adjusted, changes = apply_near_miss_adjustment(scenarios, counts, threshold=1, uplift=0.25)

    legacy_scenarios = [dict(name=s.code, vuln=s.vulnerability, tml=s.tef_ml) for s in scenarios]
    legacy_adjusted, legacy_changes = legacy.apply_near_miss_adjustment(legacy_scenarios, counts, threshold=1, uplift=0.25)

    assert adjusted[0].vulnerability == legacy_adjusted[0]["vuln"]
    assert len(changes) == len(legacy_changes) == 1


def test_matches_live_legacy_import_vulnerability_capped_at_1_0():
    legacy = load_legacy_engine()

    scenarios = [_scenario("a", vulnerability=0.98)]
    counts = {"a": 10}

    adjusted, _ = apply_near_miss_adjustment(scenarios, counts, threshold=3, uplift=0.10)

    legacy_scenarios = [dict(name=s.code, vuln=s.vulnerability, tml=s.tef_ml) for s in scenarios]
    legacy_adjusted, _ = legacy.apply_near_miss_adjustment(legacy_scenarios, counts, threshold=3, uplift=0.10)

    assert adjusted[0].vulnerability == legacy_adjusted[0]["vuln"] == 1.0


def test_below_threshold_scenario_unchanged():
    scenarios = [_scenario("a", vulnerability=0.3)]
    adjusted, changes = apply_near_miss_adjustment(scenarios, {"a": 2}, threshold=3)
    assert adjusted[0].vulnerability == 0.3
    assert adjusted[0] is scenarios[0]  # untouched path returns the same object
    assert changes == []


def test_at_threshold_boundary_triggers_adjustment():
    scenarios = [_scenario("a", vulnerability=0.3)]
    adjusted, changes = apply_near_miss_adjustment(scenarios, {"a": 3}, threshold=3, uplift=0.10)
    assert adjusted[0].vulnerability == 0.3 * 1.10
    assert len(changes) == 1


def test_lef_recomputed_automatically_via_property_no_manual_step():
    scenarios = [_scenario("a", vulnerability=0.4, tef_ml=2.0)]
    adjusted, _ = apply_near_miss_adjustment(scenarios, {"a": 5}, threshold=3, uplift=0.10)
    expected_vuln = 0.4 * 1.10
    assert adjusted[0].vulnerability == expected_vuln
    assert adjusted[0].lef == expected_vuln * 2.0  # tef_ml x vulnerability, no stale value possible


def test_empty_near_miss_counts_returns_scenarios_unchanged():
    scenarios = [_scenario("a"), _scenario("b")]
    adjusted, changes = apply_near_miss_adjustment(scenarios, {})
    assert adjusted is scenarios
    assert changes == []


def test_custom_threshold_and_uplift_parameters():
    scenarios = [_scenario("a", vulnerability=0.5)]
    adjusted, changes = apply_near_miss_adjustment(scenarios, {"a": 1}, threshold=1, uplift=0.25)
    assert adjusted[0].vulnerability == 0.5 * 1.25
    assert len(changes) == 1


def test_original_scenario_objects_never_mutated():
    original = _scenario("a", vulnerability=0.4)
    scenarios = [original]
    apply_near_miss_adjustment(scenarios, {"a": 10}, threshold=3)
    assert original.vulnerability == 0.4  # frozen dataclass, unaffected by dataclasses.replace()
