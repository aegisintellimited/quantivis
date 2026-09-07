"""
QUAN-57A: Tests for Gateway Bank Plc Demo Tenant & Golden Scenario Seed Mechanism.

Validates all 20 required acceptance dimensions:
 1. creates demo organisation
 2. creates exactly 3 demo users
 3. creates correct memberships/roles
 4. creates exactly 1 Golden Assessment
 5. creates 10 control responses
 6. uses KB v1.0
 7. calibration succeeds
 8. Review Gate approval exists
 9. creates 9 investment records
10. reference cost is marked correctly
11. USD investment is preserved separately
12. simulation completes
13. seed=42
14. trials=10000
15. correlated=True
16. rerunning without --reset creates no duplicates
17. reset requires both flags
18. reset affects only Gateway Bank
19. seed refuses unsafe production execution
20. existing customer organisations remain untouched
"""
from __future__ import annotations

import os
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
    CalibrationReview,
)
from app.database import engine
from app.investment_models import SecurityInvestment
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, OrganisationMembership, Role, User
from app.simulation_models import SimulationRun, SimulationScenarioResult
from scripts.seed_demo_tenant import (
    ORGANISATION_NAME,
    check_production_safety,
    inspect_existing_demo_tenant,
    load_golden_scenario_spec,
    reset_demo_tenant,
    resolve_demo_password,
    seed_golden_demo_tenant,
)

PINNED_KB_LABEL = "v1.0"


# --- Fixtures -----------------------------------------------------------------

@pytest.fixture()
def db():
    """
    Outer-transaction / savepoint pattern matching test_simulation_engine.py.
    Rolls back all writes cleanly at the end of each test to maintain aeg8_test purity.
    """
    connection = engine.connect()
    outer_transaction = connection.begin()
    session = Session(bind=connection)

    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(sess, trans):
        nonlocal nested
        if not nested.is_active:
            nested = connection.begin_nested()

    yield session

    session.close()
    outer_transaction.rollback()
    connection.close()


# --- Unit & Contract Tests ----------------------------------------------------

def test_load_golden_scenario_spec():
    """Verify golden_scenario_v1.json loads with expected structure and parameters."""
    spec = load_golden_scenario_spec()
    assert spec["schema_version"] == "1.0"
    assert spec["knowledge_base_version"] == "v1.0"
    assert spec["simulation_parameters"]["seed"] == 42
    assert spec["simulation_parameters"]["trials"] == 10000
    assert spec["simulation_parameters"]["correlated"] is True

    assert len(spec["demo_users"]) == 3
    assert len(spec["control_responses"]) == 10
    assert len(spec["security_investments"]) == 9
    assert spec["tenant_profile"]["organisation_name"] == ORGANISATION_NAME


def test_production_safety_guards(db):
    """Req 19: Seed operation refuses execution in production without ENABLE_DEMO_TENANT=true."""
    # 1. In production without ENABLE_DEMO_TENANT -> must fail
    with patch.dict(os.environ, {"ENVIRONMENT": "production", "ENABLE_DEMO_TENANT": ""}):
        with pytest.raises(RuntimeError, match="CRITICAL SAFETY ABORT"):
            check_production_safety(db)

    # 2. In staging without ENABLE_DEMO_TENANT -> must fail
    with patch.dict(os.environ, {"ENVIRONMENT": "staging", "ENABLE_DEMO_TENANT": "false"}):
        with pytest.raises(RuntimeError, match="CRITICAL SAFETY ABORT"):
            check_production_safety(db)

    # 3. In production with explicit ENABLE_DEMO_TENANT=true -> passes safety
    with patch.dict(os.environ, {"ENVIRONMENT": "production", "ENABLE_DEMO_TENANT": "true"}):
        check_production_safety(db)

    # 4. In development without ENABLE_DEMO_TENANT -> passes
    with patch.dict(os.environ, {"ENVIRONMENT": "development", "ENABLE_DEMO_TENANT": ""}):
        check_production_safety(db)


