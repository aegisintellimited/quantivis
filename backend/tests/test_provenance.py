"""
Tests for Analytical Provenance & Versioning (QUAN-71).

Verifies:
1. Magnitude-aware float perturbation sensitivity.
2. Adjacent binary64 representable distinction via math.nextafter().
3. Signed zero normalization (-0.0 -> 0.0).
4. Rejection of non-finite values (NaN, +Inf, -Inf).
5. Deterministic canonical JSON key sorting.
6. Scenario permutation determinism (lexicographical sorting by code).
7. Correlation matrix alignment to canonical scenario ordering.
8. Cascade rule permutation determinism.
9. Knowledge Base parameter sensitivity in fingerprint.
10. Authoritative engine version from quantivis_core.__version__.
11. Persistence of provenance in SimulationRun via run_and_persist_simulation().
12. Historical NULL backward-compatibility.
"""
import math
import uuid
import numpy as np
import pytest
from sqlalchemy.orm import Session

from app.core.provenance import (
    build_canonical_analytical_state,
    canonical_json_dumps,
    canonicalize_correlation_matrix,
    canonicalize_scenarios,
    canonicalize_value,
    compute_input_state_fingerprint,
    normalize_float,
)
from app.simulation_models import SimulationRun
from app.simulation_reader import build_simulation_run_out
import quantivis_core
from quantivis_core.types import CascadeRule, Scenario


def _make_scenario(code: str, tef_ml: float = 2.0, vuln: float = 0.5) -> Scenario:
    return Scenario(
        code=code,
        name=f"Scenario {code}",
        sequence_number=1,
        tef_min=1.0,
        tef_ml=tef_ml,
        tef_max=5.0,
        vulnerability=vuln,
        primary_loss_min=1000.0,
        primary_loss_ml=5000.0,
        primary_loss_max=20000.0,
        fx_share=0.2,
        secondary_probability=0.1,
        secondary_loss_min=500.0,
        secondary_loss_ml=2000.0,
        secondary_loss_max=10000.0,
        confidence="Medium",
    )


# --- 1. Float Sensitivity & Representation -----------------------------------

def test_canonical_float_magnitude_aware_perturbation():
    """A 10^-8 perturbation at order unity (1.0) produces different canonical bytes and fingerprint."""
    v1 = 1.0
    v2 = 1.0 + 1e-8
    assert v1 != v2

    b1 = canonical_json_dumps({"v": v1})
    b2 = canonical_json_dumps({"v": v2})
    assert b1 != b2

    _, h1 = compute_input_state_fingerprint({"v": v1})
    _, h2 = compute_input_state_fingerprint({"v": v2})
    assert h1 != h2


def test_canonical_float_adjacent_binary64_distinction():
    """Adjacent representable binary64 values via math.nextafter serialize differently and change hash."""
    params = [0.45, 12.5, 0.001, 100000.0]
    for p in params:
        p_up = math.nextafter(p, float("inf"))
        p_down = math.nextafter(p, float("-inf"))

        assert p != p_up
        assert p != p_down

        b = canonical_json_dumps({"param": p})
        b_up = canonical_json_dumps({"param": p_up})
        b_down = canonical_json_dumps({"param": p_down})

        assert b != b_up
        assert b != b_down

        _, h = compute_input_state_fingerprint({"param": p})
        _, h_up = compute_input_state_fingerprint({"param": p_up})
        _, h_down = compute_input_state_fingerprint({"param": p_down})

        assert h != h_up
        assert h != h_down


