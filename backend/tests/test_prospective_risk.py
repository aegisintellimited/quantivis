"""
QUAN-62: Prospective Risk Orchestration Core Test Suite

Comprehensive unit and integration test suite verifying:
- Pure input validation (control codes, maturity levels, duplicates)
- Complete proposed maturity map construction & preservation of unchanged controls
- Future-state reconstruction from RMv1 baselines (zero double calibration)
- TEF, VULN, and PLM parameter attenuation
- Cascades and correlation preservation
- Review Gate enforcement (rejection of draft/calibrated assessments)
- Tenant isolation at application boundary
- Deterministic repeatability (ADR-020: seed=42, trials=10,000, correlated=True)
- In-memory LRU cache correctness
- Portfolio non-additivity (one unified simulation run)
- Negative delta preservation on control downgrades
- Transient analysis: zero database mutations or migrations

Executes strictly against aeg8_test with ADR-017 savepoint rollback isolation.
"""
from __future__ import annotations

import uuid
import numpy as np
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
)
from app.calibration_engine import calibrate_assessment
from app.database import engine
from app.investment_models import SecurityInvestment
from app.knowledge_models import Control, FairMappingRule, KnowledgeBaseVersion, RiskModel
from app.models import Organisation, OrganisationMembership, Role, User
from app.prospective_risk import (
    AssessmentNotApprovedError,
    AssessmentNotCalibratedError,
    AssessmentNotFoundError,
    DuplicateControlProposalError,
    InvalidMaturityLevelError,
    KnowledgeBaseVersionMismatchError,
    KnowledgeBaseVersionNotFoundError,
    TenantAccessDeniedError,
    UnknownControlCodeError,
    build_complete_proposed_maturity_map,
    build_prospective_scenarios,
    calculate_prospective_fractions,
    clear_prospective_cache,
    evaluate_prospective_risk,
    extract_distribution_metrics,
    get_prospective_cache_size,
    resolve_and_authorize_assessment,
    run_prospective_simulation,
    validate_proposed_controls,
)
from app.review_gate import submit_review
from app.schemas import ProposedControlMaturity
from app.security import hash_password
from app.simulation_engine import run_and_persist_simulation
from app.simulation_models import SimulationRun, SimulationScenarioResult
from quantivis_core.types import Scenario

REAL_KB_LABEL = "v1.0"


# =========================================================================
# Database Isolation Fixtures (ADR-017)
# =========================================================================

@pytest.fixture()
def db():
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


@pytest.fixture(autouse=True)
def reset_cache():
    """Ensure in-memory LRU cache is clean before and after every test."""
    clear_prospective_cache()
    yield
    clear_prospective_cache()


def _make_test_org_and_user(db: Session) -> tuple[Organisation, User]:
    org = Organisation(id=uuid.uuid4(), name=f"Test Bank {uuid.uuid4().hex[:6]}")
    user = User(
        id=uuid.uuid4(),
        email=f"tester-{uuid.uuid4().hex[:6]}@example.invalid",
        hashed_password=hash_password("irrelevant"),
        full_name="Risk Lead",
    )
    membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=user.id,
        organisation_id=org.id,
        role=Role.ADMINISTRATOR,
    )
    db.add_all([org, user, membership])
    db.commit()
    return org, user


def _setup_pipeline_assessment(
    db: Session,
    org: Organisation,
    user: User,
    control_responses: dict[str, str] | None = None,
    simulate: bool = True,
    status: str = "approved",
) -> tuple[Assessment, SimulationRun | None]:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )

    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="draft",
        created_by=user.id,
    )
    db.add(assessment)

    for rm in risk_models:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm.id))

    responses = control_responses or {
        "mfa": "advanced",
        "pam": "intermediate",
        "edr": "basic",
        "backups": "intermediate",
        "waf": "basic",
    }
    for code, maturity in responses.items():
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            control_code=code,
            maturity_level=maturity,
        ))

    db.commit()
    db.refresh(assessment)

    calibrate_assessment(db, assessment)

    if status in ("approved", "simulated"):
        submit_review(db, assessment, reviewer=user, status="approved", notes="Approved for testing")
    elif status == "calibrated":
        pass  # remains calibrated

    sim_run: SimulationRun | None = None
    if simulate and status in ("approved", "simulated"):
        sim_run = run_and_persist_simulation(db, assessment.id)

    return assessment, sim_run


