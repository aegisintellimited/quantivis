"""
Tests for app.simulation_adapter (QUAN-15 Phase 1C): pure unit tests
against known inputs/outputs, no database needed -- build_scenario,
build_cascade_rule, and build_correlation_matrix take plain constructed
objects/tuples and return quantivis_core typed values or a numpy array,
deterministically, with no I/O.

The real-Postgres, real-HTTP end-to-end proof (load_simulation_inputs()
against a real calibrated-and-approved assessment, compared against the
adapter_reference_v1 fixture) lives in test_simulation_adapter_e2e.py,
not here -- kept separate so these fast, pure-function tests aren't
coupled to the real database.
"""
from __future__ import annotations

import uuid

import numpy as np
import pytest

from app.assessment_models import CalibratedCascadeRule, CalibratedScenario
from app.knowledge_models import RiskModel
from app.simulation_adapter import (
    MissingBaselineValueError,
    MissingCalibratedValueError,
    build_baseline_scenario,
    build_cascade_rule,
    build_correlation_matrix,
    build_scenario,
)


def _make_calibrated_scenario(**overrides) -> CalibratedScenario:
    defaults = dict(
        id=uuid.uuid4(),
        assessment_id=uuid.uuid4(),
        risk_model_id=uuid.uuid4(),
        sequence_number=3,
        tef_min=0.5,
        tef_ml=2.0,
        tef_max=6.0,
        vulnerability=0.15,
        primary_loss_min=1_000_000.0,
        primary_loss_ml=5_000_000.0,
        primary_loss_max=20_000_000.0,
        fx_share=0.1,
        secondary_probability=0.2,
        secondary_loss_min=100_000.0,
        secondary_loss_ml=500_000.0,
        secondary_loss_max=2_000_000.0,
        confidence="Medium",
    )
    defaults.update(overrides)
    return CalibratedScenario(**defaults)


def _make_risk_model(**overrides) -> RiskModel:
    defaults = dict(
        id=uuid.uuid4(),
        knowledge_base_version_id=uuid.uuid4(),
        code="ransomware",
        name="Ransomware / destructive malware",
        sequence_number=3,
    )
    defaults.update(overrides)
    return RiskModel(**defaults)


class TestBuildScenario:
    def test_maps_every_field_correctly(self):
        cs = _make_calibrated_scenario()
        rm = _make_risk_model()

        scenario = build_scenario(cs, rm)

        assert scenario.code == "ransomware"
        assert scenario.name == "Ransomware / destructive malware"
        assert scenario.sequence_number == 3
        assert scenario.tef_min == 0.5
        assert scenario.tef_ml == 2.0
        assert scenario.tef_max == 6.0
        assert scenario.vulnerability == 0.15
        assert scenario.primary_loss_min == 1_000_000.0
        assert scenario.primary_loss_ml == 5_000_000.0
        assert scenario.primary_loss_max == 20_000_000.0
        assert scenario.fx_share == 0.1
        assert scenario.secondary_probability == 0.2
        assert scenario.secondary_loss_min == 100_000.0
        assert scenario.secondary_loss_ml == 500_000.0
        assert scenario.secondary_loss_max == 2_000_000.0
        assert scenario.confidence == "Medium"

    def test_uses_risk_model_code_and_name_not_calibrated_scenario(self):
        # CalibratedScenario itself carries neither code nor name --
        # confirm the adapter actually reaches into RiskModel for them,
        # not some coincidental default.
        cs = _make_calibrated_scenario()
        rm = _make_risk_model(code="ddos", name="DDoS against digital/USSD channels")

        scenario = build_scenario(cs, rm)

        assert scenario.code == "ddos"
        assert scenario.name == "DDoS against digital/USSD channels"

    def test_confidence_none_is_allowed(self):
        cs = _make_calibrated_scenario(confidence=None)
        scenario = build_scenario(cs, _make_risk_model())
        assert scenario.confidence is None

    @pytest.mark.parametrize(
        "field", ["fx_share", "secondary_probability", "secondary_loss_min", "secondary_loss_ml", "secondary_loss_max"]
    )
    def test_missing_required_value_raises_named_error(self, field):
        # QUAN-15 decision 1: a defensive None-check with a named error,
        # mirroring calibration_engine.py's MissingBaselineError, even
        # though this is currently unreachable given today's KB
        # completeness -- proven here by actually constructing the
        # unreachable-in-practice input and confirming the guard fires.
        cs = _make_calibrated_scenario(**{field: None})
        with pytest.raises(MissingCalibratedValueError, match=field):
            build_scenario(cs, _make_risk_model())

    def test_missing_multiple_values_reports_all_of_them(self):
        cs = _make_calibrated_scenario(fx_share=None, secondary_loss_max=None)
        with pytest.raises(MissingCalibratedValueError) as exc_info:
            build_scenario(cs, _make_risk_model())
        assert "fx_share" in str(exc_info.value)
        assert "secondary_loss_max" in str(exc_info.value)


