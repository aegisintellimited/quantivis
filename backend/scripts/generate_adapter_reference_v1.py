"""Generate the adapter_reference_v1 fixture (QUAN-15 Phase 1D).

See tests/fixtures/adapter_reference_v1/README.md for what this fixture
is and why it is a separate, legitimate reference distinct from
golden_master_v4 -- read that before touching this script.

Deliberately independent of app.simulation_adapter: this script queries
the real KB-level tables (risk_models, cascade_rule_defaults,
correlation_defaults, knowledge_base_versions) directly and builds
quantivis_core typed objects by hand, using none of
simulation_adapter.py's mapping functions. The whole point of this
fixture is to give the adapter something to be checked against that
wasn't produced by the adapter itself.

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.generate_adapter_reference_v1
"""
from __future__ import annotations

import pathlib

import numpy as np

from app.database import SessionLocal
from app.knowledge_models import CascadeRuleDefault, CorrelationDefault, KnowledgeBaseVersion, RiskModel
from quantivis_core.simulation import run_simulation
from quantivis_core.types import CascadeRule, Scenario

FIXTURE_DIR = pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "adapter_reference_v1"
N_TRIALS = 10_000
SEED = 42


def build_reference_inputs(db):
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == "v1.0").one()
    if kb.fx_min is None:
        raise RuntimeError("knowledge_base_versions 'v1.0' has no FX values -- run populate_knowledge_base_fx first.")

    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    if len(risk_models) != 8:
        raise RuntimeError(f"expected 8 risk_models, found {len(risk_models)}")

    missing_baseline = [rm.code for rm in risk_models if rm.baseline_tef_min is None]
    if missing_baseline:
        raise RuntimeError(f"risk_models missing baseline values: {missing_baseline}")

    scenarios = [
        Scenario(
            code=rm.code,
            name=rm.name,
            sequence_number=rm.sequence_number,
            tef_min=float(rm.baseline_tef_min),
            tef_ml=float(rm.baseline_tef_ml),
            tef_max=float(rm.baseline_tef_max),
            vulnerability=float(rm.baseline_vulnerability),
            primary_loss_min=float(rm.baseline_primary_loss_min),
            primary_loss_ml=float(rm.baseline_primary_loss_ml),
            primary_loss_max=float(rm.baseline_primary_loss_max),
            fx_share=float(rm.baseline_fx_share),
            secondary_probability=float(rm.baseline_secondary_probability),
            secondary_loss_min=float(rm.baseline_secondary_loss_min),
            secondary_loss_ml=float(rm.baseline_secondary_loss_ml),
            secondary_loss_max=float(rm.baseline_secondary_loss_max),
            confidence=rm.baseline_confidence,
        )
        for rm in risk_models
    ]
    code_by_risk_model_id = {rm.id: rm.code for rm in risk_models}

    cascade_defaults = (
        db.query(CascadeRuleDefault)
        .filter(CascadeRuleDefault.knowledge_base_version_id == kb.id)
        .order_by(CascadeRuleDefault.sequence_number)
        .all()
    )
    # Point anchors (ADR-012): default_uplift_min == default_uplift_max.
    for c in cascade_defaults:
        if c.default_uplift_min != c.default_uplift_max:
            raise RuntimeError(f"cascade_rule_defaults {c.id} is not a degenerate point anchor -- min != max")

    cascade_rules = [
        CascadeRule(
            trigger_code=code_by_risk_model_id[c.trigger_risk_model_id],
            affected_code=code_by_risk_model_id[c.affected_risk_model_id],
            uplift=float(c.default_uplift_min),
            sequence_number=c.sequence_number,
        )
        for c in cascade_defaults
    ]

    correlation_defaults = db.query(CorrelationDefault).filter(CorrelationDefault.knowledge_base_version_id == kb.id).all()
    for c in correlation_defaults:
        if c.default_coefficient_min != c.default_coefficient_max:
            raise RuntimeError(f"correlation_defaults {c.id} is not a degenerate point anchor -- min != max")

    scenario_codes = [s.code for s in scenarios]
    index_by_code = {code: i for i, code in enumerate(scenario_codes)}
    n = len(scenarios)
    correlation_matrix = np.eye(n)
    for c in correlation_defaults:
        i = index_by_code[code_by_risk_model_id[c.risk_model_a_id]]
        j = index_by_code[code_by_risk_model_id[c.risk_model_b_id]]
        correlation_matrix[i, j] = float(c.default_coefficient_min)
        correlation_matrix[j, i] = float(c.default_coefficient_min)

    return {
        "scenarios": scenarios,
        "cascade_rules": cascade_rules,
        "correlation_matrix": correlation_matrix,
        "fx_min": float(kb.fx_min),
        "fx_ml": float(kb.fx_ml),
        "fx_max": float(kb.fx_max),
        "base_fx": float(kb.base_fx),
    }


def main():
    db = SessionLocal()
    try:
        inputs = build_reference_inputs(db)
    finally:
        db.close()

    result = run_simulation(
        inputs["scenarios"],
        inputs["fx_min"], inputs["fx_ml"], inputs["fx_max"], inputs["base_fx"],
        n_trials=N_TRIALS,
        seed=SEED,
        correlation_matrix=inputs["correlation_matrix"],
        cascade_rules=inputs["cascade_rules"],
        # business_interruption and defence_failures deliberately omitted
        # (None -> {} / [] inside run_simulation) -- QUAN-15 decision 4,
        # explicitly out of scope, tracked as QUAN-43.
    )
    if result.correlation_matrix_repaired:
        raise RuntimeError("correlation matrix required repair -- reference would not be a clean point of comparison")

    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    arrays = {
        "total_loss": result.total_loss,
        "fx_draws": result.fx_draws,
        "events_by_scenario": result.events_by_scenario,
    }
    for scenario in inputs["scenarios"]:
        arrays[f"scenario_loss__{scenario.code}"] = result.per_scenario_losses[scenario.code]
        arrays[f"scenario_secondary__{scenario.code}"] = result.per_scenario_secondary[scenario.code]

    npz_path = FIXTURE_DIR / f"adapter_reference_v1_seed{SEED}_trials{N_TRIALS}.npz"
    np.savez(npz_path, **arrays)

    print(f"Wrote {npz_path}")
    print(f"total_loss mean: {result.total_loss.mean():,.2f}")
    print(f"total_loss median: {np.median(result.total_loss):,.2f}")
    print(f"total_loss p95: {np.percentile(result.total_loss, 95):,.2f}")
    print(f"total_loss p99: {np.percentile(result.total_loss, 99):,.2f}")
    print("scenario codes (order matters, matches correlation_matrix positions):")
    for s in inputs["scenarios"]:
        print(f"  {s.sequence_number}: {s.code} ({s.name})")


if __name__ == "__main__":
    main()