# =========================================================================
# Slice 62.1: Unit Tests — Input Validation & State Construction
# =========================================================================

def test_validate_proposed_controls_success():
    valid_codes = {"mfa", "pam", "edr", "waf"}
    proposal = [
        ProposedControlMaturity(control_code="mfa", proposed_maturity_level="advanced"),
        ProposedControlMaturity(control_code="pam", proposed_maturity_level="basic"),
        ProposedControlMaturity(control_code="waf", proposed_maturity_level="not_implemented"),
    ]
    # Should complete without error
    validate_proposed_controls(proposal, valid_codes)


def test_validate_proposed_controls_unknown_code():
    valid_codes = {"mfa", "pam"}
    proposal = [
        ProposedControlMaturity(control_code="unknown_xyz", proposed_maturity_level="advanced"),
    ]
    with pytest.raises(UnknownControlCodeError, match="not recognized in the pinned Knowledge Base"):
        validate_proposed_controls(proposal, valid_codes)


def test_validate_proposed_controls_invalid_maturity():
    valid_codes = {"mfa", "pam"}
    proposal = [
        ProposedControlMaturity(control_code="mfa", proposed_maturity_level="expert"),
    ]
    with pytest.raises(InvalidMaturityLevelError, match="Invalid maturity level 'expert'"):
        validate_proposed_controls(proposal, valid_codes)


def test_validate_proposed_controls_duplicate_code():
    valid_codes = {"mfa", "pam"}
    proposal = [
        ProposedControlMaturity(control_code="mfa", proposed_maturity_level="basic"),
        ProposedControlMaturity(control_code="mfa", proposed_maturity_level="advanced"),
    ]
    with pytest.raises(DuplicateControlProposalError, match="Duplicate control code 'mfa'"):
        validate_proposed_controls(proposal, valid_codes)


def test_build_complete_proposed_maturity_map_overlays_and_preserves():
    current_map = {
        "mfa": "intermediate",
        "pam": "basic",
        "edr": "basic",
        "waf": "not_implemented",
    }
    proposal = [
        ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced"),
        ProposedControlMaturity(control_code="waf", proposed_maturity_level="intermediate"),
    ]
    full_map = build_complete_proposed_maturity_map(current_map, proposal)

    # Overlaid controls
    assert full_map["pam"] == "advanced"
    assert full_map["waf"] == "intermediate"
    # Unchanged controls preserved
    assert full_map["mfa"] == "intermediate"
    assert full_map["edr"] == "basic"
    # Full keys preserved
    assert set(full_map.keys()) == set(current_map.keys())


def test_calculate_prospective_fractions():
    class DummyRule:
        def __init__(self, target_parameter: str, adjustment_value: float):
            self.target_parameter = target_parameter
            self.adjustment_value = adjustment_value

    rule_lookup = {
        ("pam", "advanced"): DummyRule("vulnerability", 0.30),
        ("mfa", "advanced"): DummyRule("vulnerability", 0.20),
        ("sat", "intermediate"): DummyRule("tef", 0.75),
    }

    # Vulnerability compounding across applicable controls
    fractions = calculate_prospective_fractions(
        applicable_codes=["pam", "mfa", "sat"],
        proposed_maturity_map={"pam": "advanced", "mfa": "advanced", "sat": "intermediate"},
        rule_lookup=rule_lookup,
    )

    assert pytest.approx(fractions["vulnerability"], rel=1e-6) == 0.30 * 0.20
    assert pytest.approx(fractions["tef"], rel=1e-6) == 0.75
    assert "primary_loss_ml" not in fractions