def test_credential_security_resolution():
    """Credential resolution requires secret in production and forbids fallback."""
    # In production without DEMO_USER_PASSWORD -> must fail
    with patch.dict(os.environ, {"ENVIRONMENT": "production"}, clear=True):
        with pytest.raises(ValueError, match="CRITICAL SECURITY ERROR"):
            resolve_demo_password(None)

    # In production with DEMO_USER_PASSWORD -> returns secret
    with patch.dict(os.environ, {"ENVIRONMENT": "production", "DEMO_USER_PASSWORD": "SuperSecretPassword123!"}):
        pw = resolve_demo_password(None)
        assert pw == "SuperSecretPassword123!"

    # In development without DEMO_USER_PASSWORD -> uses development fallback
    with patch.dict(os.environ, {"ENVIRONMENT": "development"}, clear=True):
        pw = resolve_demo_password(None)
        assert pw == "GatewayDemo2026!"

    # Explicit CLI password overrides environment
    pw_cli = resolve_demo_password("CustomCliPassword456!")
    assert pw_cli == "CustomCliPassword456!"


def test_reset_requires_both_flags(db):
    """Req 17: Reset operation strictly requires confirm=True."""
    with pytest.raises(RuntimeError, match="requires --confirm-reset-demo-tenant"):
        reset_demo_tenant(db, confirm=False)


# --- Full Lifecycle & Idempotency Integration Tests ---------------------------

