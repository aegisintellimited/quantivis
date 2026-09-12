"""
Quantivis Analytical Provenance & Input Fingerprinting (QUAN-71).

Provides deterministic canonical serialization and computationally collision-resistant
fingerprinting for Quantivis Monte Carlo simulations.

Mathematical & Epistemic Invariants:
1. Canonical Serialization Injectivity:
   The canonical serialization is deterministic and injective over the supported
   analytical input representation.
2. Computational Collision Resistance:
   SHA-256 provides a computationally collision-resistant fingerprint of that
   canonical representation. (No claim of mathematical injectivity or collision-freeness
   is made for SHA-256 over unbounded input spaces).
3. Float Sensitivity & Representation:
   Any representable/material change to an analytically material float that results
   in a different binary64 value MUST produce different canonical numeric bytes
   and therefore a different fingerprint.
   - Non-finite floats (NaN, +Inf, -Inf) are strictly rejected with ValueError.
   - Signed zero (-0.0 and +0.0) intentionally normalizes to 0.0.
   - Exact binary64 round-trip precision is preserved.
4. Deterministic Ordering:
   - Scenarios are ordered lexicographically by Scenario.code.
   - Cascades are ordered lexicographically by (trigger_code, affected_code).
   - Correlation matrices are permuted to align with the canonical scenario order.
5. Reproducibility Boundary:
   Input state fingerprint guarantees parity of analytical inputs, Knowledge Base
   parameters, and engine configurations. Hardware-level floating-point variations
   (e.g., x86 vs ARM64 FMA or compiler SIMD differences) are outside the scope
   of input hashing.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from typing import Any, Sequence

import numpy as np

from quantivis_core.types import CascadeRule, Scenario


def normalize_float(val: float) -> float:
    """Validate and normalize a binary64 floating-point number.

    Rejects non-finite values (NaN, Inf) and normalizes signed zero (-0.0 -> 0.0).
    Preserves exact binary64 value for all finite floats.
    """
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        raise ValueError(f"Non-finite float value not allowed in analytical canonicalization: {val!r}")
    if f == 0.0:
        return 0.0
    return f


def canonicalize_value(val: Any) -> Any:
    """Recursively canonicalize Python objects for deterministic JSON serialization."""
    if isinstance(val, (float, np.floating)):
        return normalize_float(float(val))
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, str):
        return val
    if isinstance(val, bool):
        return bool(val)
    if val is None:
        return None
    if isinstance(val, dict):
        return {
            str(k): canonicalize_value(v)
            for k, v in sorted(val.items(), key=lambda item: str(item[0]))
        }
    if isinstance(val, (list, tuple)):
        return [canonicalize_value(x) for x in val]
    if isinstance(val, np.ndarray):
        return [canonicalize_value(x) for x in val.tolist()]
    if hasattr(val, "__dataclass_fields__"):
        return canonicalize_value(dataclasses.asdict(val))
    raise TypeError(f"Unsupported analytical type for canonicalization: {type(val)}")


def canonical_json_dumps(data: Any) -> bytes:
    """Serialize data into deterministic, whitespace-stripped UTF-8 JSON bytes."""
    canonical_obj = canonicalize_value(data)
    return json.dumps(
        canonical_obj,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def canonicalize_scenario(scenario: Scenario) -> dict[str, Any]:
    """Extract and normalize all analytically material scenario parameters."""
    return {
        "code": scenario.code,
        "name": scenario.name,
        "tef_min": normalize_float(scenario.tef_min),
        "tef_ml": normalize_float(scenario.tef_ml),
        "tef_max": normalize_float(scenario.tef_max),
        "vulnerability": normalize_float(scenario.vulnerability),
        "primary_loss_min": normalize_float(scenario.primary_loss_min),
        "primary_loss_ml": normalize_float(scenario.primary_loss_ml),
        "primary_loss_max": normalize_float(scenario.primary_loss_max),
        "fx_share": normalize_float(scenario.fx_share),
        "secondary_probability": normalize_float(scenario.secondary_probability),
        "secondary_loss_min": normalize_float(scenario.secondary_loss_min),
        "secondary_loss_ml": normalize_float(scenario.secondary_loss_ml),
        "secondary_loss_max": normalize_float(scenario.secondary_loss_max),
        "confidence": scenario.confidence,
    }


def canonicalize_scenarios(scenarios: Sequence[Scenario]) -> list[dict[str, Any]]:
    """Sort scenarios lexicographically by code and canonicalize each."""
    sorted_scenarios = sorted(scenarios, key=lambda s: s.code)
    return [canonicalize_scenario(s) for s in sorted_scenarios]


def canonicalize_cascade_rules(rules: Sequence[CascadeRule]) -> list[dict[str, Any]]:
    """Sort cascade rules by (trigger_code, affected_code) and canonicalize parameters."""
    sorted_rules = sorted(rules, key=lambda r: (r.trigger_code, r.affected_code))
    return [
        {
            "trigger_code": r.trigger_code,
            "affected_code": r.affected_code,
            "uplift": normalize_float(r.uplift),
        }
        for r in sorted_rules
    ]


def canonicalize_correlation_matrix(
    scenarios: Sequence[Scenario],
    correlation_matrix: np.ndarray | None,
) -> list[list[float]] | None:
    """Permute correlation matrix rows and columns to align strictly with sorted scenario codes."""
    if correlation_matrix is None:
        return None

    orig_codes = [s.code for s in scenarios]
    code_to_orig_idx = {code: i for i, code in enumerate(orig_codes)}
    sorted_codes = sorted(orig_codes)
    n = len(sorted_codes)

    matrix_list: list[list[float]] = []
    for i in range(n):
        row: list[float] = []
        orig_i = code_to_orig_idx[sorted_codes[i]]
        for j in range(n):
            orig_j = code_to_orig_idx[sorted_codes[j]]
            row.append(normalize_float(float(correlation_matrix[orig_i, orig_j])))
        matrix_list.append(row)

    return matrix_list


def build_canonical_analytical_state(
    baseline_inputs: dict,
    calibrated_inputs: dict,
    fx_min: float,
    fx_ml: float,
    fx_max: float,
    base_fx: float,
    trials: int,
    seed: int,
    correlated: bool,
) -> dict[str, Any]:
    """Construct the complete, deterministic canonical analytical state payload."""
    return {
        "format": "quantivis-canonical-analytical-state-v1",
        "simulation_config": {
            "trials": int(trials),
            "seed": int(seed),
            "correlated": bool(correlated),
            "fx_min": normalize_float(fx_min),
            "fx_ml": normalize_float(fx_ml),
            "fx_max": normalize_float(fx_max),
            "base_fx": normalize_float(base_fx),
        },
        "baseline": {
            "scenarios": canonicalize_scenarios(baseline_inputs["scenarios"]),
            "cascade_rules": canonicalize_cascade_rules(baseline_inputs.get("cascade_rules") or []),
            "correlation_matrix": canonicalize_correlation_matrix(
                baseline_inputs["scenarios"], baseline_inputs.get("correlation_matrix")
            ),
        },
        "calibrated": {
            "scenarios": canonicalize_scenarios(calibrated_inputs["scenarios"]),
            "cascade_rules": canonicalize_cascade_rules(calibrated_inputs.get("cascade_rules") or []),
            "correlation_matrix": canonicalize_correlation_matrix(
                calibrated_inputs["scenarios"], calibrated_inputs.get("correlation_matrix")
            ),
        },
    }


def compute_input_state_fingerprint(canonical_payload: dict[str, Any]) -> tuple[bytes, str]:
    """Serialize canonical state and return (canonical_bytes, sha256_hex_digest)."""
    canonical_bytes = canonical_json_dumps(canonical_payload)
    fingerprint = hashlib.sha256(canonical_bytes).hexdigest()
    return canonical_bytes, fingerprint
