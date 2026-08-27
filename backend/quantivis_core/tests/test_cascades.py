"""
Tests for quantivis_core.cascades.

The cascade block in legacy-engine/cyber_loss_monte_carlo_finalv5.py is
inlined inside run_simulation(), not a standalone function — so it can't be
imported and called directly the way pert_sample/draw_correlated_shocks
could. `_legacy_cascade_reference` below is a direct, unmodified
transcription of that inline block (verified against
cyber_loss_monte_carlo_finalv5.py lines 689-702 before writing this test),
used only to prove apply_cascade_rules consumes the rng identically —
scenario-by-scenario, draw-by-draw — not just that it produces the same
final numbers.
"""
from __future__ import annotations

import numpy as np
import pytest

from quantivis_core.cascades import CascadeRuleOrderError, apply_cascade_rules
from quantivis_core.types import CascadeRule, Scenario


def _scenario(code, lef_tef_ml=2.0, lef_vuln=0.4, sequence_number=0) -> Scenario:
    return Scenario(
        code=code,
        name=code,
        sequence_number=sequence_number,
        tef_min=0.1,
        tef_ml=lef_tef_ml,
        tef_max=10.0,
        vulnerability=lef_vuln,
        primary_loss_min=1.0,
        primary_loss_ml=2.0,
        primary_loss_max=3.0,
        fx_share=0.0,
        secondary_probability=0.0,
        secondary_loss_min=0.0,
        secondary_loss_ml=0.0,
        secondary_loss_max=0.0,
    )


def _legacy_cascade_reference(rng, scenarios_dicts, cascade_rules_dicts, events_by_scenario, stress_multiplier=1.0):
    """Direct transcription of cyber_loss_monte_carlo_finalv5.py lines
    689-702, unmodified in structure, operating on dicts (as the legacy
    engine does) instead of typed objects. Mutates events_by_scenario in
    place, exactly as the legacy code does — apply_cascade_rules under test
    is given a .copy() by the test, matching quantivis_core's own
    return-new-value convention instead."""
    if cascade_rules_dicts:
        name_to_idx = {s["name"]: i for i, s in enumerate(scenarios_dicts)}
        for rule in cascade_rules_dicts:
            trig_idx = name_to_idx.get(rule["trigger"])
            aff_idx = name_to_idx.get(rule["affected"])
            if trig_idx is None or aff_idx is None:
                continue
            triggered = events_by_scenario[:, trig_idx] > 0
            if not np.any(triggered):
                continue
            base_lam = max(scenarios_dicts[aff_idx]["lef"], 0.0) * stress_multiplier
            extra_lam = base_lam * rule["uplift"]
            extra_events = rng.poisson(lam=max(extra_lam, 0.0), size=events_by_scenario.shape[0])
            events_by_scenario[:, aff_idx] += np.where(triggered, extra_events, 0)
    return events_by_scenario


def test_apply_cascade_rules_matches_legacy_rng_consumption_exactly():
    scenarios = [
        _scenario("ransomware", sequence_number=1),
        _scenario("core_banking_outage", sequence_number=2),
    ]
    cascade_rules = [CascadeRule(trigger_code="ransomware", affected_code="core_banking_outage", uplift=0.4, sequence_number=1)]

    n_trials = 5_000
    seed = 42
    base_rng_for_events = np.random.default_rng(1)
    events = base_rng_for_events.poisson(lam=[0.8, 0.05], size=(n_trials, 2))
    events_before = events.copy()

    # quantivis_core path
    rng_a = np.random.default_rng(seed)
    result_a = apply_cascade_rules(rng_a, scenarios, cascade_rules, events, stress_multiplier=1.0)

    # legacy-equivalent path, same seed, same starting events (its own copy)
    scenarios_dicts = [dict(name=s.code, lef=s.lef) for s in scenarios]
    cascade_rules_dicts = [dict(trigger="ransomware", affected="core_banking_outage", uplift=0.4)]
    rng_b = np.random.default_rng(seed)
    result_b = _legacy_cascade_reference(rng_b, scenarios_dicts, cascade_rules_dicts, events.copy(), stress_multiplier=1.0)

    np.testing.assert_array_equal(result_a, result_b)

    # At least one trial should actually have received extra cascaded events
    # (otherwise this test would trivially pass even with a broken poisson
    # call, since 0 == 0 everywhere).
    assert np.any(result_a > events_before)

    # Not just the output — the RNG streams must be in the same state
    # afterward too, or a later draw in a bigger simulation would silently
    # diverge even though this particular result matched by coincidence.
    assert rng_a.random() == rng_b.random()

    # The input array itself must be untouched (return-new-value convention).
    np.testing.assert_array_equal(events, events_before)


def test_apply_cascade_rules_returns_new_array_does_not_mutate_input():
    scenarios = [_scenario("a", sequence_number=1), _scenario("b", sequence_number=2)]
    cascade_rules = [CascadeRule(trigger_code="a", affected_code="b", uplift=0.5, sequence_number=1)]
    events = np.ones((100, 2), dtype=int)
    original = events.copy()

    rng = np.random.default_rng(5)
    result = apply_cascade_rules(rng, scenarios, cascade_rules, events)

    np.testing.assert_array_equal(events, original)  # input untouched
    assert result is not events


def test_apply_cascade_rules_skips_unknown_codes():
    scenarios = [_scenario("a", sequence_number=1)]
    cascade_rules = [CascadeRule(trigger_code="does-not-exist", affected_code="a", uplift=0.9, sequence_number=1)]
    events = np.zeros((10, 1), dtype=int)

    rng = np.random.default_rng(1)
    result = apply_cascade_rules(rng, scenarios, cascade_rules, events)

    np.testing.assert_array_equal(result, events)


def test_apply_cascade_rules_no_draw_when_trigger_never_fires():
    scenarios = [_scenario("a", sequence_number=1), _scenario("b", sequence_number=2)]
    cascade_rules = [CascadeRule(trigger_code="a", affected_code="b", uplift=0.9, sequence_number=1)]
    events = np.zeros((10, 2), dtype=int)  # trigger scenario "a" never fires

    rng_a = np.random.default_rng(9)
    apply_cascade_rules(rng_a, scenarios, cascade_rules, events)

    rng_b = np.random.default_rng(9)  # untouched — no poisson call should have consumed it
    assert rng_a.random() == rng_b.random()


def test_cascade_rules_must_be_sorted_by_sequence_number():
    scenarios = [_scenario("a", sequence_number=1), _scenario("b", sequence_number=2)]
    cascade_rules = [
        CascadeRule(trigger_code="a", affected_code="b", uplift=0.1, sequence_number=2),
        CascadeRule(trigger_code="b", affected_code="a", uplift=0.1, sequence_number=1),
    ]
    events = np.zeros((10, 2), dtype=int)

    with pytest.raises(CascadeRuleOrderError):
        apply_cascade_rules(np.random.default_rng(1), scenarios, cascade_rules, events)