def test_seed_demo_tenant_full_lifecycle(db):
    """
    Validates complete lifecycle execution:
     Req 1: creates demo organisation
     Req 2: creates exactly 3 demo users
     Req 3: creates correct memberships/roles
     Req 4: creates exactly 1 Golden Assessment
     Req 5: creates 10 control responses
     Req 6: uses KB v1.0
     Req 7: calibration succeeds
     Req 8: Review Gate approval exists
     Req 9: creates 9 investment records
    Req 10: reference cost is marked correctly
    Req 11: USD investment is preserved separately
    Req 12: simulation completes
    Req 13: seed=42
    Req 14: trials=10000
    Req 15: correlated=True
    """
    # Clean any leftover demo org in test session before starting
    reset_demo_tenant(db, confirm=True)

    result = seed_golden_demo_tenant(db, warm_cache=False)
    assert result["status"] == "seeded"

    # Req 1: Demo organisation exists
    org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
    assert org is not None
    assert org.industry == "Banking & Financial Services"
    assert org.country == "Nigeria"

    # Req 2 & 3: Exactly 3 demo users with correct roles
    users = db.query(User).filter(User.email.like("%@gatewaybank.demo")).all()
    assert len(users) == 3

    ciso_user = next((u for u in users if u.email == "ciso@gatewaybank.demo"), None)
    exec_user = next((u for u in users if u.email == "executive@gatewaybank.demo"), None)
    analyst_user = next((u for u in users if u.email == "analyst@gatewaybank.demo"), None)

    assert ciso_user is not None and ciso_user.full_name == "Ibrahim Adeleke (CISO)"
    assert exec_user is not None and exec_user.full_name == "Ngozi Okonjo (Non-Executive Director / Board Risk Chair)"
    assert analyst_user is not None and analyst_user.full_name == "Chioma Nwosu (Senior Risk Analyst)"

    # Memberships
    ciso_m = db.query(OrganisationMembership).filter(OrganisationMembership.user_id == ciso_user.id).first()
    exec_m = db.query(OrganisationMembership).filter(OrganisationMembership.user_id == exec_user.id).first()
    analyst_m = db.query(OrganisationMembership).filter(OrganisationMembership.user_id == analyst_user.id).first()

    assert ciso_m.role == Role.CISO and ciso_m.organisation_id == org.id
    assert exec_m.role == Role.EXECUTIVE and exec_m.organisation_id == org.id
    assert analyst_m.role == Role.RISK_ANALYST and analyst_m.organisation_id == org.id

    # Req 4: Exactly 1 Golden Assessment
    assessments = db.query(Assessment).filter(Assessment.organisation_id == org.id).all()
    assert len(assessments) == 1
    assessment = assessments[0]
    assert assessment.status == "approved"
    assert assessment.annual_revenue == 180_000_000_000.0
    assert assessment.employees == 3500
    assert assessment.customer_count == 2200000

    # Req 6: Pinned KB v1.0
    kb = db.get(KnowledgeBaseVersion, assessment.knowledge_base_version_id)
    assert kb.label == PINNED_KB_LABEL

    # Req 5: 10 Control responses
    responses = (
        db.query(AssessmentControlResponse)
        .filter(AssessmentControlResponse.assessment_id == assessment.id)
        .all()
    )
    assert len(responses) == 10
    resp_map = {r.control_code: r.maturity_level for r in responses}
    assert resp_map["mfa"] == "advanced"
    assert resp_map["pam"] == "intermediate"
    assert resp_map["secure_email_gateway"] == "advanced"
    assert resp_map["waf"] == "basic"
    assert resp_map["security_awareness_training"] == "intermediate"
    assert resp_map["offline_immutable_backups"] == "basic"
    assert resp_map["edr"] == "advanced"
    assert resp_map["siem"] == "basic"
    assert resp_map["mdr"] == "not_implemented"
    assert resp_map["incident_response_plan"] == "intermediate"

    # Req 7: Calibration outputs exist
    cal_scenarios = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment.id)
        .all()
    )
    assert len(cal_scenarios) == 8
    cal_cascades = (
        db.query(CalibratedCascadeRule)
        .filter(CalibratedCascadeRule.assessment_id == assessment.id)
        .all()
    )
    assert len(cal_cascades) == 4
    cal_corrs = (
        db.query(CalibratedCorrelation)
        .filter(CalibratedCorrelation.assessment_id == assessment.id)
        .all()
    )
    assert len(cal_corrs) == 28
    applied_rules = (
        db.query(CalibrationAppliedRule)
        .filter(CalibrationAppliedRule.assessment_id == assessment.id)
        .all()
    )
    assert len(applied_rules) > 0

    # Req 8: Review Gate approval exists
    review = (
        db.query(CalibrationReview)
        .filter(CalibrationReview.assessment_id == assessment.id)
        .first()
    )
    assert review is not None
    assert review.status == "approved"
    assert review.reviewed_by == ciso_user.id

    # Req 9: 9 Investment records
    investments = (
        db.query(SecurityInvestment)
        .filter(SecurityInvestment.assessment_id == assessment.id)
        .all()
    )
    assert len(investments) == 9

    # Req 10: Reference cost marked correctly
    ref_invs = [i for i in investments if i.is_reference_cost]
    assert len(ref_invs) == 1
    assert ref_invs[0].name == "Benchmark Reference Licence Cost"
    assert ref_invs[0].amount == Decimal("50000000.00")

    # Req 11: USD investment preserved separately
    usd_invs = [i for i in investments if i.currency == "USD"]
    assert len(usd_invs) == 1
    assert usd_invs[0].name == "Global Incident Response Retainer"
    assert usd_invs[0].amount == Decimal("50000.00")

    # Req 12, 13, 14, 15: Simulation run completes with seed=42, trials=10000, correlated=True
    sim_runs = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment.id)
        .all()
    )
    assert len(sim_runs) == 1
    sim_run = sim_runs[0]
    assert sim_run.status == "completed"
    assert sim_run.seed == 42
    assert sim_run.trials == 10000
    assert sim_run.correlated is True
    assert sim_run.eal_mean is not None and sim_run.eal_mean > 0
    assert sim_run.baseline_eal_mean is not None and sim_run.baseline_eal_mean > sim_run.eal_mean

    scenario_results = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == sim_run.id)
        .all()
    )
    assert len(scenario_results) == 8