def test_build_prospective_scenarios_rmv1_baseline_multiplication():
    class DummyRule:
        def __init__(self, target_parameter: str, adjustment_value: float):
            self.target_parameter = target_parameter
            self.adjustment_value = adjustment_value

    class DummyRiskModel:
        def __init__(self, code: str, seq: int):
            self.id = uuid.uuid4()
            self.code = code
            self.name = f"Scenario {code}"
            self.sequence_number = seq
            self.baseline_tef_min = 1.0
            self.baseline_tef_ml = 5.0
            self.baseline_tef_max = 10.0
            self.baseline_vulnerability = 0.80
            self.baseline_primary_loss_min = 100_000.0
            self.baseline_primary_loss_ml = 500_000.0
            self.baseline_primary_loss_max = 2_000_000.0
            self.baseline_fx_share = 0.40
            self.baseline_secondary_probability = 0.25
            self.baseline_secondary_loss_min = 50_000.0
            self.baseline_secondary_loss_ml = 100_000.0
            self.baseline_secondary_loss_max = 300_000.0
            self.baseline_confidence = "medium"

    rm1 = DummyRiskModel("SCN_01", 1)
    rm2 = DummyRiskModel("SCN_02", 2)

    rule_lookup = {
        ("pam", "advanced"): DummyRule("vulnerability", 0.50),
        ("backups", "advanced"): DummyRule("primary_loss_ml", 0.40),
    }

    app_codes_by_rm = {
        rm1.id: ["pam"],
        rm2.id: ["backups"],
    }

    proposed_map = {"pam": "advanced", "backups": "advanced"}

    scenarios = build_prospective_scenarios(
        risk_models=[rm2, rm1],  # Out of order to verify sequence_number sort
        app_codes_by_rm=app_codes_by_rm,
        proposed_maturity_map=proposed_map,
        rule_lookup=rule_lookup,
    )

    # Ordering contract preserved
    assert scenarios[0].code == "SCN_01"
    assert scenarios[1].code == "SCN_02"

    # RM1 has vulnerability scaled by 0.50 from RMv1 baseline 0.80
    assert pytest.approx(scenarios[0].vulnerability) == 0.80 * 0.50
    assert pytest.approx(scenarios[0].primary_loss_ml) == 500_000.0  # untouched

    # RM2 has primary loss scaled by 0.40 from RMv1 baseline
    assert pytest.approx(scenarios[1].vulnerability) == 0.80  # untouched
    assert pytest.approx(scenarios[1].primary_loss_ml) == 500_000.0 * 0.40
    assert pytest.approx(scenarios[1].primary_loss_min) == 100_000.0 * 0.40
    assert pytest.approx(scenarios[1].primary_loss_max) == 2_000_000.0 * 0.40


def test_anti_double_calibration_analytical_identity():
    """
    Mathematical verification of zero double calibration:
    Prospective parameter = Baseline * m_prop
    Prospective parameter != Baseline * m_curr * m_prop
    """
    baseline_vuln = 0.70
    m_curr = 0.50  # intermediate
    m_prop = 0.20  # advanced

    correct_prospective = baseline_vuln * m_prop
    double_calibrated = baseline_vuln * m_curr * m_prop

    assert pytest.approx(correct_prospective) == 0.14
    assert pytest.approx(double_calibrated) == 0.07
    assert correct_prospective != double_calibrated


# =========================================================================
# Slice 62.2 & 62.3: Integration Tests against aeg8_test (ADR-017)
# =========================================================================

def test_review_gate_draft_assessment_rejected(db: Session):
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, status="draft", simulate=False)
    # Force draft status
    assessment.status = "draft"
    db.commit()

    with pytest.raises(AssessmentNotApprovedError, match="is in 'draft' status"):
        evaluate_prospective_risk(
            db=db,
            assessment=assessment,
            proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        )