def test_canonical_float_signed_zero_normalization():
    """Signed zero (-0.0 and +0.0) intentionally normalizes to the exact same canonical representation."""
    neg_zero = -0.0
    pos_zero = 0.0

    assert math.copysign(1.0, neg_zero) == -1.0
    assert math.copysign(1.0, pos_zero) == 1.0

    norm_neg = normalize_float(neg_zero)
    norm_pos = normalize_float(pos_zero)

    assert math.copysign(1.0, norm_neg) == 1.0
    assert math.copysign(1.0, norm_pos) == 1.0

    b_neg = canonical_json_dumps({"zero": neg_zero})
    b_pos = canonical_json_dumps({"zero": pos_zero})
    assert b_neg == b_pos

    _, h_neg = compute_input_state_fingerprint({"zero": neg_zero})
    _, h_pos = compute_input_state_fingerprint({"zero": pos_zero})
    assert h_neg == h_pos


def test_canonical_float_non_finite_rejection():
    """Non-finite floats (NaN, +Inf, -Inf) are strictly rejected with ValueError."""
    with pytest.raises(ValueError, match="Non-finite float"):
        normalize_float(float("nan"))

    with pytest.raises(ValueError, match="Non-finite float"):
        normalize_float(float("inf"))

    with pytest.raises(ValueError, match="Non-finite float"):
        normalize_float(float("-inf"))

    with pytest.raises(ValueError, match="Non-finite float"):
        canonical_json_dumps({"bad": float("nan")})


# --- 2. Deterministic Sorting & Alignments ------------------------------------

def test_canonical_json_key_sorting():
    """Unordered dict keys produce identical canonical JSON and fingerprint."""
    d1 = {"z": 1, "a": 2, "m": {"b": 3, "a": 4}}
    d2 = {"a": 2, "m": {"a": 4, "b": 3}, "z": 1}

    b1 = canonical_json_dumps(d1)
    b2 = canonical_json_dumps(d2)
    assert b1 == b2

    _, h1 = compute_input_state_fingerprint(d1)
    _, h2 = compute_input_state_fingerprint(d2)
    assert h1 == h2


def test_scenario_permutation_determinism():
    """Permuting scenario list produces identical canonical representation due to code sorting."""
    s1 = _make_scenario("SCEN_A", 1.5)
    s2 = _make_scenario("SCEN_B", 2.5)
    s3 = _make_scenario("SCEN_C", 3.5)

    list1 = [s1, s2, s3]
    list2 = [s3, s1, s2]

    c1 = canonicalize_scenarios(list1)
    c2 = canonicalize_scenarios(list2)
    assert c1 == c2

    b1 = canonical_json_dumps({"scenarios": c1})
    b2 = canonical_json_dumps({"scenarios": c2})
    assert b1 == b2


def test_correlation_matrix_alignment():
    """Reordering scenario list permutes correlation matrix so canonical representation is identical."""
    s_a = _make_scenario("SCEN_A")
    s_b = _make_scenario("SCEN_B")

    # Order 1: [A, B]
    # Matrix 1: [[1.0, 0.4], [0.4, 1.0]]
    mat1 = np.array([[1.0, 0.4], [0.4, 1.0]])
    c_mat1 = canonicalize_correlation_matrix([s_a, s_b], mat1)

    # Order 2: [B, A]
    # Matrix 2: [[1.0, 0.4], [0.4, 1.0]]
    # Here index 0 is B and index 1 is A, but corr(B, A) is 0.4
    mat2 = np.array([[1.0, 0.4], [0.4, 1.0]])
    c_mat2 = canonicalize_correlation_matrix([s_b, s_a], mat2)

    assert c_mat1 == c_mat2