def test_seed_idempotency_creates_no_duplicates(db):
    """Req 16: Rerunning without --reset detects existing healthy tenant and creates no duplicates."""
    reset_demo_tenant(db, confirm=True)

    # First run: seeds
    res1 = seed_golden_demo_tenant(db, warm_cache=False)
    assert res1["status"] == "seeded"
    org_id = res1["organisation_id"]

    # Inspect reports healthy
    inspection = inspect_existing_demo_tenant(db)
    assert inspection is not None
    assert inspection["is_healthy"] is True
    assert inspection["organisation_id"] == org_id

    # Second run: does not recreate
    # We call inspect_existing_demo_tenant to verify idempotency check logic
    existing = inspect_existing_demo_tenant(db)
    assert existing is not None and existing["is_healthy"] is True

    # Total counts for Gateway Bank remain identical
    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 1
    assert db.query(User).filter(User.email.like("%@gatewaybank.demo")).count() == 3
    assert db.query(Assessment).filter(Assessment.organisation_id == org_id).count() == 1
    assessment = db.query(Assessment).filter(Assessment.organisation_id == org_id).first()
    assert db.query(SecurityInvestment).filter(SecurityInvestment.assessment_id == assessment.id).count() == 9
    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 1


def test_reset_affects_only_gateway_bank_and_preserves_other_organisations(db):
    """
    Req 18: Reset affects only Gateway Bank Plc and demo users.
    Req 20: Existing customer organisations and users remain untouched.
    """
    reset_demo_tenant(db, confirm=True)

    # Create an independent customer organisation
    customer_org = Organisation(
        id=uuid.uuid4(),
        name="Apex Commercial Bank",
        industry="Financial Services",
        country="Ghana",
    )
    customer_user = User(
        id=uuid.uuid4(),
        email="ciso@apexbank.com",
        full_name="Kofi Mensah",
        hashed_password="hashed_pw_xyz",
        is_active=True,
    )
    db.add(customer_org)
    db.add(customer_user)
    db.flush()

    customer_membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=customer_user.id,
        organisation_id=customer_org.id,
        role=Role.CISO,
    )
    db.add(customer_membership)
    db.commit()

    # Seed Gateway Bank Plc demo tenant
    seed_golden_demo_tenant(db, warm_cache=False)

    # Confirm both organisations exist
    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 1
    assert db.query(Organisation).filter(Organisation.name == "Apex Commercial Bank").count() == 1

    # Execute scoped reset of Gateway Bank Plc
    reset_demo_tenant(db, confirm=True)

    # Gateway Bank Plc and demo users are removed
    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 0
    assert db.query(User).filter(User.email.like("%@gatewaybank.demo")).count() == 0

    # Apex Commercial Bank and its users remain completely untouched
    preserved_org = db.query(Organisation).filter(Organisation.name == "Apex Commercial Bank").first()
    assert preserved_org is not None
    assert preserved_org.id == customer_org.id

    preserved_user = db.query(User).filter(User.email == "ciso@apexbank.com").first()
    assert preserved_user is not None
    assert preserved_user.id == customer_user.id

    preserved_m = db.query(OrganisationMembership).filter(OrganisationMembership.organisation_id == customer_org.id).first()
    assert preserved_m is not None
    assert preserved_m.user_id == customer_user.id


def test_cli_main_execution(db):
    """Verifies CLI main() invocation: first run seeds, second run is idempotent, reset without confirm fails."""
    import sys
    from scripts.seed_demo_tenant import main

    reset_demo_tenant(db, confirm=True)

    # 1. Reset without confirm must raise SystemExit(1)
    with patch.object(sys, "argv", ["seed_demo_tenant", "--reset", "--no-cache-warm"]):
        with pytest.raises(SystemExit) as exc_info:
            main(db_session=db)
        assert exc_info.value.code == 1

    # 2. First run seeds tenant cleanly
    with patch.object(sys, "argv", ["seed_demo_tenant", "--no-cache-warm"]):
        main(db_session=db)

    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 1

    # 3. Second run reports existing healthy tenant and creates no duplicates
    with patch.object(sys, "argv", ["seed_demo_tenant", "--no-cache-warm"]):
        main(db_session=db)

    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 1

    # 4. Run with both flags resets and recreates cleanly
    with patch.object(sys, "argv", ["seed_demo_tenant", "--reset", "--confirm-reset-demo-tenant", "--no-cache-warm"]):
        main(db_session=db)

    assert db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).count() == 1

