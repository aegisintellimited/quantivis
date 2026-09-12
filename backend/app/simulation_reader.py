"""
QUAN-15 Phase 3: the Simulation Reader (backend read slice for
GET /api/assessments/{id}/simulations/latest).

Same module-boundary discipline as app/calibration_reader.py: strictly
read-only assembly of an ALREADY-PERSISTED SimulationRun/
SimulationScenarioResult into the response shape. Never calls
app.simulation_engine.run_and_persist_simulation, never recomputes a
statistic -- everything here was already decided and written by
simulation_engine.py at simulation time; this module only re-reads and
re-shapes it, resolving risk_model_id to code/name the same way
calibration_reader.py already resolves scenario identity.

build_simulation_run_out() is also used directly by the POST /simulate
endpoint (on the SimulationRun run_and_persist_simulation() just
created) -- one assembly function, not two independently-maintained
copies of the same response shape.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.knowledge_models import RiskModel
from app.simulation_models import SimulationRun, SimulationScenarioResult


class SimulationReadError(Exception):
    """Base class for all simulation_reader errors."""


class NoSimulationRunExistsError(SimulationReadError):
    """Raised when an assessment has no persisted SimulationRun rows yet
    (the ordinary, expected case before the first successful POST
    /simulate)."""


# --- response models -------------------------------------------------------

class SimulationScenarioResultOut(BaseModel):
    risk_model_code: str
    risk_model_name: str
    mean: float
    median: float
    p95: float
    p99: float
    contribution_pct: float | None
    baseline_mean: float | None = None
    baseline_median: float | None = None
    baseline_p95: float | None = None
    baseline_p99: float | None = None
    realised_reduction_mean: float | None = None


class SimulationRunOut(BaseModel):
    id: uuid.UUID
    assessment_id: uuid.UUID
    status: str
    trials: int
    seed: int
    correlated: bool
    knowledge_base_version_id: uuid.UUID
    started_at: datetime | None
    completed_at: datetime | None
    eal_mean: float | None
    eal_median: float | None
    p95: float | None
    p99: float | None
    # Reference Model v1 baseline exposure metrics (inherent risk)
    baseline_eal_mean: float | None = None
    baseline_eal_median: float | None = None
    baseline_p95: float | None = None
    baseline_p99: float | None = None
    # Derived Estimated Financial Risk Reduction (ΔEAL, ΔP95, ΔP99)
    realised_reduction_eal_mean: float | None = None
    realised_reduction_p95: float | None = None
    realised_reduction_p99: float | None = None
    # Analytical Provenance (QUAN-71)
    engine_version: str | None = None
    input_state_fingerprint: str | None = None
    git_commit_sha: str | None = None
    contract_version: str | None = None
    scenario_results: list[SimulationScenarioResultOut]


# --- assembly ---------------------------------------------------------------

def get_latest_simulation_run(db: Session, assessment: Assessment) -> SimulationRunOut:
    """The most recently completed SimulationRun for this assessment.
    Multiple runs can exist (Phase 2's append-only decision) -- ordered
    by completed_at, never null for a persisted row since Phase 2's
    engine is synchronous and always sets it before commit."""
    simulation_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment.id)
        .order_by(SimulationRun.completed_at.desc())
        .first()
    )
    if simulation_run is None:
        raise NoSimulationRunExistsError(f"Assessment {assessment.id} has no simulation runs yet.")

    return build_simulation_run_out(db, simulation_run)


def build_simulation_run_out(db: Session, simulation_run: SimulationRun) -> SimulationRunOut:
    rows = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == simulation_run.id)
        .all()
    )

    # SimulationScenarioResult carries no sequence_number of its own --
    # this is a presentation-order nicety (matching every other list in
    # this API), not the QUAN-5 numerical-contract ordering, which is
    # already fully enforced and proven at simulation_adapter.py's
    # load_simulation_inputs() level (Phase 1), upstream of this
    # already-persisted, already-correct data.
    by_sequence = sorted(
        ((db.get(RiskModel, row.risk_model_id), row) for row in rows),
        key=lambda pair: pair[0].sequence_number,
    )

    scenario_results = []
    for risk_model, row in by_sequence:
        mean = float(row.mean)
        baseline_mean = _maybe_float(row.baseline_mean)
        scenario_results.append(
            SimulationScenarioResultOut(
                risk_model_code=risk_model.code,
                risk_model_name=risk_model.name,
                mean=mean,
                median=float(row.median),
                p95=float(row.p95),
                p99=float(row.p99),
                contribution_pct=_maybe_float(row.contribution_pct),
                baseline_mean=baseline_mean,
                baseline_median=_maybe_float(row.baseline_median),
                baseline_p95=_maybe_float(row.baseline_p95),
                baseline_p99=_maybe_float(row.baseline_p99),
                realised_reduction_mean=(
                    baseline_mean - mean if baseline_mean is not None else None
                ),
            )
        )

    eal_mean = _maybe_float(simulation_run.eal_mean)
    p95 = _maybe_float(simulation_run.p95)
    p99 = _maybe_float(simulation_run.p99)

    baseline_eal_mean = _maybe_float(simulation_run.baseline_eal_mean)
    baseline_p95 = _maybe_float(simulation_run.baseline_p95)
    baseline_p99 = _maybe_float(simulation_run.baseline_p99)

    return SimulationRunOut(
        id=simulation_run.id,
        assessment_id=simulation_run.assessment_id,
        status=simulation_run.status,
        trials=simulation_run.trials,
        seed=simulation_run.seed,
        correlated=simulation_run.correlated,
        knowledge_base_version_id=simulation_run.knowledge_base_version_id,
        started_at=simulation_run.started_at,
        completed_at=simulation_run.completed_at,
        eal_mean=eal_mean,
        eal_median=_maybe_float(simulation_run.eal_median),
        p95=p95,
        p99=p99,
        baseline_eal_mean=baseline_eal_mean,
        baseline_eal_median=_maybe_float(simulation_run.baseline_eal_median),
        baseline_p95=baseline_p95,
        baseline_p99=baseline_p99,
        realised_reduction_eal_mean=(
            baseline_eal_mean - eal_mean
            if baseline_eal_mean is not None and eal_mean is not None
            else None
        ),
        realised_reduction_p95=(
            baseline_p95 - p95
            if baseline_p95 is not None and p95 is not None
            else None
        ),
        realised_reduction_p99=(
            baseline_p99 - p99
            if baseline_p99 is not None and p99 is not None
            else None
        ),
        engine_version=simulation_run.engine_version,
        input_state_fingerprint=simulation_run.input_state_fingerprint,
        git_commit_sha=simulation_run.git_commit_sha,
        contract_version=simulation_run.contract_version,
        scenario_results=scenario_results,
    )


def _maybe_float(value) -> float | None:
    return None if value is None else float(value)