def _make_baseline_risk_model(**overrides) -> RiskModel:
    defaults = dict(
        id=uuid.uuid4(),
        knowledge_base_version_id=uuid.uuid4(),
        code="ransomware",
        name="Ransomware / destructive malware",
        sequence_number=3,
        baseline_tef_min=0.5,
        baseline_tef_ml=2.0,
        baseline_tef_max=6.0,
        baseline_vulnerability=0.35,
        baseline_primary_loss_min=1_000_000.0,
        baseline_primary_loss_ml=5_000_000.0,
        baseline_primary_loss_max=20_000_000.0,
        baseline_fx_share=0.1,
        baseline_secondary_probability=0.25,
        baseline_secondary_loss_min=100_000.0,
        baseline_secondary_loss_ml=500_000.0,
        baseline_secondary_loss_max=2_000_000.0,
        baseline_confidence="Medium",
    )
    defaults.update(overrides)
    return RiskModel(**defaults)


class TestBuildBaselineScenario:
    def test_maps_every_field_correctly(self):
        rm = _make_baseline_risk_model()

        scenario = build_baseline_scenario(rm)

        assert scenario.code == "ransomware"
        assert scenario.name == "Ransomware / destructive malware"
        assert scenario.sequence_number == 3
        assert scenario.tef_min == 0.5
        assert scenario.tef_ml == 2.0
        assert scenario.tef_max == 6.0
        assert scenario.vulnerability == 0.35
        assert scenario.primary_loss_min == 1_000_000.0
        assert scenario.primary_loss_ml == 5_000_000.0
        assert scenario.primary_loss_max == 20_000_000.0
        assert scenario.fx_share == 0.1
        assert scenario.secondary_probability == 0.25
        assert scenario.secondary_loss_min == 100_000.0
        assert scenario.secondary_loss_ml == 500_000.0
        assert scenario.secondary_loss_max == 2_000_000.0
        assert scenario.confidence == "Medium"

    def test_missing_required_baseline_raises_missing_baseline_value_error(self):
        rm = _make_baseline_risk_model(baseline_vulnerability=None)
        with pytest.raises(MissingBaselineValueError) as exc_info:
            build_baseline_scenario(rm)
        assert "baseline_vulnerability" in str(exc_info.value)
        assert "ransomware" in str(exc_info.value)

    def test_missing_multiple_values_reports_all_of_them(self):
        rm = _make_baseline_risk_model(baseline_tef_min=None, baseline_primary_loss_max=None)
        with pytest.raises(MissingBaselineValueError) as exc_info:
            build_baseline_scenario(rm)
        assert "baseline_tef_min" in str(exc_info.value)
        assert "baseline_primary_loss_max" in str(exc_info.value)


class TestBuildCascadeRule:
    def test_maps_every_field_correctly(self):
        row = CalibratedCascadeRule(
            id=uuid.uuid4(),
            assessment_id=uuid.uuid4(),
            trigger_scenario_id=uuid.uuid4(),
            affected_scenario_id=uuid.uuid4(),
            uplift=0.4,
            sequence_number=1,
        )

        rule = build_cascade_rule(row, trigger_code="ransomware", affected_code="core_banking_outage")

        assert rule.trigger_code == "ransomware"
        assert rule.affected_code == "core_banking_outage"
        assert rule.uplift == 0.4
        assert rule.sequence_number == 1


class TestBuildCorrelationMatrix:
    def test_diagonal_is_always_one(self):
        matrix = build_correlation_matrix(["a", "b", "c"], [])
        np.testing.assert_array_equal(np.diag(matrix), [1.0, 1.0, 1.0])

    def test_places_coefficients_at_the_correct_positions(self):
        matrix = build_correlation_matrix(
            ["a", "b", "c"],
            [("a", "c", 0.3), ("b", "c", 0.15)],
        )
        assert matrix[0, 2] == 0.3
        assert matrix[2, 0] == 0.3  # symmetric
        assert matrix[1, 2] == 0.15
        assert matrix[2, 1] == 0.15
        assert matrix[0, 1] == 0.0  # no row for this pair

    def test_missing_pair_defaults_to_zero_uncorrelated(self):
        # QUAN-15 decision 2: currently unreachable (28/28 real pairs
        # exist today), built for future Knowledge Base completeness
        # gaps -- proven here with a deliberately incomplete pair list.
        matrix = build_correlation_matrix(["a", "b", "c"], [("a", "b", 0.5)])
        assert matrix[0, 2] == 0.0
        assert matrix[1, 2] == 0.0

    def test_unknown_code_in_a_pair_is_skipped_not_an_error(self):
        matrix = build_correlation_matrix(["a", "b"], [("a", "nonexistent", 0.9)])
        np.testing.assert_array_equal(matrix, np.eye(2))

    def test_matrix_shape_matches_scenario_count(self):
        matrix = build_correlation_matrix(["a", "b", "c", "d"], [])
        assert matrix.shape == (4, 4)
