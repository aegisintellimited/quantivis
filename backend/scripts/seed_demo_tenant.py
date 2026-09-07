"""
QUAN-57A: Seed script for the Gateway Bank Plc demo tenant and Golden Scenario.

Establishes a canonical, deterministic reference environment executing the real
Quantivis assessment lifecycle:
    Organisation -> Users -> Assessment -> Control Responses -> Calibration
    -> Review Gate Approval -> Security Investments -> Simulation

Usage:
    # Idempotent seed (creates if missing, reports existing if already present):
    python3 -m scripts.seed_demo_tenant

    # Reset and re-seed (both flags strictly required for safety):
    python3 -m scripts.seed_demo_tenant --reset --confirm-reset-demo-tenant

Production Safety:
    - In production/staging (ENVIRONMENT in ['production', 'prod', 'staging']),
      requires ENABLE_DEMO_TENANT=true; aborts otherwise.
    - DEMO_USER_PASSWORD must be supplied via environment/secret in production;
      fallback to development default is strictly forbidden in production/staging.
    - Reset logic is strictly tenant-scoped (Gateway Bank Plc / @gatewaybank.demo);
      TRUNCATE or unscoped DELETE is never used.

CRN Boundary:
    Both baseline and residual simulations use seed 42 and the same simulation
    configuration, providing deterministic paired execution and common-random-number
    alignment at the systemic simulation layer. Strict micro-level random-stream
    equivalence is not assumed.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import pathlib
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
    CalibrationEditLog,
    CalibrationReview,
)
from app.calibration_engine import calibrate_assessment
from app.control_contribution import compute_control_contribution
from app.database import SessionLocal
from app.investment_models import SecurityInvestment
from app.investments import create_investment
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, OrganisationMembership, Role, User
from app.review_gate import submit_review
from app.schemas import SecurityInvestmentCreateIn
from app.security import hash_password
from app.simulation_engine import run_and_persist_simulation
from app.simulation_models import ControlRoiResult, SimulationRun, SimulationScenarioResult

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("seed_demo_tenant")

ORGANISATION_NAME = "Gateway Bank Plc"
DEMO_EMAIL_DOMAIN = "@gatewaybank.demo"
DEFAULT_DEV_PASSWORD = "GatewayDemo2026!"
PINNED_KB_LABEL = "v1.0"

DEFAULT_CONFIG_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "tests"
    / "fixtures"
    / "golden_scenario"
    / "golden_scenario_v1.json"
)
FALLBACK_CONFIG_PATH = pathlib.Path(__file__).resolve().parents[1] / "golden_scenario_v1.json"


def load_golden_scenario_spec(config_path: pathlib.Path | str | None = None) -> dict[str, Any]:
    """
    Loads and returns the canonical Golden Scenario contract from JSON.
    """
    target_path = None
    if config_path:
        target_path = pathlib.Path(config_path)
    elif DEFAULT_CONFIG_PATH.exists():
        target_path = DEFAULT_CONFIG_PATH
    elif FALLBACK_CONFIG_PATH.exists():
        target_path = FALLBACK_CONFIG_PATH
    else:
        raise FileNotFoundError(
            f"Could not find golden_scenario_v1.json at {DEFAULT_CONFIG_PATH} or {FALLBACK_CONFIG_PATH}"
        )

    with open(target_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if "contract" not in data:
        raise ValueError(f"Invalid Golden Scenario spec in {target_path}: missing 'contract' block")

    return data["contract"]


def resolve_demo_password(cli_password: str | None = None) -> str:
    """
    Resolves the demo user password with strict production safety:
    1. CLI arg --password if explicitly provided.
    2. DEMO_USER_PASSWORD environment variable.
    3. In development environments ONLY (ENVIRONMENT != 'production' and ENVIRONMENT != 'staging'),
       fall back to a development-only default.
    4. In production/staging, DEMO_USER_PASSWORD is strictly required; raises ValueError if unset.
    """
    if cli_password:
        return cli_password

    env_pwd = os.getenv("DEMO_USER_PASSWORD")
    if env_pwd:
        return env_pwd

    env_name = os.getenv("ENVIRONMENT", "development").lower()
    is_prod_or_staging = env_name in ("production", "prod", "staging")

    if is_prod_or_staging:
        raise ValueError(
            f"CRITICAL SECURITY ERROR: DEMO_USER_PASSWORD environment variable is required "
            f"in {env_name} environment. Refusing to use fallback credentials."
        )

    logger.info("Using development demo user password fallback (environment: development)")
    return DEFAULT_DEV_PASSWORD


def check_production_safety(db: Session) -> None:
    """
    Ensures production safeguards pass before executing any seed or reset operation.
    """
    env_name = os.getenv("ENVIRONMENT", "development").lower()
    enable_demo = os.getenv("ENABLE_DEMO_TENANT", "").lower() in ("1", "true", "yes")

    is_prod_or_staging = env_name in ("production", "prod", "staging")
    if is_prod_or_staging and not enable_demo:
        raise RuntimeError(
            f"CRITICAL SAFETY ABORT: ENVIRONMENT is '{env_name}', but ENABLE_DEMO_TENANT is not 'true'. "
            "Demo seeding and reset operations are strictly forbidden in production/staging without explicit authorization."
        )

    db_name = db.execute(text("SELECT current_database()")).scalar()
    logger.info(f"Verified connected database: '{db_name}' (environment: '{env_name}')")


def inspect_existing_demo_tenant(db: Session) -> dict[str, Any] | None:
    """
    Inspects whether Gateway Bank Plc already exists and verifies its structural integrity.
    Returns summary dict if complete/healthy, or None if the organisation does not exist.
    """
    org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
    if org is None:
        return None

    # Inspect demo users
    ciso = db.query(User).filter(User.email == "ciso@gatewaybank.demo").first()
    executive = db.query(User).filter(User.email == "executive@gatewaybank.demo").first()
    analyst = db.query(User).filter(User.email == "analyst@gatewaybank.demo").first()
    users_found = [u for u in (ciso, executive, analyst) if u is not None]

    # Inspect assessment
    assessment = db.query(Assessment).filter(Assessment.organisation_id == org.id).first()

    control_responses_count = 0
    calibrated_scenarios_count = 0
    review_approved = False
    investments_count = 0
    simulation_run = None

    if assessment:
        control_responses_count = (
            db.query(AssessmentControlResponse)
            .filter(AssessmentControlResponse.assessment_id == assessment.id)
            .count()
        )
        calibrated_scenarios_count = (
            db.query(CalibratedScenario)
            .filter(CalibratedScenario.assessment_id == assessment.id)
            .count()
        )
        review = (
            db.query(CalibrationReview)
            .filter(
                CalibrationReview.assessment_id == assessment.id,
                CalibrationReview.status == "approved",
            )
            .first()
        )
        review_approved = review is not None
        investments_count = (
            db.query(SecurityInvestment)
            .filter(SecurityInvestment.assessment_id == assessment.id)
            .count()
        )
        simulation_run = (
            db.query(SimulationRun)
            .filter(
                SimulationRun.assessment_id == assessment.id,
                SimulationRun.status == "completed",
            )
            .order_by(SimulationRun.completed_at.desc().nullslast())
            .first()
        )

    is_healthy = (
        len(users_found) == 3
        and assessment is not None
        and control_responses_count == 10
        and calibrated_scenarios_count == 8
        and review_approved
        and investments_count == 9
        and simulation_run is not None
    )

    return {
        "organisation_id": str(org.id),
        "organisation_name": org.name,
        "is_healthy": is_healthy,
        "users_count": len(users_found),
        "assessment_id": str(assessment.id) if assessment else None,
        "assessment_status": assessment.status if assessment else None,
        "control_responses_count": control_responses_count,
        "calibrated_scenarios_count": calibrated_scenarios_count,
        "review_approved": review_approved,
        "investments_count": investments_count,
        "simulation_run_id": str(simulation_run.id) if simulation_run else None,
        "eal_mean": float(simulation_run.eal_mean) if simulation_run and simulation_run.eal_mean is not None else None,
        "baseline_eal_mean": float(simulation_run.baseline_eal_mean) if simulation_run and simulation_run.baseline_eal_mean is not None else None,
    }


def reset_demo_tenant(db: Session, confirm: bool) -> None:
    """
    Performs a safe, strictly tenant-scoped teardown of Gateway Bank Plc and its demo users.
    Requires confirm=True to proceed. Never uses TRUNCATE or unscoped DELETE.
    """
    if not confirm:
        raise RuntimeError(
            "Reset aborted: --reset requires --confirm-reset-demo-tenant to prevent accidental data loss."
        )

    org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
    if org is None:
        logger.info(f"No existing organisation '{ORGANISATION_NAME}' found to reset.")
        return

    org_id = org.id
    logger.info(f"Initiating scoped reset of demo organisation '{ORGANISATION_NAME}' (ID: {org_id})")

    # 1. Fetch assessments for this demo organisation
    assessments = db.query(Assessment).filter(Assessment.organisation_id == org_id).all()
    assessment_ids = [a.id for a in assessments]

    if assessment_ids:
        # Fetch simulation runs
        sim_runs = db.query(SimulationRun).filter(SimulationRun.assessment_id.in_(assessment_ids)).all()
        sim_run_ids = [s.id for s in sim_runs]

        if sim_run_ids:
            deleted_results = (
                db.query(SimulationScenarioResult)
                .filter(SimulationScenarioResult.simulation_run_id.in_(sim_run_ids))
                .delete(synchronize_session=False)
            )
            deleted_rois = (
                db.query(ControlRoiResult)
                .filter(ControlRoiResult.simulation_run_id.in_(sim_run_ids))
                .delete(synchronize_session=False)
            )
            deleted_sims = (
                db.query(SimulationRun)
                .filter(SimulationRun.id.in_(sim_run_ids))
                .delete(synchronize_session=False)
            )
            logger.info(f"Deleted {deleted_sims} simulation runs ({deleted_results} scenario results, {deleted_rois} ROI results).")

        # Delete assessment child records
        deleted_invs = (
            db.query(SecurityInvestment)
            .filter(SecurityInvestment.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_reviews = (
            db.query(CalibrationReview)
            .filter(CalibrationReview.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_edits = (
            db.query(CalibrationEditLog)
            .filter(CalibrationEditLog.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_applied = (
            db.query(CalibrationAppliedRule)
            .filter(CalibrationAppliedRule.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_cascades = (
            db.query(CalibratedCascadeRule)
            .filter(CalibratedCascadeRule.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_corrs = (
            db.query(CalibratedCorrelation)
            .filter(CalibratedCorrelation.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_scenarios = (
            db.query(CalibratedScenario)
            .filter(CalibratedScenario.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_responses = (
            db.query(AssessmentControlResponse)
            .filter(AssessmentControlResponse.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_selections = (
            db.query(AssessmentRiskModelSelection)
            .filter(AssessmentRiskModelSelection.assessment_id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        deleted_assessments = (
            db.query(Assessment)
            .filter(Assessment.id.in_(assessment_ids))
            .delete(synchronize_session=False)
        )
        logger.info(
            f"Deleted {deleted_assessments} assessments ({deleted_responses} responses, {deleted_scenarios} calibrated scenarios, {deleted_invs} investments, {deleted_reviews} reviews)."
        )

    # 2. Delete memberships strictly for this organisation
    deleted_memberships = (
        db.query(OrganisationMembership)
        .filter(OrganisationMembership.organisation_id == org_id)
        .delete(synchronize_session=False)
    )
    logger.info(f"Deleted {deleted_memberships} memberships for organisation {org_id}.")

    # 3. Delete demo users (@gatewaybank.demo) who have no remaining memberships in other organisations
    demo_users = db.query(User).filter(User.email.like(f"%{DEMO_EMAIL_DOMAIN}")).all()
    deleted_users_count = 0
    for u in demo_users:
        remaining = db.query(OrganisationMembership).filter(OrganisationMembership.user_id == u.id).count()
        if remaining == 0:
            db.delete(u)
            deleted_users_count += 1
    logger.info(f"Deleted {deleted_users_count} demo users (@gatewaybank.demo).")

    # 4. Delete the organisation itself
    db.delete(org)
    db.commit()
    logger.info(f"Successfully completed scoped reset of demo organisation '{ORGANISATION_NAME}' (ID: {org_id}).")


def seed_golden_demo_tenant(
    db: Session,
    spec: dict[str, Any] | None = None,
    password: str | None = None,
    warm_cache: bool = True,
) -> dict[str, Any]:
    """
    Seeds the canonical Gateway Bank Plc demo tenant and executes the complete Quantivis lifecycle:
        Organisation -> Users -> Assessment -> Control Responses -> Calibration
        -> Review Gate Approval -> Security Investments -> Simulation

    Returns a comprehensive execution report.
    """
    if spec is None:
        spec = load_golden_scenario_spec()

    pw = resolve_demo_password(password)
    hashed_pw = hash_password(pw)

    # 1. Pinned Knowledge Base Verification
    kb_label = spec.get("knowledge_base_version", PINNED_KB_LABEL)
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == kb_label).first()
    if kb is None:
        raise RuntimeError(
            f"Pinned KnowledgeBaseVersion '{kb_label}' does not exist in database. "
            "Execute 'python3 -m scripts.seed_knowledge_base_v1' first."
        )

    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    if len(risk_models) != 8:
        raise RuntimeError(f"Expected 8 RiskModels for KB '{kb_label}', found {len(risk_models)}")

    # 2. Create Organisation
    tenant_profile = spec["tenant_profile"]
    org = Organisation(
        id=uuid.uuid4(),
        name=tenant_profile.get("organisation_name", ORGANISATION_NAME),
        industry=tenant_profile.get("industry", "Banking & Financial Services"),
        country=tenant_profile.get("country", "Nigeria"),
    )
    db.add(org)
    db.flush()
    logger.info(f"Created demo organisation '{org.name}' (ID: {org.id})")

    # 3. Create Demo Users & Memberships
    users_by_role: dict[str, User] = {}
    for user_spec in spec["demo_users"]:
        user = User(
            id=uuid.uuid4(),
            email=user_spec["email"],
            full_name=user_spec["full_name"],
            hashed_password=hashed_pw,
            is_active=True,
        )
        db.add(user)
        db.flush()

        role_enum = Role(user_spec["role"])
        membership = OrganisationMembership(
            id=uuid.uuid4(),
            user_id=user.id,
            organisation_id=org.id,
            role=role_enum,
        )
        db.add(membership)
        users_by_role[user_spec["role"]] = user
        logger.info(f"Created demo user '{user.email}' with role '{role_enum.value}'")

    ciso_user = users_by_role["ciso"]

    # 4. Create Golden Assessment
    bp = tenant_profile.get("business_profile", {})
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="draft",
        industry=org.industry,
        country=org.country,
        annual_revenue=bp.get("annual_revenue", 180_000_000_000.0),
        employees=bp.get("employees", 3500),
        customer_count=bp.get("customer_count", 2200000),
        avg_revenue_per_day=bp.get("avg_revenue_per_day", 492_800_000.0),
        annual_cyber_budget=bp.get("annual_cyber_budget", 1_200_000_000.0),
        max_tolerable_outage_hours=bp.get("max_tolerable_outage_hours", 4.0),
        critical_applications=bp.get("critical_applications"),
        cloud_providers=bp.get("cloud_providers"),
        regulatory_frameworks=bp.get("regulatory_frameworks"),
        created_by=ciso_user.id,
    )
    db.add(assessment)
    db.flush()
    logger.info(f"Created Golden Assessment (ID: {assessment.id})")

    # 5. Select All 8 Risk Models (Ordering Contract QUAN-5)
    for rm in risk_models:
        db.add(
            AssessmentRiskModelSelection(
                id=uuid.uuid4(),
                assessment_id=assessment.id,
                risk_model_id=rm.id,
            )
        )
    db.flush()

    # 6. Populate 10 Control Responses
    control_responses = spec["control_responses"]
    for c_code, maturity in control_responses.items():
        db.add(
            AssessmentControlResponse(
                id=uuid.uuid4(),
                assessment_id=assessment.id,
                control_code=c_code,
                maturity_level=maturity,
            )
        )
    db.flush()
    logger.info(f"Populated {len(control_responses)} control responses")

    # 7. Execute Calibration Engine
    calibrate_assessment(db, assessment)
    db.flush()
    logger.info(f"Calibrated assessment {assessment.id} (status: '{assessment.status}')")

    # 8. Submit Review Gate Approval
    review = submit_review(
        db,
        assessment=assessment,
        reviewer=ciso_user,
        status="approved",
        notes="Annual calibration review approved for Gateway Bank Plc baseline",
    )
    db.flush()
    logger.info(f"Review Gate approved by CISO (status: '{assessment.status}')")

    # 9. Create 9 Security Investments
    created_investments: list[SecurityInvestment] = []
    for inv_spec in spec["security_investments"]:
        p_end = (
            date.fromisoformat(inv_spec["period_end"])
            if inv_spec.get("period_end")
            else None
        )
        payload = SecurityInvestmentCreateIn(
            name=inv_spec["name"],
            category=inv_spec["category"],
            cost_type=inv_spec["cost_type"],
            amount=Decimal(str(inv_spec["amount"])),
            currency=inv_spec["currency"],
            period_start=date.fromisoformat(inv_spec["period_start"]),
            period_end=p_end,
            amortisation_years=inv_spec.get("amortisation_years"),
            control_code=inv_spec.get("control_code"),
            is_reference_cost=inv_spec.get("is_reference_cost", False),
            notes=inv_spec.get("notes"),
        )
        inv = create_investment(db, assessment, ciso_user, payload)
        created_investments.append(inv)
    logger.info(f"Created {len(created_investments)} security investments")

    # 10. Run and Persist Simulation (seed=42, trials=10000, correlated=True)
    sim_params = spec.get("simulation_parameters", {})
    sim_run = run_and_persist_simulation(db, assessment.id)
    logger.info(
        f"Simulation completed (ID: {sim_run.id}, seed: {sim_run.seed}, trials: {sim_run.trials}, "
        f"EAL mean: ₦{sim_run.eal_mean:,.2f}, Baseline EAL mean: ₦{sim_run.baseline_eal_mean:,.2f})"
    )

    # 11. Optional Cache Warming for Control Contribution
    if warm_cache:
        try:
            compute_control_contribution(db, assessment)
            logger.info("Optional cache warming for Control Contribution completed successfully.")
        except Exception as e:
            logger.warning(f"Optional cache warming skipped: {e}")

    return {
        "status": "seeded",
        "organisation_id": str(org.id),
        "organisation_name": org.name,
        "assessment_id": str(assessment.id),
        "users_count": len(users_by_role),
        "controls_count": len(control_responses),
        "investments_count": len(created_investments),
        "simulation_run_id": str(sim_run.id),
        "eal_mean": float(sim_run.eal_mean) if sim_run.eal_mean is not None else None,
        "baseline_eal_mean": float(sim_run.baseline_eal_mean) if sim_run.baseline_eal_mean is not None else None,
    }


def main(db_session: Session | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Seed Gateway Bank Plc demo tenant and Golden Scenario."
    )
    parser.add_argument("--reset", action="store_true", help="Request reset of existing demo tenant")
    parser.add_argument(
        "--confirm-reset-demo-tenant",
        action="store_true",
        help="Confirm reset of existing demo tenant (both --reset and --confirm required)",
    )
    parser.add_argument("--password", type=str, default=None, help="Explicit demo user password")
    parser.add_argument("--config", type=str, default=None, help="Path to golden_scenario_v1.json")
    parser.add_argument(
        "--no-cache-warm",
        action="store_true",
        help="Skip optional Control Contribution cache warming",
    )

    args = parser.parse_args()

    own_session = False
    if db_session is None:
        db = SessionLocal()
        own_session = True
    else:
        db = db_session

    try:
        check_production_safety(db)
        spec = load_golden_scenario_spec(args.config)

        existing = inspect_existing_demo_tenant(db)

        if args.reset:
            if not args.confirm_reset_demo_tenant:
                logger.error("Reset requested without --confirm-reset-demo-tenant. Aborting for safety.")
                raise SystemExit(1)
            reset_demo_tenant(db, confirm=True)
            existing = None

        if existing is not None and existing.get("is_healthy"):
            logger.info(
                f"Demo tenant '{ORGANISATION_NAME}' already exists and is healthy. "
                "Idempotent check passed; no duplicate entities created."
            )
            print(json.dumps(existing, indent=2))
            return

        result = seed_golden_demo_tenant(
            db=db,
            spec=spec,
            password=args.password,
            warm_cache=not args.no_cache_warm,
        )
        print(json.dumps(result, indent=2))
    finally:
        if own_session:
            db.close()


if __name__ == "__main__":
    main()