def test_review_gate_calibrated_assessment_rejected(db: Session):
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, status="calibrated", simulate=False)
    assessment.status = "calibrated"
    db.commit()

    with pytest.raises(AssessmentNotApprovedError, match="is in 'calibrated' status"):
        evaluate_prospective_risk(
            db=db,
            assessment=assessment,
            proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        )


def test_tenant_isolation_boundary(db: Session):
    """Application boundary enforces tenant isolation before invoking domain calculation."""
    org_a, user_a = _make_test_org_and_user(db)
    org_b, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org_a, user_a)

    with pytest.raises(TenantAccessDeniedError, match="does not belong to organisation"):
        resolve_and_authorize_assessment(
            db=db,
            assessment=assessment,
            organisation_id=org_b.id,
        )


def test_assessment_not_found(db: Session):
    """Application boundary verifies existence of assessment from UUID."""
    random_id = uuid.uuid4()
    with pytest.raises(AssessmentNotFoundError, match="not found"):
        resolve_and_authorize_assessment(
            db=db,
            assessment=random_id,
        )


def test_domain_boundary_enforces_authorized_assessment(db: Session):
    """
    Pure prospective risk domain calculation requires an already-authorized Assessment instance.
    Passing unverified UUIDs or non-Assessment objects raises TypeError.
    Tenant authorization cannot be delegated to or bypassed within the domain layer.
    """
    random_id = uuid.uuid4()
    with pytest.raises(TypeError, match="evaluate_prospective_risk requires an authorized Assessment instance"):
        evaluate_prospective_risk(
            db=db,
            assessment=random_id,  # type: ignore[arg-type]
            proposal=[],
        )


def test_uncalibrated_assessment_rejected(db: Session):
    org, user = _make_test_org_and_user(db)
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="approved",
        created_by=user.id,
    )
    db.add(assessment)
    db.commit()

    with pytest.raises(AssessmentNotCalibratedError, match="has no calibrated scenarios"):
        evaluate_prospective_risk(
            db=db,
            assessment=assessment,
            proposal=[],
        )


def test_pinned_kb_version_missing_raises(db: Session):
    org, _ = _make_test_org_and_user(db)

    # 1. Non-existent KB ID
    unpinned_assessment_random = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=uuid.uuid4(),
        status="approved",
    )
    with pytest.raises(KnowledgeBaseVersionNotFoundError, match="not found"):
        evaluate_prospective_risk(
            db=db,
            assessment=unpinned_assessment_random,
            proposal=[],
        )

    # 2. None KB ID
    unpinned_assessment_none = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=None,
        status="approved",
    )
    with pytest.raises(KnowledgeBaseVersionNotFoundError, match="not pinned to a KnowledgeBaseVersion"):
        evaluate_prospective_risk(
            db=db,
            assessment=unpinned_assessment_none,
            proposal=[],
        )


def test_valid_single_control_upgrade(db: Session):
    org, user = _make_test_org_and_user(db)
    assessment, sim_run = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"pam": "intermediate", "mfa": "basic"},
        simulate=True,
    )

    result = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
    )

    assert result.assessment_id == assessment.id
    assert result.knowledge_base_version_id == assessment.knowledge_base_version_id
    assert result.reporting_currency == "NGN"
    assert result.trials == 10000
    assert result.seed == 42
    assert result.correlated is True
    assert result.is_cached is False

    # PAM upgrade reduces risk -> delta_eal > 0
    assert result.delta_eal > 0
    assert result.prospective_future.eal_mean < result.current_residual.eal_mean
    assert len(result.scenarios) > 0
    assert len(result.proposed_controls_evaluated) == 1
    assert result.proposed_controls_evaluated[0].control_code == "pam"