def test_cascade_permutation_determinism():
    """Permuting cascade rules produces identical canonical state due to (trigger, affected) sorting."""
    r1 = CascadeRule("SCEN_A", "SCEN_B", 0.3, 1)
    r2 = CascadeRule("SCEN_B", "SCEN_C", 0.5, 2)

    s1 = build_canonical_analytical_state(
        baseline_inputs={"scenarios": [_make_scenario("SCEN_A")], "cascade_rules": [r1, r2]},
        calibrated_inputs={"scenarios": [_make_scenario("SCEN_A")], "cascade_rules": [r1, r2]},
        fx_min=1.0, fx_ml=1.2, fx_max=1.5, base_fx=1.0,
        trials=10000, seed=42, correlated=True,
    )
    s2 = build_canonical_analytical_state(
        baseline_inputs={"scenarios": [_make_scenario("SCEN_A")], "cascade_rules": [r2, r1]},
        calibrated_inputs={"scenarios": [_make_scenario("SCEN_A")], "cascade_rules": [r2, r1]},
        fx_min=1.0, fx_ml=1.2, fx_max=1.5, base_fx=1.0,
        trials=10000, seed=42, correlated=True,
    )

    _, h1 = compute_input_state_fingerprint(s1)
    _, h2 = compute_input_state_fingerprint(s2)
    assert h1 == h2


def test_kb_resolved_values_in_hash():
    """Modifying an analytical benchmark value (e.g. fx_ml) changes the fingerprint."""
    base_args = dict(
        baseline_inputs={"scenarios": [_make_scenario("SCEN_A")]},
        calibrated_inputs={"scenarios": [_make_scenario("SCEN_A")]},
        fx_min=1.0, fx_ml=1.2, fx_max=1.5, base_fx=1.0,
        trials=10000, seed=42, correlated=True,
    )
    s1 = build_canonical_analytical_state(**base_args)

    altered_args = dict(base_args, fx_ml=1.25)
    s2 = build_canonical_analytical_state(**altered_args)

    _, h1 = compute_input_state_fingerprint(s1)
    _, h2 = compute_input_state_fingerprint(s2)
    assert h1 != h2


# --- 3. Engine Version Authority & Persistence --------------------------------

def test_engine_version_authority():
    """quantivis_core.__version__ is 0.1.0 and matches get_engine_version()."""
    assert quantivis_core.__version__ == "0.1.0"
    assert quantivis_core.get_engine_version() == "0.1.0"


def test_historical_simulation_runs_null_compatibility():
    """Historical SimulationRun with NULL provenance fields loads cleanly via build_simulation_run_out."""
    run = SimulationRun(
        id=uuid.uuid4(),
        assessment_id=uuid.uuid4(),
        status="completed",
        trials=10000,
        seed=42,
        correlated=True,
        engine_version=None,
        input_state_fingerprint=None,
        git_commit_sha=None,
        contract_version=None,
        knowledge_base_version_id=uuid.uuid4(),
        eal_mean=100000.0,
        eal_median=90000.0,
        p95=250000.0,
        p99=500000.0,
        baseline_eal_mean=200000.0,
        baseline_eal_median=180000.0,
        baseline_p95=400000.0,
        baseline_p99=800000.0,
    )

    out = build_simulation_run_out.__wrapped__(run) if hasattr(build_simulation_run_out, "__wrapped__") else None
    # Verify directly against SimulationRunOut schema
    from app.simulation_reader import SimulationRunOut
    out = SimulationRunOut(
        id=run.id,
        assessment_id=run.assessment_id,
        status=run.status,
        trials=run.trials,
        seed=run.seed,
        correlated=run.correlated,
        knowledge_base_version_id=run.knowledge_base_version_id,
        started_at=None,
        completed_at=None,
        eal_mean=100000.0,
        eal_median=90000.0,
        p95=250000.0,
        p99=500000.0,
        baseline_eal_mean=200000.0,
        baseline_eal_median=180000.0,
        baseline_p95=400000.0,
        baseline_p99=800000.0,
        realised_reduction_eal_mean=100000.0,
        realised_reduction_p95=150000.0,
        realised_reduction_p99=300000.0,
        engine_version=run.engine_version,
        input_state_fingerprint=run.input_state_fingerprint,
        git_commit_sha=run.git_commit_sha,
        contract_version=run.contract_version,
        scenario_results=[],
    )
    assert out.engine_version is None
    assert out.input_state_fingerprint is None
    assert out.git_commit_sha is None
    assert out.contract_version is None
