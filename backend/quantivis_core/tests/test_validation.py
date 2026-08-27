"""Tests for quantivis_core.validation."""
from __future__ import annotations

import dataclasses

import pytest

from quantivis_core.types import Scenario
from quantivis_core.validation import ScenarioValidationError, validate_scenarios


def _valid_scenario(**overrides) -> Scenario:
    defaults = dict(
        code="ransomware",
        name="Ransomware / destructive malware",
        sequence_number=1,
        tef_min=0.5,
        tef_ml=2.0,
        tef_max=5.0,
        vulnerability=0.4,
        primary_loss_min=1_000_000.0,
        primary_loss_ml=5_000_000.0,
        primary_loss_max=20_000_000.0,
        fx_share=0.3,
        secondary_probability=0.2,
        secondary_loss_min=100_000.0,
        secondary_loss_ml=500_000.0,
        secondary_loss_max=2_000_000.0,
        confidence="high",
    )
    defaults.update(overrides)
    return Scenario(**defaults)


def test_valid_scenario_passes_with_no_warnings():
    warnings = validate_scenarios([_valid_scenario()])
    assert warnings == []


def test_tef_max_over_100_000_hard_errors():
    scenario = _valid_scenario(tef_min=0.5, tef_ml=2.0, tef_max=150_000.0)
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([scenario])
    assert any("implausibly large" in e for e in exc_info.value.errors)


def test_tef_max_over_1_000_warns_not_errors():
    scenario = _valid_scenario(tef_min=0.5, tef_ml=2.0, tef_max=1_500.0)
    warnings = validate_scenarios([scenario])
    assert any("unusually high" in w for w in warnings)


def test_tef_max_exactly_at_thresholds_does_not_flag():
    # Boundary check: 100_000 and 1_000 themselves are not "over" the threshold.
    scenario = _valid_scenario(tef_min=0.5, tef_ml=2.0, tef_max=1_000.0)
    warnings = validate_scenarios([scenario])
    assert warnings == []


def test_tef_ordering_violation_errors():
    scenario = _valid_scenario(tef_min=5.0, tef_ml=2.0, tef_max=10.0)  # min > ml
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([scenario])
    assert any("Threat Event Frequency violates" in e for e in exc_info.value.errors)


def test_vulnerability_out_of_range_errors():
    scenario = _valid_scenario(vulnerability=1.5)
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([scenario])
    assert any("Vulnerability must be between 0 and 1" in e for e in exc_info.value.errors)


def test_primary_loss_ordering_violation_errors():
    scenario = _valid_scenario(primary_loss_min=10.0, primary_loss_ml=5.0, primary_loss_max=20.0)
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([scenario])
    assert any("Primary Loss Magnitude violates" in e for e in exc_info.value.errors)


def test_low_confidence_narrow_range_warns():
    scenario = _valid_scenario(
        confidence="low",
        primary_loss_min=4_900_000.0,
        primary_loss_ml=5_000_000.0,
        primary_loss_max=5_100_000.0,
    )
    warnings = validate_scenarios([scenario])
    assert any("Data Confidence = Low" in w for w in warnings)


def test_multiple_errors_all_reported_not_just_first():
    scenario = _valid_scenario(vulnerability=2.0, fx_share=-0.1)
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([scenario])
    assert len(exc_info.value.errors) >= 2


def test_sequence_number_ordering_contract_enforced():
    # QUAN-5: scenarios must already be sorted by sequence_number.
    first = _valid_scenario(name="A", sequence_number=2)
    second = _valid_scenario(name="B", sequence_number=1)
    with pytest.raises(ScenarioValidationError) as exc_info:
        validate_scenarios([first, second])
    assert any("not sorted by sequence_number" in e for e in exc_info.value.errors)


def test_scenario_is_immutable():
    scenario = _valid_scenario()
    with pytest.raises(dataclasses.FrozenInstanceError):
        scenario.vulnerability = 0.9


def test_lef_property_derived_not_stale_after_replace():
    scenario = _valid_scenario(tef_ml=2.0, vulnerability=0.4)
    assert scenario.lef == pytest.approx(0.8)
    adjusted = dataclasses.replace(scenario, vulnerability=0.2)
    assert adjusted.lef == pytest.approx(0.4)
