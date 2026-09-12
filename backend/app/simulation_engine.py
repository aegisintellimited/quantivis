"""
QUAN-15 Phase 2: the orchestration function that takes a real approved
assessment, runs it through Phase 1's adapter (app.simulation_adapter)
and quantivis_core.simulation.run_simulation(), and persists the result
as a real SimulationRun + SimulationScenarioResult rows. Matches
calibration_engine.py's module shape: one public entry point
(run_and_persist_simulation), named exceptions raised before any write,
a single all-or-nothing transaction.

No HTTP endpoint here (Phase 3, not this phase) and no changes to
app.simulation_adapter (consumed, not modified) -- see docs/adr/ and
QUAN-15's Phase 1/Phase 2 plans for the full boundary reasoning.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import numpy as np
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.config import settings
from app.core.provenance import (
    build_canonical_analytical_state,
    compute_input_state_fingerprint,
)
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.simulation_adapter import load_baseline_simulation_inputs, load_simulation_inputs
from app.simulation_models import SimulationRun, SimulationScenarioResult
import quantivis_core
from quantivis_core.simulation import run_simulation

APPROVED_STATUS = "approved"

# Mirrors SimulationRun's own schema column defaults (simulation_models.py)
# exactly -- defined here, not just relied on as ORM column defaults,
# because these same values also have to drive the actual
# run_simulation() call below. QUAN-15 decision 5: always use these,
# no per-request override this phase.
N_TRIALS = 10_000
SEED = 42
CORRELATED = True


class SimulationEngineError(Exception):
    """Base class for all simulation_engine errors."""


class AssessmentNotApprovedError(SimulationEngineError):
    """Raised when a simulation run is attempted on an assessment whose
    status isn't "approved". Mirrors calibration_engine.py's
    AssessmentNotDraftError / review_gate.py's status-precondition
    pattern -- checked here, inside the engine function itself, not left
    solely to a future endpoint layer (QUAN-15 Phase 2 investigation,
    section B)."""


def run_and_persist_simulation(db: Session, assessment_id: uuid.UUID) -> SimulationRun:
    """
    Run assessment_id's approved calibration AND its Reference Model v1 baseline
    through quantivis_core using Common Random Numbers (seed=42).
    Persists the paired result as one SimulationRun + N SimulationScenarioResult
    rows (N = number of the assessment's scenarios), written atomically.
    Raises without any side effect if the assessment doesn't exist or isn't approved.
    Re-running on an already-simulated assessment adds another independent
    SimulationRun row -- append-only, per QUAN-15 decision 6.
    """
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise SimulationEngineError(f"Assessment {assessment_id} does not exist.")
    if assessment.status != APPROVED_STATUS:
        raise AssessmentNotApprovedError(
            f"Assessment {assessment.id} has status {assessment.status!r}, not {APPROVED_STATUS!r} -- "
            "a simulation may only be run against an approved assessment."
        )

    kb = db.get(KnowledgeBaseVersion, assessment.knowledge_base_version_id)
    if kb is None:
        raise SimulationEngineError(
            f"KnowledgeBaseVersion {assessment.knowledge_base_version_id} does not exist."
        )

    baseline_inputs = load_baseline_simulation_inputs(db, assessment.knowledge_base_version_id)
    calibrated_inputs = load_simulation_inputs(db, assessment.id)

    # RiskModel.code is unique within a knowledge_base_version_id
    risk_model_id_by_code = {
        code: risk_model_id for risk_model_id, code in
        db.query(RiskModel.id, RiskModel.code)
        .filter(RiskModel.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .all()
    }

    fx_min = float(kb.fx_min)
    fx_ml = float(kb.fx_ml)
    fx_max = float(kb.fx_max)
    base_fx = float(kb.base_fx)

    # CANONICALIZE -> HASH: compute deterministic canonical state & fingerprint
    canonical_state = build_canonical_analytical_state(
        baseline_inputs=baseline_inputs,
        calibrated_inputs=calibrated_inputs,
        fx_min=fx_min,
        fx_ml=fx_ml,
        fx_max=fx_max,
        base_fx=base_fx,
        trials=N_TRIALS,
        seed=SEED,
        correlated=CORRELATED,
    )
    _, input_state_fingerprint = compute_input_state_fingerprint(canonical_state)

    started_at = datetime.now(timezone.utc)

    # 1. Baseline / Inherent simulation (Reference Model v1)
    baseline_result = run_simulation(
        baseline_inputs["scenarios"],
        fx_min, fx_ml, fx_max, base_fx,
        n_trials=N_TRIALS,
        seed=SEED,
        correlation_matrix=baseline_inputs["correlation_matrix"],
        cascade_rules=baseline_inputs["cascade_rules"],
    )

    # 2. Calibrated / Residual simulation (CRN: same seed=42, fresh generator inside run_simulation)
    calibrated_result = run_simulation(
        calibrated_inputs["scenarios"],
        fx_min, fx_ml, fx_max, base_fx,
        n_trials=N_TRIALS,
        seed=SEED,
        correlation_matrix=calibrated_inputs["correlation_matrix"],
        cascade_rules=calibrated_inputs["cascade_rules"],
    )

    completed_at = datetime.now(timezone.utc)

    eal_mean = float(np.mean(calibrated_result.total_loss))
    baseline_eal_mean = float(np.mean(baseline_result.total_loss))

    try:
        simulation_run = SimulationRun(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            status="completed",
            trials=N_TRIALS,
            seed=SEED,
            correlated=CORRELATED,
            engine_version=quantivis_core.__version__,
            input_state_fingerprint=input_state_fingerprint,
            git_commit_sha=settings.git_commit_sha,
            contract_version=settings.engine_contract_version,
            knowledge_base_version_id=assessment.knowledge_base_version_id,
            started_at=started_at,
            completed_at=completed_at,
            eal_mean=eal_mean,
            eal_median=float(np.median(calibrated_result.total_loss)),
            p95=float(np.percentile(calibrated_result.total_loss, 95)),
            p99=float(np.percentile(calibrated_result.total_loss, 99)),
            baseline_eal_mean=baseline_eal_mean,
            baseline_eal_median=float(np.median(baseline_result.total_loss)),
            baseline_p95=float(np.percentile(baseline_result.total_loss, 95)),
            baseline_p99=float(np.percentile(baseline_result.total_loss, 99)),
        )
        db.add(simulation_run)
        db.flush()

        for scenario in calibrated_inputs["scenarios"]:
            risk_model_id = risk_model_id_by_code[scenario.code]
            losses = calibrated_result.per_scenario_losses[scenario.code]
            baseline_losses = baseline_result.per_scenario_losses.get(scenario.code)
            scenario_mean = float(np.mean(losses))

            db.add(SimulationScenarioResult(
                id=uuid.uuid4(),
                simulation_run_id=simulation_run.id,
                risk_model_id=risk_model_id,
                mean=scenario_mean,
                median=float(np.median(losses)),
                p95=float(np.percentile(losses, 95)),
                p99=float(np.percentile(losses, 99)),
                contribution_pct=(100.0 * scenario_mean / eal_mean) if eal_mean != 0 else 0.0,
                baseline_mean=float(np.mean(baseline_losses)) if baseline_losses is not None else None,
                baseline_median=float(np.median(baseline_losses)) if baseline_losses is not None else None,
                baseline_p95=float(np.percentile(baseline_losses, 95)) if baseline_losses is not None else None,
                baseline_p99=float(np.percentile(baseline_losses, 99)) if baseline_losses is not None else None,
            ))
        db.flush()

        db.commit()
    except Exception:
        db.rollback()
        raise

    return simulation_run
