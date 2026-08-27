"""
Tests for quantivis_core.simulation.run_simulation — the Tier 1 bit-exact
comparison against the committed golden master (QUAN-6 v4).

This test rebuilds the real pipeline inputs using the legacy engine's own
read_*() functions (test-setup only — quantivis_core itself never reads
Excel, ADR-003) against the real reference workbook, converts them to
quantivis_core's typed objects, and asserts every array the fixture
captures matches exactly: total_loss, fx_draws, events_by_scenario, and
every per-scenario primary/secondary loss array. Not just total_loss —
a bug isolated to one scenario's loss calculation could leave total_loss
looking right by coincidence while individual scenarios are wrong.
"""
from __future__ import annotations

import pathlib

import numpy as np
import pytest

from quantivis_core.near_miss import apply_near_miss_adjustment
from quantivis_core.simulation import run_simulation
from quantivis_core.tests._legacy_engine import find_workbook_path, load_legacy_engine
from quantivis_core.types import BusinessInterruption, CascadeRule, DefenceFailure, Scenario

FIXTURE_DIR = pathlib.Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "golden_master"
GOLDEN_MASTER_V4 = FIXTURE_DIR / "golden_master_v4_seed42_trials10000.npz"

N_TRIALS = 10_000
SEED = 42


def _build_typed_inputs(legacy, wb):
    """Mirror of the setup steps in the golden-master capture driver, using
    the legacy engine's own readers, then converting to quantivis_core's
    typed objects. Test-only — quantivis_core never does this itself."""
    scenarios = legacy.read_scenarios(wb["Scenario Inputs"])
    fx_min, fx_ml, fx_max, base_fx, reg_multiplier = legacy.read_fx(wb["FX Assumptions"])

    scale_multiplier = legacy.read_scale_factors(wb)
    if scale_multiplier != 1.0:
        for s in scenarios:
            s["pmin"] = float(s["pmin"]) * scale_multiplier
            s["pml"] = float(s["pml"]) * scale_multiplier
            s["pmax"] = float(s["pmax"]) * scale_multiplier
            s["smin"] = float(s["smin"]) * scale_multiplier
            s["sml"] = float(s["sml"]) * scale_multiplier
            s["smax"] = float(s["smax"]) * scale_multiplier

    near_miss_counts = legacy.read_near_misses(wb)

    scenario_names = [s["name"] for s in scenarios]
    correlation_matrix = legacy.read_correlation_matrix(wb, scenario_names)
    cascade_rules = legacy.read_cascade_rules(wb, scenario_names)
    defence_failures = legacy.read_defence_failures(wb, scenario_names)
    bi_params = legacy.read_business_interruption(wb["Scenario Inputs"])

    row_to_code = {s["row"]: s["name"] for s in scenarios}

    typed_scenarios = [
        Scenario(
            code=s["name"],
            name=s["name"],
            sequence_number=s["row"],
            tef_min=float(s["tmin"]),
            tef_ml=float(s["tml"]),
            tef_max=float(s["tmax"]),
            vulnerability=float(s["vuln"]),
            primary_loss_min=float(s["pmin"]),
            primary_loss_ml=float(s["pml"]),
            primary_loss_max=float(s["pmax"]),
            fx_share=float(s["fxshare"]),
            secondary_probability=float(s["sprob"]),
            secondary_loss_min=float(s["smin"]),
            secondary_loss_ml=float(s["sml"]),
            secondary_loss_max=float(s["smax"]),
            confidence=s["confidence"],
        )
        for s in scenarios
    ]

    # near_miss_counts is keyed by scenario name in the raw workbook data;
    # code == name for every Scenario built here (see types.py's note on
    # cross-references), so the same dict works directly as the code-keyed
    # input quantivis_core.near_miss expects.
    typed_scenarios, near_miss_changes = apply_near_miss_adjustment(typed_scenarios, near_miss_counts)

    typed_cascade_rules = [
        CascadeRule(trigger_code=r["trigger"], affected_code=r["affected"], uplift=r["uplift"], sequence_number=i)
        for i, r in enumerate(cascade_rules)
    ]

    typed_defence_failures = [
        DefenceFailure(name=f["name"], affected_code=f["affected"], base_probability=f["base_prob"], vulnerability_uplift=f["uplift"])
        for f in defence_failures
    ]

    typed_bi = {
        row_to_code[row]: BusinessInterruption(
            expanded=bi.get("_expanded", False),
            resp_min=bi.get("resp_min", 0.0) or 0.0,
            resp_ml=bi.get("resp_ml", 0.0) or 0.0,
            resp_max=bi.get("resp_max", 0.0) or 0.0,
            daily_min=bi.get("daily_min", 0.0) or 0.0,
            daily_ml=bi.get("daily_ml", 0.0) or 0.0,
            daily_max=bi.get("daily_max", 0.0) or 0.0,
            days_min=bi.get("days_min", 0.0) or 0.0,
            days_ml=bi.get("days_ml", 0.0) or 0.0,
            days_max=bi.get("days_max", 0.0) or 0.0,
        )
        for row, bi in bi_params.items()
        if row in row_to_code
    }

    return dict(
        scenarios=typed_scenarios,
        fx_min=fx_min,
        fx_ml=fx_ml,
        fx_max=fx_max,
        base_fx=base_fx,
        reg_multiplier=reg_multiplier,
        correlation_matrix=correlation_matrix,
        cascade_rules=typed_cascade_rules,
        defence_failures=typed_defence_failures,
        business_interruption=typed_bi,
        near_miss_changes=near_miss_changes,
    )


