"""
Assessment endpoints (QUAN-37 calibration, QUAN-14 review-submission
backend slice, QUAN-39 calibration detail read).

Narrow scope: the calibration endpoint, the minimal GET needed to
verify its effect via the API without full Assessment CRUD (which
doesn't exist yet), review-decision submission, and the calibration
detail read. Not in scope: any Review Gate UI.

Authorization: organisation-membership (_load_assessment_for_user) is
the base layer for every endpoint here. QUAN-38 adds a second, explicit
role layer on top of it for calibrate/reviews/simulate/simulations/
calibration/controls/control-responses -- create_assessment and the
bare read_assessment stay membership-only, unchanged. Mutating/operator
endpoints (calibrate, reviews, simulate, control-responses) require
RISK_ANALYST, CISO, or ADMINISTRATOR -- EXECUTIVE is a read/consumer
role, not a pipeline operator. Read endpoints (calibration,
simulations/latest) allow all four roles, including EXECUTIVE, per
ADR-006's own framing: hiding FAIR/simulation detail from an Executive
view is a UI progressive-disclosure decision, not an API-layer gate.
The controls GET is deliberately NOT in that same "open to Executive"
group (QUAN-12): unlike calibration/simulation results, it exposes a
blank input form to be answered, not a computed result to be
consumed -- same operator tier as its own PUT. Approving/rejecting a
review explicitly allows RISK_ANALYST as well as CISO -- ADR-006 names
both as legitimate reviewers ("the one place a Risk Analyst or CISO
catches a bad calibration"); this is a deliberate governance decision,
not an oversight, and must not be silently narrowed to CISO-only.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentRiskModelSelection,
    CalibrationReview,
)
from app.calibration_engine import (
    AssessmentNotDraftError,
    CalibrationError,
    calibrate_assessment,
)
from app.calibration_reader import (
    AssessmentCalibrationOut,
    CalibrationReadError,
    NoCalibrationExistsError,
    get_assessment_calibration,
)
from app.database import get_db
from app.deps import get_current_user
from app.export import (
    ExportAssemblyError,
    build_executive_export_csv,
    build_executive_export_json,
)
from app.investments import (
    InvalidControlCodeError,
    InvalidInvestmentDataError,
    InvestmentNotFoundError,
    create_investment,
    delete_investment,
    get_investment,
    list_investments,
    update_investment,
)
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, Role, User
from app.questionnaire import (
    AssessmentNotDraftError as QuestionnaireNotDraftError,
    ControlOut,
    DuplicateControlCodeError,
    UnknownControlCodeError,
    list_assessment_controls,
    submit_control_responses,
)
from app.review_gate import AssessmentNotReadyForReviewError, submit_review
from app.control_contribution import compute_control_contribution
from app.programme_value import compute_programme_value
from app.schemas import (
    AssessmentControlContributionOut,
    AssessmentCreateIn,
    AssessmentDetailOut,
    AssessmentOut,
    AssessmentSummaryOut,
    AssessmentUpdateIn,
    ControlResponsesIn,
    ProgrammeValueOut,
    ReviewDecisionIn,
    SecurityInvestmentCreateIn,
    SecurityInvestmentOut,
    SecurityInvestmentUpdateIn,
)
from app.simulation_engine import (
    AssessmentNotApprovedError,
    SimulationEngineError,
    run_and_persist_simulation,
)
from app.simulation_reader import (
    NoSimulationRunExistsError,
    SimulationRunOut,
    build_simulation_run_out,
    get_latest_simulation_run,
)
from app.investment_analysis import (
    InvestmentAnalysisIn,
    InvestmentAnalysisOut,
    evaluate_investment_analysis,
)
from app.config import settings
from app.core.rate_limiter import (
    RateLimiterProvider,
    enforce_rate_limit,
    get_rate_limiter_provider,
)
from app.core.simulation_lock import (
    SimulationLockProvider,
    acquire_simulation_lock_or_409,
    get_simulation_lock_provider,
)
from app.prospective_cost import (
    ConflictingSourceClaimError,
    IncompleteCostDenominatorError,
    InvalidAmortisationError,
    InvalidOperatingPeriodError,
)
from app.prospective_risk import (
    AssessmentNotApprovedError as ProspectiveRiskNotApprovedError,
    AssessmentNotCalibratedError,
    DuplicateControlProposalError,
    InvalidMaturityLevelError,
    UnknownControlCodeError as ProspectiveUnknownControlCodeError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assessments", tags=["assessments"])
router_v1 = APIRouter(prefix="/api/v1/assessments", tags=["programme-value"])


def _load_assessment_for_user(assessment_id: uuid.UUID, user: User, db: Session) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if not any(m.organisation_id == assessment.organisation_id for m in user.memberships):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this assessment's organisation.")
    return assessment


def _require_role(user: User, organisation_id: uuid.UUID, *allowed_roles: Role) -> None:
    """QUAN-38: a second, explicit authorization layer on top of
    _load_assessment_for_user's membership check -- called immediately
    after it, not instead of it. Role is scoped per-organisation
    (OrganisationMembership.role), so this re-resolves the caller's
    membership for organisation_id specifically, not just any
    membership. Generic 403 message, same declarative style as every
    other HTTPException in this router -- never lists allowed_roles or
    the caller's own role, so a 403 response can't be used to enumerate
    what role would have succeeded."""
    membership = next((m for m in user.memberships if m.organisation_id == organisation_id), None)
    if membership is None or membership.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to perform this action.")


@router.post("", response_model=AssessmentOut, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-40: the minimal bare-assessment creation endpoint. No
    risk-model selection input -- AssessmentRiskModelSelection's own
    docstring already states the MVP always selects every applicable
    risk model, so this just implements that, rather than reopening it."""
    organisation = db.get(Organisation, payload.organisation_id)
    if organisation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")
    if not any(m.organisation_id == organisation.id for m in user.memberships):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this organisation.")

    kb_version = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.is_current.is_(True)).first()
    if kb_version is None:
        logger.error("No current Knowledge Base version found (is_current=True) while creating an assessment.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No current Knowledge Base version is configured.",
        )

    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb_version.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    if not risk_models:
        logger.error("Knowledge Base version %s has no risk models while creating an assessment.", kb_version.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The current Knowledge Base version has no risk models configured.",
        )

    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=organisation.id,
        knowledge_base_version_id=kb_version.id,
        status="draft",
        created_by=user.id,
    )
    db.add(assessment)
    for risk_model in risk_models:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=risk_model.id))
    db.commit()
    db.refresh(assessment)
    return assessment