def test_valid_multi_control_portfolio(db: Session):
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"pam": "basic", "waf": "basic", "mfa": "basic"},
        simulate=True,
    )

    proposal = [
        ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced"),
        ProposedControlMaturity(control_code="waf", proposed_maturity_level="advanced"),
    ]

    result = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=proposal,
        trials=1000,
    )

    assert result.delta_eal > 0
    assert len(result.proposed_controls_evaluated) == 2


def test_portfolio_non_additivity(db: Session):
    """
    Verifies that portfolio risk reduction does NOT equal the sum of individual deltas:
    ΔEAL(PAM + WAF) != ΔEAL(PAM) + ΔEAL(WAF)
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"pam": "basic", "waf": "basic", "mfa": "basic"},
        simulate=True,
    )

    # 1. Single control PAM
    res_pam = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        trials=1000,
    )

    # 2. Single control WAF
    res_waf = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="waf", proposed_maturity_level="advanced")],
        trials=1000,
    )

    # 3. Portfolio PAM + WAF
    res_portfolio = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[
            ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced"),
            ProposedControlMaturity(control_code="waf", proposed_maturity_level="advanced"),
        ],
        trials=1000,
    )

    additive_sum = res_pam.delta_eal + res_waf.delta_eal
    portfolio_delta = res_portfolio.delta_eal

    assert res_pam.delta_eal > 0
    assert res_waf.delta_eal > 0
    assert portfolio_delta > 0
    # Strict non-additivity assertion
    assert portfolio_delta != additive_sum


def test_proposed_downgrade_negative_delta_preserved(db: Session):
    """
    Downgrading a control increases financial risk.
    ΔEAL < 0 must be preserved without clamping to zero.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"mfa": "advanced", "pam": "advanced"},
        simulate=True,
    )

    # Downgrade MFA from advanced to basic
    result = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="mfa", proposed_maturity_level="basic")],
        trials=1000,
    )

    # Prospective risk increases -> delta_eal < 0
    assert result.delta_eal < 0
    assert result.prospective_future.eal_mean > result.current_residual.eal_mean
    # Negative delta preserved and not clamped
    assert result.delta_eal != 0.0


def test_no_op_proposal(db: Session):
    """
    A no-op proposal (empty list or proposing existing maturity) produces:
    Prospective == Current Residual; all deltas == 0.0.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"pam": "intermediate", "mfa": "advanced"},
        simulate=True,
    )

    # Empty proposal
    res_empty = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[],
        trials=1000,
    )

    assert res_empty.delta_eal == 0.0
    assert res_empty.delta_p95 == 0.0
    assert res_empty.delta_p99 == 0.0
    assert res_empty.prospective_future.eal_mean == res_empty.current_residual.eal_mean
    assert all(s.delta_mean == 0.0 for s in res_empty.scenarios)

    # Explicit same maturity
    res_same = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="intermediate")],
        trials=1000,
    )

    assert res_same.delta_eal == 0.0
    assert res_same.delta_p95 == 0.0
    assert res_same.delta_p99 == 0.0


def test_anti_double_calibration_no_op_scenarios_identical(db: Session):
    """
    Anti-Double-Calibration Invariant 1:
    Prospective scenarios constructed from RMv1 + current posture must be bit-for-bit
    identical to the assessment's CalibratedScenario rows.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"pam": "intermediate", "mfa": "advanced", "edr": "basic"},
        simulate=False,
    )

    calibrated_scenarios = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment.id)
        .order_by(CalibratedScenario.sequence_number)
        .all()
    )

    risk_models = [db.get(RiskModel, cs.risk_model_id) for cs in calibrated_scenarios]
    from app.calibration_engine import (
        _applicable_control_codes,
        _load_fair_mapping_rule_lookup,
        _resolve_control_maturity,
    )

    control_maturity = _resolve_control_maturity(db, assessment)
    current_map = {c: mat for c, (mat, _) in control_maturity.items()}
    app_codes_by_rm = {rm.id: _applicable_control_codes(db, rm.id) for rm in risk_models}
    rule_lookup = _load_fair_mapping_rule_lookup(db, assessment)

    prospective_scenarios = build_prospective_scenarios(
        risk_models=risk_models,
        app_codes_by_rm=app_codes_by_rm,
        proposed_maturity_map=current_map,
        rule_lookup=rule_lookup,
    )

    assert len(prospective_scenarios) == len(calibrated_scenarios)
    for p_scen, c_scen in zip(prospective_scenarios, calibrated_scenarios):
        assert p_scen.code == db.get(RiskModel, c_scen.risk_model_id).code
        assert p_scen.vulnerability == pytest.approx(float(c_scen.vulnerability), rel=1e-9)
        assert p_scen.tef_min == pytest.approx(float(c_scen.tef_min), rel=1e-9)
        assert p_scen.tef_ml == pytest.approx(float(c_scen.tef_ml), rel=1e-9)
        assert p_scen.tef_max == pytest.approx(float(c_scen.tef_max), rel=1e-9)
        assert p_scen.primary_loss_ml == pytest.approx(float(c_scen.primary_loss_ml), rel=1e-9)


