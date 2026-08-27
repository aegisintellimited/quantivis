"""
Tests for quantivis_core.defence_failures.

Like cascades.py, the legacy inline block isn't a standalone function, so
`_legacy_defence_failure_reference` is a direct, unmodified transcription
of cyber_loss_monte_carlo_finalv5.py lines 704-727 (verified against the
source before writing this test), used to prove apply_defence_failures
consumes the rng identically, not just that final numbers match.
"""
from __future__ import annotations

import numpy as np

from quantivis_core.defence_failures import apply_defence_failures
from quantivis_core.types import ALL_SCENARIOS, DefenceFailure, Scenario


def _scenario(code) -> Scenario:
    return Scenario(
        code=code,
        name=code,
        sequence_number=0,
        tef_min=0.1,
        tef_ml=1.0,
        tef_max=5.0,
        vulnerability=0.3,
        primary_loss_min=1.0,
        primary_loss_ml=2.0,
        primary_loss_max=3.0,
        fx_share=0.0,
        secondary_probability=0.0,
        secondary_loss_min=0.0,
        secondary_loss_ml=0.0,
        secondary_loss_max=0.0,
    )


def _legacy_defence_failure_reference(rng, scenarios_dicts, failures_dicts, n_trials):
    """Direct transcription of cyber_loss_monte_carlo_finalv5.py lines
    704-727, unmodified in structure, operating on dicts (as the legacy
    engine does) and returning the same sparse failure_effects dict shape
    the legacy code actually produces."""
    failure_effects = {}
    if failures_dicts:
        for failure in failures_dicts:
            prob = failure["base_prob"]
            occurs = rng.random(n_trials) < prob
            affected = failure["affected"]
            uplift = failure["uplift"]
            if affected == "ALL":
                for idx in range(len(scenarios_dicts)):
                    if idx not in failure_effects:
                        failure_effects[idx] = np.zeros(n_trials)
                    failure_effects[idx] += np.where(occurs, uplift, 0.0)
            else:
                for idx, s in enumerate(scenarios_dicts):
                    if s["name"] == affected:
                        if idx not in failure_effects:
                            failure_effects[idx] = np.zeros(n_trials)
                        failure_effects[idx] += np.where(occurs, uplift, 0.0)
                        break
    return failure_effects


def test_apply_defence_failures_matches_legacy_rng_consumption_exactly():
    scenarios = [_scenario("ransomware"), _scenario("core_banking"), _scenario("ddos")]
    defence_failures = [
        DefenceFailure(name="Backup Failure", affected_code="ransomware", base_probability=0.12, vulnerability_uplift=0.35),
        DefenceFailure(name="SOC Alert Fatigue", affected_code=ALL_SCENARIOS, base_probability=0.10, vulnerability_uplift=0.15),
    ]
    n_trials = 5_000
    seed = 42

    rng_a = np.random.default_rng(seed)
    result_a = apply_defence_failures(rng_a, scenarios, defence_failures, n_trials)

    scenarios_dicts = [dict(name=s.code) for s in scenarios]
    failures_dicts = [
        dict(name="Backup Failure", affected="ransomware", base_prob=0.12, uplift=0.35),
        dict(name="SOC Alert Fatigue", affected="ALL", base_prob=0.10, uplift=0.15),
    ]
    rng_b = np.random.default_rng(seed)
    result_b = _legacy_defence_failure_reference(rng_b, scenarios_dicts, failures_dicts, n_trials)

    for idx in range(len(scenarios)):
        expected_col = result_b.get(idx, np.zeros(n_trials))
        np.testing.assert_array_equal(result_a[:, idx], expected_col)

    # Not just the output — the RNG streams must be in the same state
    # afterward too.
    assert rng_a.random() == rng_b.random()


def test_all_and_named_defence_failures_do_not_cross_contaminate():
    """The exact risk flagged in review: a coincidental match on total_loss
    could hide a bug where 'ALL' and a named failure leak into each other's
    effects. Verify directly, per-scenario, not just via the aggregate."""
    scenarios = [_scenario("ransomware"), _scenario("core_banking"), _scenario("ddos")]
    defence_failures = [
        DefenceFailure(name="Named Failure", affected_code="ransomware", base_probability=1.0, vulnerability_uplift=0.5),
        DefenceFailure(name="ALL Failure", affected_code=ALL_SCENARIOS, base_probability=1.0, vulnerability_uplift=0.2),
    ]
    n_trials = 100
    rng = np.random.default_rng(1)

    result = apply_defence_failures(rng, scenarios, defence_failures, n_trials)

    # base_probability=1.0 for both -> "occurs" is True every trial for both failures.
    # ransomware (idx 0): gets BOTH effects, additive.
    np.testing.assert_allclose(result[:, 0], 0.5 + 0.2)
    # core_banking (idx 1) and ddos (idx 2): ONLY the ALL effect, never the named one.
    np.testing.assert_allclose(result[:, 1], 0.2)
    np.testing.assert_allclose(result[:, 2], 0.2)


def test_unmatched_affected_code_still_consumes_rng_but_has_no_effect():
    """Different from cascades.py's equivalent test: the legacy code draws
    `rng.random(n_trials)` for EVERY failure unconditionally, before
    checking whether affected_code matches anything. An unmatched code
    still consumes the draw — it just contributes nothing. This must NOT
    be "optimized" into a skip-if-unmatched pattern, or the rng stream
    would desynchronize from the legacy engine's actual behavior."""
    scenarios = [_scenario("a")]
    defence_failures = [
        DefenceFailure(name="Ghost Failure", affected_code="does-not-exist", base_probability=0.5, vulnerability_uplift=0.9)
    ]
    n_trials = 1_000

    rng_a = np.random.default_rng(3)
    result = apply_defence_failures(rng_a, scenarios, defence_failures, n_trials)
    np.testing.assert_array_equal(result, np.zeros((n_trials, 1)))  # no effect

    rng_b = np.random.default_rng(3)
    rng_b.random(n_trials)  # exactly the one draw apply_defence_failures should have made
    assert rng_a.random() == rng_b.random()  # streams stay in sync only if that draw happened


def test_no_defence_failures_consumes_no_rng():
    scenarios = [_scenario("a"), _scenario("b")]
    n_trials = 500

    rng_a = np.random.default_rng(9)
    result = apply_defence_failures(rng_a, scenarios, [], n_trials)
    np.testing.assert_array_equal(result, np.zeros((n_trials, 2)))

    rng_b = np.random.default_rng(9)  # never touched
    assert rng_a.random() == rng_b.random()


def test_returns_new_array_each_call():
    scenarios = [_scenario("a")]
    defence_failures = [DefenceFailure(name="F", affected_code="a", base_probability=0.5, vulnerability_uplift=0.1)]
    result_1 = apply_defence_failures(np.random.default_rng(1), scenarios, defence_failures, 100)
    result_2 = apply_defence_failures(np.random.default_rng(1), scenarios, defence_failures, 100)
    assert result_1 is not result_2
    np.testing.assert_array_equal(result_1, result_2)