@router.get("", response_model=list[AssessmentSummaryOut])
def list_assessments(
    organisation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-48: the assessment list for one organisation -- the
    reachability gap the investigation found (no UI anywhere could
    even discover an assessment's id). organisation_id is an explicit,
    required query param validated against the caller's own
    memberships -- never implicitly inferred from "first membership",
    same discipline as create_assessment's own explicit organisation_id
    input. Informational, not an operator action -- open to all four
    roles, same tier as GET /calibration and GET /simulations/latest."""
    if not any(m.organisation_id == organisation_id for m in user.memberships):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this organisation.")

    return (
        db.query(Assessment)
        .filter(Assessment.organisation_id == organisation_id)
        .order_by(Assessment.created_at.desc())
        .all()
    )


GROUP_B_OPERATIONAL_SCALE_FIELDS = {
    "annual_revenue",
    "avg_revenue_per_day",
    "max_tolerable_outage_hours",
    "employees",
    "customer_count",
}


def _build_assessment_detail_out(assessment: Assessment, db: Session) -> AssessmentDetailOut:
    latest_review = (
        db.query(CalibrationReview)
        .filter(CalibrationReview.assessment_id == assessment.id)
        .order_by(CalibrationReview.reviewed_at.desc())
        .first()
    )
    reviewed_by_name = None
    reviewed_at = None
    if latest_review:
        reviewer = db.get(User, latest_review.reviewed_by)
        reviewed_by_name = reviewer.full_name or reviewer.email if reviewer else None
        reviewed_at = latest_review.reviewed_at

    org = db.get(Organisation, assessment.organisation_id) if assessment.organisation_id else None
    organisation_name = org.name if org else None

    return AssessmentDetailOut(
        id=assessment.id,
        organisation_id=assessment.organisation_id,
        organisation_name=organisation_name,
        knowledge_base_version_id=assessment.knowledge_base_version_id,
        status=assessment.status,
        industry=assessment.industry,
        country=assessment.country,
        business_units=assessment.business_units,
        cloud_providers=assessment.cloud_providers,
        critical_applications=assessment.critical_applications,
        critical_third_parties=assessment.critical_third_parties,
        regulatory_frameworks=assessment.regulatory_frameworks,
        annual_revenue=assessment.annual_revenue,
        employees=assessment.employees,
        customer_count=assessment.customer_count,
        avg_revenue_per_day=assessment.avg_revenue_per_day,
        max_tolerable_outage_hours=assessment.max_tolerable_outage_hours,
        annual_cyber_budget=assessment.annual_cyber_budget,
        created_at=assessment.created_at,
        updated_at=assessment.updated_at,
        reviewed_by_name=reviewed_by_name,
        reviewed_at=reviewed_at,
    )


@router.get("/{assessment_id}")
def read_assessment(
    assessment_id: uuid.UUID,
    detail: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssessmentDetailOut | AssessmentOut:
    assessment = _load_assessment_for_user(assessment_id, user, db)
    if detail:
        return _build_assessment_detail_out(assessment, db)
    return AssessmentOut.model_validate(assessment)


@router.patch("/{assessment_id}", response_model=AssessmentDetailOut)
@router_v1.patch("/{assessment_id}", response_model=AssessmentDetailOut)
def patch_assessment(
    assessment_id: uuid.UUID,
    payload: AssessmentUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    QUAN-67.2: Assessment Profile & Cyber Budget update endpoint.
    - Authenticated and tenant-scoped.
    - RBAC: ADMINISTRATOR, CISO, RISK_ANALYST permitted; EXECUTIVE rejected (403).
    - True partial-update semantics (exclude_unset=True).
    - Post-approval governance: Group B operational scale fields are locked after approval (409).
    - Annual cyber budget (Group A) and informational metadata (Group C) remain editable.
    - Does NOT expose internal review notes.
    """
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.ADMINISTRATOR, Role.CISO, Role.RISK_ANALYST)

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        return _build_assessment_detail_out(assessment, db)

    # Post-approval governance: Group B operational scale is locked on approved assessments
    if assessment.status == "approved":
        attempted_group_b = set(update_data.keys()) & GROUP_B_OPERATIONAL_SCALE_FIELDS
        if attempted_group_b:
            fields_str = ", ".join(sorted(attempted_group_b))
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot modify operational scale assumptions ({fields_str}) on an approved assessment. Operational scale fields are locked after approval.",
            )

    for field_name, value in update_data.items():
        setattr(assessment, field_name, value)

    db.commit()
    db.refresh(assessment)

    return _build_assessment_detail_out(assessment, db)