def test_anti_double_calibration_downgrade_parameter_increases(db: Session):
    """
    Anti-Double-Calibration Invariant 3:
    Downgrading a control increases vulnerability.
    If delta-on-residual were mistakenly applied (m_curr * m_prop), vulnerability would decrease.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"mfa": "advanced"},
        simulate=False,
    )

    from app.calibration_engine import (
        _applicable_control_codes,
        _load_fair_mapping_rule_lookup,
        _resolve_control_maturity,
    )

    calibrated_scenarios = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment.id)
        .order_by(CalibratedScenario.sequence_number)
        .all()
    )
    risk_models = [db.get(RiskModel, cs.risk_model_id) for cs in calibrated_scenarios]
    control_maturity = _resolve_control_maturity(db, assessment)
    current_map = {c: mat for c, (mat, _) in control_maturity.items()}

    # Downgrade MFA to not_implemented
    proposed_map = dict(current_map)
    proposed_map["mfa"] = "not_implemented"

    app_codes_by_rm = {rm.id: _applicable_control_codes(db, rm.id) for rm in risk_models}
    rule_lookup = _load_fair_mapping_rule_lookup(db, assessment)

    prospective_scenarios = build_prospective_scenarios(
        risk_models=risk_models,
        app_codes_by_rm=app_codes_by_rm,
        proposed_maturity_map=proposed_map,
        rule_lookup=rule_lookup,
    )

    # For scenarios where MFA applies, prospective vulnerability must be HIGHER than calibrated
    for p_scen, c_scen in zip(prospective_scenarios, calibrated_scenarios):
        rm_id = c_scen.risk_model_id
        if "mfa" in app_codes_by_rm[rm_id]:
            assert p_scen.vulnerability > float(c_scen.vulnerability)


def test_deterministic_seed_42_repeatability(db: Session):
    """Sequential runs with identical parameters produce bit-for-bit identical results."""
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=True)

    proposal = [ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")]

    clear_prospective_cache()
    res_1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=proposal, trials=1000)

    clear_prospective_cache()
    res_2 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=proposal, trials=1000)

    assert res_1.prospective_future.eal_mean == res_2.prospective_future.eal_mean
    assert res_1.prospective_future.p95 == res_2.prospective_future.p95
    assert res_1.prospective_future.p99 == res_2.prospective_future.p99
    assert res_1.delta_eal == res_2.delta_eal


def test_lru_cache_hit(db: Session):
    """First evaluation computes and caches; second identical evaluation returns cached result."""
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=True)

    proposal = [ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")]

    clear_prospective_cache()
    assert get_prospective_cache_size() == 0

    res_1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=proposal, trials=500)
    assert res_1.is_cached is False
    assert get_prospective_cache_size() == 1

    res_2 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=proposal, trials=500)
    assert res_2.is_cached is True
    assert res_2.prospective_future.eal_mean == res_1.prospective_future.eal_mean


def test_lru_cache_true_recency_and_eviction_semantics(db: Session, monkeypatch):
    """
    Proves genuine Least-Recently-Used (LRU) semantics:
    1. Maximum size bound is strictly enforced.
    2. Cache hits update entry recency (moving accessed items to the most recent position).
    3. Eviction strictly discards the least-recently-used entry, NOT the oldest-inserted entry if refreshed.
    """
    import app.prospective_risk as pr

    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=True)

    # Set capacity to 3 to verify bounded eviction and recency deterministically
    monkeypatch.setattr(pr, "_CACHE_MAX_SIZE", 3)
    clear_prospective_cache()
    assert get_prospective_cache_size() == 0

    prop_a = [ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")]
    prop_b = [ProposedControlMaturity(control_code="edr", proposed_maturity_level="advanced")]
    prop_c = [ProposedControlMaturity(control_code="waf", proposed_maturity_level="advanced")]
    prop_d = [ProposedControlMaturity(control_code="mfa", proposed_maturity_level="basic")]

    # 1. Evaluate A, B, C -> Cache has [A, B, C]
    res_a1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_a, trials=500)
    assert res_a1.is_cached is False
    res_b1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_b, trials=500)
    assert res_b1.is_cached is False
    res_c1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_c, trials=500)
    assert res_c1.is_cached is False
    assert get_prospective_cache_size() == 3

    # 2. Access A again -> Cache hit on A; recency is updated to most-recent ([B, C, A])
    res_a2 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_a, trials=500)
    assert res_a2.is_cached is True

    # 3. Evaluate D -> Exceeds capacity 3.
    # In FIFO: A would be evicted because A was inserted first.
    # In genuine LRU: B is evicted because A was accessed recently, making B the least-recently used.
    res_d1 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_d, trials=500)
    assert res_d1.is_cached is False
    assert get_prospective_cache_size() == 3

    # 4. Verify A is STILL in cache (HIT)
    res_a3 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_a, trials=500)
    assert res_a3.is_cached is True, "Item A should still be cached because its recency was updated"

    # 5. Verify B was evicted (MISS, recomputes with is_cached=False)
    res_b2 = evaluate_prospective_risk(db=db, assessment=assessment, proposal=prop_b, trials=500)
    assert res_b2.is_cached is False, "Item B should have been evicted as the least-recently-used entry"

    # 6. Verify clear helper works
    clear_prospective_cache()
    assert get_prospective_cache_size() == 0


def test_transient_zero_database_persistence(db: Session):
    """Prospective evaluation leaves database entity counts strictly unchanged."""
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=True)

    c_assessments_before = db.query(Assessment).count()
    c_calibrated_before = db.query(CalibratedScenario).count()
    c_sim_runs_before = db.query(SimulationRun).count()
    c_sim_scen_before = db.query(SimulationScenarioResult).count()
    c_invest_before = db.query(SecurityInvestment).count()

    evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        trials=500,
    )

    assert db.query(Assessment).count() == c_assessments_before
    assert db.query(CalibratedScenario).count() == c_calibrated_before
    assert db.query(SimulationRun).count() == c_sim_runs_before
    assert db.query(SimulationScenarioResult).count() == c_sim_scen_before
    assert db.query(SecurityInvestment).count() == c_invest_before


def test_unsimulated_approved_assessment_fallback(db: Session):
    """
    An approved assessment that has not yet had POST /simulate run establishes its
    current residual baseline on the fly via run_simulation.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=False)

    # Verify no simulation run exists
    sim_count = db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count()
    assert sim_count == 0

    result = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        trials=500,
    )

    assert result.current_residual.eal_mean > 0
    assert result.delta_eal > 0
    # Still zero simulation runs persisted
    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0