def test_run_simulation_matches_golden_master_v4_every_array():
    if not GOLDEN_MASTER_V4.exists():
        pytest.skip(f"golden master fixture not found at {GOLDEN_MASTER_V4}")

    legacy = load_legacy_engine()
    workbook_path = find_workbook_path()
    if workbook_path is None:
        pytest.skip("reference workbook not found — skipping full-pipeline comparison")

    from openpyxl import load_workbook
    wb = load_workbook(workbook_path, data_only=True)

    inputs = _build_typed_inputs(legacy, wb)

    # The real workbook's near-miss counts never reach the threshold (max
    # count is 1, threshold is 3) — this comparison exercises the
    # "no adjustment applied" path only. The threshold-crossing logic
    # itself is verified by quantivis_core/tests/test_near_miss.py's
    # synthetic cases, not by this fixture.
    assert inputs["near_miss_changes"] == []

    result = run_simulation(
        inputs["scenarios"],
        inputs["fx_min"], inputs["fx_ml"], inputs["fx_max"], inputs["base_fx"],
        n_trials=N_TRIALS,
        seed=SEED,
        reg_multiplier=inputs["reg_multiplier"],
        correlation_matrix=inputs["correlation_matrix"],
        cascade_rules=inputs["cascade_rules"],
        business_interruption=inputs["business_interruption"],
        defence_failures=inputs["defence_failures"],
    )

    with np.load(GOLDEN_MASTER_V4) as fixture:
        np.testing.assert_array_equal(result.total_loss, fixture["total_loss"], err_msg="total_loss mismatch")
        np.testing.assert_array_equal(result.fx_draws, fixture["fx_draws"], err_msg="fx_draws mismatch")
        np.testing.assert_array_equal(
            result.events_by_scenario, fixture["events_by_scenario"], err_msg="events_by_scenario mismatch"
        )

        checked = 0
        for scenario in inputs["scenarios"]:
            name = scenario.name
            loss_key = f"scenario_loss__{name}"
            secondary_key = f"scenario_secondary__{name}"
            assert loss_key in fixture.files, f"fixture missing {loss_key}"
            assert secondary_key in fixture.files, f"fixture missing {secondary_key}"

            np.testing.assert_array_equal(
                result.per_scenario_losses[scenario.code], fixture[loss_key],
                err_msg=f"scenario_loss mismatch for {name!r}",
            )
            np.testing.assert_array_equal(
                result.per_scenario_secondary[scenario.code], fixture[secondary_key],
                err_msg=f"scenario_secondary mismatch for {name!r}",
            )
            checked += 1

        assert checked == 8, f"expected to check 8 scenarios, checked {checked}"

    assert result.correlation_matrix_repaired is False