@router.get("/{assessment_id}/controls", response_model=list[ControlOut])
def read_assessment_controls(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-12: the real 10 Control rows for this assessment's pinned
    knowledge base version, each with its currently-answered maturity
    level (if any) so the questionnaire can pre-fill on load."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.ADMINISTRATOR)

    return list_assessment_controls(db, assessment)


@router.put("/{assessment_id}/control-responses", response_model=list[ControlOut])
def write_assessment_control_responses(
    assessment_id: uuid.UUID,
    payload: ControlResponsesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-12: submits (a subset of) the questionnaire's answers.
    Per-control upsert -- only the control_codes in this request are
    touched; a prior answer for a control not included here is left
    untouched, supporting partial/incremental submission. Only
    permitted while the assessment is draft, mirroring
    calibration_engine.py's own recalibration precondition."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.ADMINISTRATOR)

    try:
        return submit_control_responses(db, assessment, payload)
    except QuestionnaireNotDraftError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (DuplicateControlCodeError, UnknownControlCodeError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/{assessment_id}/calibrate", response_model=AssessmentOut)
def calibrate(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.ADMINISTRATOR)

    try:
        calibrate_assessment(db, assessment)
    except AssessmentNotDraftError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CalibrationError as exc:
        # MissingBaselineError, InvalidMaturityLevelError, and any other
        # CalibrationError all reflect a Knowledge Base / stored-data
        # problem, not something this request or its caller caused or can
        # fix by retrying -- full detail logged server-side only, generic
        # message returned to the client so no internal exception text
        # (table/column names, ids) reaches the API surface.
        logger.exception("Calibration failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Calibration failed due to a Knowledge Base configuration issue.",
        ) from exc

    return assessment


@router.post("/{assessment_id}/reviews", response_model=AssessmentOut)
def submit_assessment_review(
    assessment_id: uuid.UUID,
    payload: ReviewDecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.ADMINISTRATOR)

    try:
        submit_review(db, assessment, reviewer=user, status=payload.status, notes=payload.notes)
    except AssessmentNotReadyForReviewError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return assessment


@router.post("/{assessment_id}/simulate", response_model=SimulationRunOut)
def simulate(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    lock_provider: SimulationLockProvider = Depends(get_simulation_lock_provider),
    rate_limiter: RateLimiterProvider = Depends(get_rate_limiter_provider),
):
    """QUAN-15 Phase 3: the literal enforcement point for ADR-006's
    Review Gate guarantee -- an assessment reaches quantivis_core only
    from here, and only once AssessmentNotApprovedError confirms
    assessment.status == "approved". No request body: trials/seed are
    fixed (QUAN-15 decision 5), nothing to configure this phase.
    Re-running appends a new, independent SimulationRun row (Phase 2's
    proven append-only behavior) rather than replacing the prior one.
    QUAN-70: protected by atomic dual-dimension rate limiting (5/15)
    and 60s monotonic ownership-safe simulation lock."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.ADMINISTRATOR)

    # 1. Enforce atomic dual-dimension rate limit (User 5/min, Org 15/min)
    enforce_rate_limit(
        limiter=rate_limiter,
        keys=[
            f"rl:user:{user.id}:sim",
            f"rl:org:{assessment.organisation_id}:sim",
        ],
        limits=[
            settings.rate_limit_persistent_user,
            settings.rate_limit_persistent_org,
        ],
        window=settings.rate_limit_window_seconds,
        endpoint_label=f"simulate:{assessment.id}",
    )

    # 2. Acquire exclusive assessment simulation lock (60s TTL)
    lock_token = acquire_simulation_lock_or_409(lock_provider, assessment.id)

    try:
        simulation_run = run_and_persist_simulation(db, assessment.id)
    except AssessmentNotApprovedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except SimulationEngineError as exc:
        logger.exception("Simulation failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Simulation failed due to an unexpected error.",
        ) from exc
    finally:
        if lock_token is not None:
            lock_provider.release_lock(assessment.id, lock_token)

    return build_simulation_run_out(db, simulation_run)


@router.get("/{assessment_id}/simulations/latest", response_model=SimulationRunOut)
def read_latest_simulation(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)

    try:
        return get_latest_simulation_run(db, assessment)
    except NoSimulationRunExistsError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{assessment_id}/calibration", response_model=AssessmentCalibrationOut)
def read_assessment_calibration(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)

    try:
        return get_assessment_calibration(db, assessment)
    except NoCalibrationExistsError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CalibrationReadError as exc:
        # InconsistentCalibrationStateError and any other CalibrationReadError
        # reflect a data-integrity problem, not something this request or its
        # caller caused or can fix by retrying -- full detail logged
        # server-side only, generic message to the client, same pattern as
        # the calibrate endpoint's own CalibrationError handling.
        logger.exception("Calibration read failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Calibration data is inconsistent for this assessment.",
        ) from exc


# --- Security Investments (QUAN-54) ---

@router.get("/{assessment_id}/investments", response_model=list[SecurityInvestmentOut])
def read_assessment_investments(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-54: lists all security investments for an assessment.
    Open to all assessment-authorised roles (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR)."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)
    return list_investments(db, assessment)


@router.get("/{assessment_id}/investments/{investment_id}", response_model=SecurityInvestmentOut)
def read_assessment_investment(
    assessment_id: uuid.UUID,
    investment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-54: retrieves a single security investment, strictly scoped to assessment_id.
    Open to all assessment-authorised roles."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)
    try:
        return get_investment(db, assessment, investment_id)
    except InvestmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{assessment_id}/investments",
    response_model=SecurityInvestmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_assessment_investment(
    assessment_id: uuid.UUID,
    payload: SecurityInvestmentCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-54: creates a new security investment line item.
    Restricted to CISO and ADMINISTRATOR."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.CISO, Role.ADMINISTRATOR)
    try:
        return create_investment(db, assessment, user, payload)
    except InvalidControlCodeError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.put("/{assessment_id}/investments/{investment_id}", response_model=SecurityInvestmentOut)
def update_assessment_investment(
    assessment_id: uuid.UUID,
    investment_id: uuid.UUID,
    payload: SecurityInvestmentUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-54: updates an existing security investment line item.
    Restricted to CISO and ADMINISTRATOR."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.CISO, Role.ADMINISTRATOR)
    try:
        return update_investment(db, assessment, investment_id, payload)
    except InvestmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (InvalidControlCodeError, InvalidInvestmentDataError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.delete("/{assessment_id}/investments/{investment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assessment_investment(
    assessment_id: uuid.UUID,
    investment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-54: deletes a security investment line item.
    Restricted to CISO and ADMINISTRATOR."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.CISO, Role.ADMINISTRATOR)
    try:
        delete_investment(db, assessment, investment_id)
    except InvestmentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Programme Value (QUAN-55) ---

@router.get("/{assessment_id}/programme-value", response_model=ProgrammeValueOut)
def read_assessment_programme_value(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-55: dynamic read-time synthesis of authoritative simulation metrics
    and organisation-recorded security investments into an executive Programme Value comparison.
    Open to all assessment-authorised roles (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR)."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)
    return compute_programme_value(db, assessment)


@router_v1.get("/{assessment_id}/programme-value", response_model=ProgrammeValueOut)
def read_assessment_programme_value_v1(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-55 v1 route alias matching ADR-018 specification."""
    return read_assessment_programme_value(assessment_id=assessment_id, user=user, db=db)


@router.get("/{assessment_id}/control-contribution", response_model=AssessmentControlContributionOut)
def read_assessment_control_contribution(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-56: dynamic read-time synthesis of Leave-One-Out (LOO) marginal control attribution
    and relative contribution shares against the authoritative simulation run (ADR-019).
    Open to all assessment-authorised roles (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR)."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)
    return compute_control_contribution(db, assessment)


@router_v1.get("/{assessment_id}/control-contribution", response_model=AssessmentControlContributionOut)
def read_assessment_control_contribution_v1(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-56 v1 route alias matching ADR-019 specification."""
    return read_assessment_control_contribution(assessment_id=assessment_id, user=user, db=db)


# --- Investment Analysis Decision Synthesis & Budget Headroom (QUAN-64) ---

@router.post("/{assessment_id}/investment-analysis", response_model=InvestmentAnalysisOut)
def evaluate_assessment_investment_analysis(
    assessment_id: uuid.UUID,
    payload: InvestmentAnalysisIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    rate_limiter: RateLimiterProvider = Depends(get_rate_limiter_provider),
):
    """QUAN-64: synthesizes prospective risk reduction (QUAN-62) and prospective
    candidate costs (QUAN-63) with actual budget headroom into an executive decision artifact.
    Open to all assessment-authorised roles (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR).
    QUAN-70: protected by independent What-If rate limiting (30/60); does NOT acquire
    persistent simulation lock."""
    assessment = _load_assessment_for_user(assessment_id, user, db)
    _require_role(user, assessment.organisation_id, Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR)

    # Enforce atomic dual-dimension rate limit for What-If (User 30/min, Org 60/min)
    # What-If remains transient and independent; does not acquire persistent simulation lock.
    enforce_rate_limit(
        limiter=rate_limiter,
        keys=[
            f"rl:user:{user.id}:whatif",
            f"rl:org:{assessment.organisation_id}:whatif",
        ],
        limits=[
            settings.rate_limit_whatif_user,
            settings.rate_limit_whatif_org,
        ],
        window=settings.rate_limit_window_seconds,
        endpoint_label=f"investment_analysis:{assessment.id}",
    )

    if assessment.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Assessment {assessment.id} has unapproved status '{assessment.status}'. Prospective investment analysis requires an approved assessment.",
        )

    try:
        return evaluate_investment_analysis(db, assessment, payload)
    except IncompleteCostDenominatorError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": str(exc),
                "error_type": "IncompleteCostDenominatorError",
                "missing_controls": [d.model_dump() for d in exc.missing_controls],
            },
        ) from exc
    except (
        ProspectiveRiskNotApprovedError,
        AssessmentNotCalibratedError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (
        DuplicateControlProposalError,
        InvalidMaturityLevelError,
        ProspectiveUnknownControlCodeError,
        ConflictingSourceClaimError,
        InvalidAmortisationError,
        InvalidOperatingPeriodError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router_v1.post("/{assessment_id}/investment-analysis", response_model=InvestmentAnalysisOut)
def evaluate_assessment_investment_analysis_v1(
    assessment_id: uuid.UUID,
    payload: InvestmentAnalysisIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    rate_limiter: RateLimiterProvider = Depends(get_rate_limiter_provider),
):
    """QUAN-64 v1 route alias matching canonical specification."""
    return evaluate_assessment_investment_analysis(
        assessment_id=assessment_id,
        payload=payload,
        user=user,
        db=db,
        rate_limiter=rate_limiter,
    )


@router.get("/{assessment_id}/export")
@router_v1.get("/{assessment_id}/export")
def export_assessment(
    assessment_id: uuid.UUID,
    format: str = "json",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    QUAN-68.1 Authoritative Executive Export.
    Assembles authoritative assessment risk, financial, and attribution metrics
    into either structured JSON or RFC 4180-compliant CSV.
    """
    assessment = _load_assessment_for_user(assessment_id, user, db)
    fmt = format.lower().strip()
    try:
        if fmt == "json":
            data = build_executive_export_json(assessment, db)
            return data
        elif fmt == "csv":
            csv_content = build_executive_export_csv(assessment, db)
            return Response(
                content=csv_content,
                media_type="text/csv",
                headers={
                    "Content-Disposition": f'attachment; filename="assessment-{assessment.id}-export.csv"'
                },
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported export format '{format}'. Supported formats: 'json', 'csv'.",
            )
    except ExportAssemblyError as exc:
        logger.exception("Executive export assembly failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate executive export due to an analytical calculation error.",
        ) from exc