def test_unimplemented_control_upgrade(db: Session):
    """
    Upgrades an unanswered control (defaulted to not_implemented) to intermediate.
    Valid upgrade that transitions adjustment multiplier from 1.0 to rule multiplier.
    """
    org, user = _make_test_org_and_user(db)
    # assessment with no response for incident_response_plan (defaulted to not_implemented)
    assessment, _ = _setup_pipeline_assessment(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=True,
    )

    result = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="incident_response_plan", proposed_maturity_level="intermediate")],
    )

    assert result.delta_eal > 0
    assert result.prospective_future.eal_mean < result.current_residual.eal_mean


def test_parameter_mapping_tef_vuln_plm(db: Session):
    """
    Explicitly tests that controls targeting TEF, Vulnerability, and Primary Loss
    attenuate their respective FAIR parameters from RMv1 baseline.
    """
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    rules = db.query(FairMappingRule).filter(FairMappingRule.knowledge_base_version_id == kb.id).all()
    rule_map = {(r.control_code, r.maturity_level): r for r in rules}

    # Verify KB has rules targeting each FAIR dimension
    target_params = {r.target_parameter for r in rules}
    assert "tef" in target_params
    assert "vulnerability" in target_params
    assert "primary_loss_ml" in target_params

    # Unit test fractions with real KB rules
    # 1. TEF targeting control: secure_email_gateway
    seg_rule = rule_map.get(("secure_email_gateway", "advanced"))
    assert seg_rule is not None
    assert seg_rule.target_parameter == "tef"
    frac_tef = calculate_prospective_fractions(
        applicable_codes=["secure_email_gateway"],
        proposed_maturity_map={"secure_email_gateway": "advanced"},
        rule_lookup=rule_map,
    )
    assert frac_tef["tef"] == float(seg_rule.adjustment_value)

    # 2. Vulnerability targeting control: pam
    pam_rule = rule_map.get(("pam", "advanced"))
    assert pam_rule is not None
    assert pam_rule.target_parameter == "vulnerability"
    frac_vuln = calculate_prospective_fractions(
        applicable_codes=["pam"],
        proposed_maturity_map={"pam": "advanced"},
        rule_lookup=rule_map,
    )
    assert frac_vuln["vulnerability"] == float(pam_rule.adjustment_value)

    # 3. Primary loss targeting control: offline_immutable_backups
    backups_rule = rule_map.get(("offline_immutable_backups", "advanced"))
    assert backups_rule is not None
    assert backups_rule.target_parameter == "primary_loss_ml"
    frac_plm = calculate_prospective_fractions(
        applicable_codes=["offline_immutable_backups"],
        proposed_maturity_map={"offline_immutable_backups": "advanced"},
        rule_lookup=rule_map,
    )
    assert frac_plm["primary_loss_ml"] == float(backups_rule.adjustment_value)


def test_cascades_and_correlations_preserved_in_simulation(db: Session, monkeypatch):
    """
    Verifies that the assessment's calibrated cascade rules and correlation matrix
    are passed directly to quantivis_core.run_simulation.
    """
    org, user = _make_test_org_and_user(db)
    assessment, _ = _setup_pipeline_assessment(db, org, user, simulate=False)

    captured_kwargs = {}

    import app.prospective_risk as pr
    original_run = pr.run_simulation

    def mock_run_simulation(*args, **kwargs):
        captured_kwargs.update(kwargs)
        return original_run(*args, **kwargs)

    monkeypatch.setattr(pr, "run_simulation", mock_run_simulation)

    evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=[ProposedControlMaturity(control_code="pam", proposed_maturity_level="advanced")],
        trials=100,
    )

    assert "cascade_rules" in captured_kwargs
    assert len(captured_kwargs["cascade_rules"]) > 0
    assert "correlation_matrix" in captured_kwargs
    assert captured_kwargs["correlation_matrix"] is not None
    assert isinstance(captured_kwargs["correlation_matrix"], np.ndarray)
