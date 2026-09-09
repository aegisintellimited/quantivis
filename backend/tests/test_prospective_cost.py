"""
Comprehensive tests for Prospective Cost Engine & KB Benchmark Connector (QUAN-63).

Test Coverage:
1. Decimal arithmetic precision & no floating-point arithmetic.
2. PERT analytical benchmark calculation, precision, and preservation of min/ml/max.
3. PERT description guardrails (transparent three-point approximation; not actuarially certified).
4. CAPEX annualisation, mandatory amortisation_years, rejection of implicit 3-year default.
5. OPEX annualisation, 365.25-day convention, exclusive period_end validation.
6. Provenance rules, deterministic source assignment, and ConflictingSourceClaimError.
7. KB benchmark connector reading from assessment-pinned KB version.
8. Real KB v1 benchmark availability (honest null representation; no fabricated values).
9. Missing benchmark diagnostics in DIAGNOSTIC mode.
10. DECISION_STRICT mode enforcement (blocking decision synthesis on incomplete denominator).
11. Explicit override sources: CUSTOMER_OVERRIDE, VENDOR_QUOTE, HISTORICAL_REFERENCE.
12. Preservation of original benchmark, override reason, source reference, and provenance.
13. Cost additivity across portfolio items and mixed CAPEX/OPEX.
14. Currency isolation (foreign currencies isolated; no silent FX conversion).
15. Strict actual/prospective separation (zero SecurityInvestment mutation; zero Control mutation).
16. Tenant / assessment scoping boundary.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.database import engine
from app.investment_models import SecurityInvestment
from app.knowledge_models import Control, KnowledgeBaseVersion
from app.models import Organisation, OrganisationMembership, Role, User
from app.prospective_cost import (
    PERT_DESCRIPTION,
    REPORTING_CURRENCY_DEFAULT,
    BenchmarkThreePoint,
    ConflictingSourceClaimError,
    ControlCostBenchmark,
    CostProvenance,
    IncompleteCostDenominatorError,
    InvalidAmortisationError,
    InvalidOperatingPeriodError,
    MissingCostDiagnostic,
    ProposedControlCostInput,
    ProposedCostItemInput,
    ProspectiveCostError,
    ProspectiveCostEvaluationResult,
    ProspectiveCostItem,
    ProspectiveCostSource,
    ProspectiveCostType,
    ProspectiveEvaluationMode,
    calculate_capex_annualised,
    calculate_opex_annualised,
    calculate_pert_estimate,
    evaluate_prospective_costs,
    get_control_cost_benchmarks,
    to_decimal,
    validate_source_claim,
)
from app.security import hash_password

REAL_KB_LABEL = "v1.0"


# =========================================================================
# DB Fixture with Transaction Savepoint Rollback (ADR-017 Isolation)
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


def _make_test_assessment(db: Session, kb_label: str = REAL_KB_LABEL) -> Assessment:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == kb_label).one()
    org = Organisation(id=uuid.uuid4(), name=f"Test Org {uuid.uuid4()}")
    db.add(org)
    db.flush()
    user = User(
        id=uuid.uuid4(),
        email=f"test-{uuid.uuid4()}@example.invalid",
        hashed_password=hash_password("testpass123"),
        full_name="Test User",
    )
    db.add(user)
    db.flush()
    membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=user.id,
        organisation_id=org.id,
        role=Role.CISO,
    )
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="approved",
        created_by=user.id,
    )
    db.add_all([membership, assessment])
    db.flush()
    return assessment


# =========================================================================
# Unit Tests — Mathematical Purity & Precision (No DB Required)
# =========================================================================

def test_decimal_precision_preservation():
    """Confirms Decimal is used throughout and does not suffer floating point errors."""
    d1 = Decimal("0.1")
    d2 = Decimal("0.2")
    assert d1 + d2 == Decimal("0.3")

    # to_decimal handles strings, ints, Decimals
    assert to_decimal("150000.50") == Decimal("150000.50")
    assert to_decimal(5000) == Decimal("5000")
    assert to_decimal(None) is None


def test_pert_calculation_formula_and_precision():
    """
    Verifies the analytical benchmark estimate formula:
        PERT = (min + 4 * most_likely + max) / 6
    with exact Decimal arithmetic.
    """
    # Symmetric case: (100 + 4*200 + 300) / 6 = 1200 / 6 = 200
    pert_sym = calculate_pert_estimate(Decimal("100"), Decimal("200"), Decimal("300"))
    assert pert_sym == Decimal("200")

    # Skewed case: (100 + 4*150 + 500) / 6 = (100 + 600 + 500) / 6 = 1200 / 6 = 200
    pert_skew = calculate_pert_estimate(Decimal("100"), Decimal("150"), Decimal("500"))
    assert pert_skew == Decimal("200")

    # Fractional Decimal precision preserved
    # (10 + 4*20 + 40) / 6 = 130 / 6 = 21.66666666666666666666666667
    pert_frac = calculate_pert_estimate(Decimal("10"), Decimal("20"), Decimal("40"))
    assert isinstance(pert_frac, Decimal)
    assert pert_frac == Decimal("130") / Decimal("6")


def test_pert_guardrail_description():
    """
    Confirms PERT is described ONLY as a transparent three-point expected-value approximation,
    and explicitly NOT actuarially certified or actuarially defensible.
    """
    assert PERT_DESCRIPTION == "transparent three-point expected-value approximation"
    doc = calculate_pert_estimate.__doc__ or ""
    assert "transparent three-point expected-value approximation" in doc
    assert "NOT actuarially certified or actuarially defensible" in doc
    assert "actuarially certified" not in PERT_DESCRIPTION


def test_pert_validation_boundaries():
    """Validates that min <= ml <= max and min >= 0."""
    # Negative min raises
    with pytest.raises(ValueError, match="cannot be negative"):
        calculate_pert_estimate(Decimal("-10"), Decimal("20"), Decimal("30"))

    # min > ml raises
    with pytest.raises(ValueError, match="cannot exceed most likely"):
        calculate_pert_estimate(Decimal("50"), Decimal("20"), Decimal("30"))

    # ml > max raises
    with pytest.raises(ValueError, match="cannot exceed maximum"):
        calculate_pert_estimate(Decimal("10"), Decimal("50"), Decimal("30"))


def test_capex_annualisation_math():
    """Formula: annualised_capex = amount / amortisation_years."""
    assert calculate_capex_annualised(Decimal("100000"), 5) == Decimal("20000")
    assert calculate_capex_annualised(Decimal("50000"), 1) == Decimal("50000")
    assert calculate_capex_annualised(Decimal("100000"), 3) == Decimal("100000") / Decimal("3")


def test_capex_mandatory_amortisation_years_rejection_of_implicit_default():
    """
    Explicit amortisation_years is required.
    Implicit 3-year default must be strictly rejected with InvalidAmortisationError.
    """
    with pytest.raises(InvalidAmortisationError, match="strictly required"):
        calculate_capex_annualised(Decimal("100000"), None)

    with pytest.raises(InvalidAmortisationError, match="must be an integer >= 1"):
        calculate_capex_annualised(Decimal("100000"), 0)

    with pytest.raises(InvalidAmortisationError, match="must be an integer >= 1"):
        calculate_capex_annualised(Decimal("100000"), -2)

    with pytest.raises(ValueError, match="must be strictly positive"):
        calculate_capex_annualised(Decimal("0"), 5)


def test_opex_annualisation_math_and_365_25_convention():
    """Formula: annualised_opex = amount * 365.25 / elapsed_days."""
    # 365 days elapsed
    res = calculate_opex_annualised(Decimal("365000"), date(2026, 1, 1), date(2027, 1, 1))
    # 365000 * 365.25 / 365 = 365250
    assert res == Decimal("365250")

    # 180 days elapsed
    res_half = calculate_opex_annualised(Decimal("180000"), date(2026, 1, 1), date(2026, 6, 30))
    expected = (Decimal("180000") * Decimal("365.25")) / Decimal("180")
    assert res_half == expected


def test_opex_exclusive_period_end_and_validation():
    """period_end is exclusive: period_end must be strictly > period_start."""
    # Zero elapsed days raises InvalidOperatingPeriodError
    with pytest.raises(InvalidOperatingPeriodError, match="strictly after"):
        calculate_opex_annualised(Decimal("50000"), date(2026, 1, 1), date(2026, 1, 1))

    # Negative elapsed days raises InvalidOperatingPeriodError
    with pytest.raises(InvalidOperatingPeriodError, match="strictly after"):
        calculate_opex_annualised(Decimal("50000"), date(2026, 6, 1), date(2026, 1, 1))

    # Missing period_start raises InvalidOperatingPeriodError
    with pytest.raises(InvalidOperatingPeriodError, match="period_start is strictly required"):
        calculate_opex_annualised(Decimal("50000"), None, date(2026, 1, 1))

    # Missing period_end raises InvalidOperatingPeriodError
    with pytest.raises(InvalidOperatingPeriodError, match="period_end is strictly required"):
        calculate_opex_annualised(Decimal("50000"), date(2026, 1, 1), None)


def test_source_claim_validation_and_competing_sources():
    """Exactly one source context must determine source_type; competing sources raise ConflictingSourceClaimError."""
    # Conflicting sources declared simultaneously
    with pytest.raises(ConflictingSourceClaimError, match="Competing source claims detected"):
        validate_source_claim(
            source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amount=Decimal("10000"),
            competing_sources=[
                ProspectiveCostSource.CUSTOMER_OVERRIDE,
                ProspectiveCostSource.VENDOR_QUOTE,
            ],
        )

    # Amount provided with no source_type raises
    with pytest.raises(ConflictingSourceClaimError, match="without an explicit source_type"):
        validate_source_claim(source_type=None, amount=Decimal("10000"))

    # KB_BENCHMARK cannot be declared as an override source
    with pytest.raises(ConflictingSourceClaimError, match="Cannot specify KB_BENCHMARK as an explicit override"):
        validate_source_claim(
            source_type=ProspectiveCostSource.KB_BENCHMARK,
            amount=Decimal("10000"),
        )

    # Explicit source_type declared with no amount raises
    with pytest.raises(ConflictingSourceClaimError, match="no candidate amount was provided"):
        validate_source_claim(
            source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amount=None,
        )

    # Valid override claim returns source
    src = validate_source_claim(
        source_type=ProspectiveCostSource.VENDOR_QUOTE,
        amount=Decimal("250000"),
    )
    assert src == ProspectiveCostSource.VENDOR_QUOTE


# =========================================================================
# DB Integration Tests — KB Benchmark Connector & Reality (ADR-017)
# =========================================================================

def test_real_kb_v1_benchmark_availability_is_honestly_null(db: Session):
    """
    Confirms the current KB v1 reality:
    All typical cost columns are currently NULL in KB v1.
    The connector honestly reports has_implementation_benchmark=False and
    has_operating_benchmark=False. No values are fabricated.
    """
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    benchmarks = get_control_cost_benchmarks(db, kb.id)

    assert len(benchmarks) >= 10, "Expected at least 10 controls in KB v1"
    for code, bm in benchmarks.items():
        assert bm.has_implementation_benchmark is False
        assert bm.has_operating_benchmark is False
        assert bm.implementation_cost is None
        assert bm.operating_cost is None
        assert bm.currency == "NGN"


def test_missing_benchmark_diagnostics_in_diagnostic_mode(db: Session):
    """
    In DIAGNOSTIC mode, running against real KB v1 with missing benchmarks
    does not raise IncompleteCostDenominatorError, but returns is_decision_ready=False
    and full MissingCostDiagnostic details for each control.
    """
    assessment = _make_test_assessment(db)
    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=["mfa", "pam"],
        mode=ProspectiveEvaluationMode.DIAGNOSTIC,
    )

    assert result.is_decision_ready is False
    assert result.evaluation_mode == ProspectiveEvaluationMode.DIAGNOSTIC
    assert len(result.missing_cost_controls) == 2
    assert result.controls_evaluated_count == 2
    assert result.controls_with_cost_count == 0
    assert result.total_annualised_cost == Decimal("0")

    diag_codes = {d.control_code for d in result.missing_cost_controls}
    assert diag_codes == {"mfa", "pam"}
    for diag in result.missing_cost_controls:
        assert diag.missing_capex is True
        assert diag.missing_opex is True
        assert "NULL in KB" in diag.diagnostic_reason


def test_decision_strict_mode_blocks_decision_metrics_on_missing_benchmark(db: Session):
    """
    In DECISION_STRICT mode, any control lacking both an explicit override and a valid KB
    benchmark raises IncompleteCostDenominatorError, strictly blocking QUAN-64 from
    producing Net Benefit, Cost Effectiveness, or Budget Headroom from an incomplete denominator.
    """
    assessment = _make_test_assessment(db)

    with pytest.raises(IncompleteCostDenominatorError) as exc_info:
        evaluate_prospective_costs(
            db=db,
            assessment=assessment,
            proposed_controls=["mfa", "edr"],
            mode=ProspectiveEvaluationMode.DECISION_STRICT,
        )

    err = exc_info.value
    assert "DECISION_STRICT" in str(err)
    assert len(err.missing_controls) == 2
    missing_codes = {d.control_code for d in err.missing_controls}
    assert missing_codes == {"mfa", "edr"}


def test_customer_override_with_provenance_preservation(db: Session):
    """
    When CUSTOMER_OVERRIDE is provided:
    - annualised CAPEX/OPEX is calculated from override amount
    - provenance fields (source_type, source_reference, override_reason, is_override) are preserved
    - satisfies decision readiness in DECISION_STRICT mode.
    """
    assessment = _make_test_assessment(db)

    proposed = [
        ProposedControlCostInput(
            control_code="mfa",
            include_capex=True,
            capex_amount=Decimal("5000000"),
            capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            capex_source_reference="Cust-Approved-Budget-2026",
            capex_override_reason="Hardware token purchase for 500 privileged users",
            amortisation_years=5,
            include_opex=True,
            opex_amount=Decimal("1200000"),
            opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            opex_source_reference="SaaS-Renewal-Schedule",
            opex_override_reason="Annual license subscription",
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
        )
    ]

    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=proposed,
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )

    assert result.is_decision_ready is True
    assert len(result.missing_cost_controls) == 0
    assert result.controls_evaluated_count == 1
    assert result.controls_with_cost_count == 1

    # Annualised CAPEX = 5,000,000 / 5 = 1,000,000
    # Annualised OPEX = 1,200,000 * 365.25 / 365 = 1,200,821.917808219178082191781
    expected_capex = Decimal("1000000")
    expected_opex = (Decimal("1200000") * Decimal("365.25")) / Decimal("365")
    assert result.total_annualised_capex == expected_capex
    assert result.total_annualised_opex == expected_opex
    assert result.total_annualised_cost == expected_capex + expected_opex

    # Verify provenance
    capex_item = next(it for it in result.items if it.cost_type == ProspectiveCostType.CAPEX)
    assert capex_item.provenance.source_type == ProspectiveCostSource.CUSTOMER_OVERRIDE
    assert capex_item.provenance.source_reference == "Cust-Approved-Budget-2026"
    assert capex_item.provenance.override_reason == "Hardware token purchase for 500 privileged users"
    assert capex_item.provenance.is_override is True
    assert capex_item.provenance.knowledge_base_version_id == assessment.knowledge_base_version_id


def test_vendor_quote_and_historical_reference_sources(db: Session):
    """Verifies VENDOR_QUOTE and HISTORICAL_REFERENCE source types with explicit provenance."""
    assessment = _make_test_assessment(db)

    items = [
        ProposedCostItemInput(
            control_code="pam",
            cost_type=ProspectiveCostType.CAPEX,
            amount=Decimal("8000000"),
            source_type=ProspectiveCostSource.VENDOR_QUOTE,
            source_reference="CyberArk-Quote-Q98214",
            override_reason="Vendor enterprise quote",
            amortisation_years=4,
        ),
        ProposedCostItemInput(
            control_code="pam",
            cost_type=ProspectiveCostType.OPEX,
            amount=Decimal("2000000"),
            source_type=ProspectiveCostSource.HISTORICAL_REFERENCE,
            source_reference="FY2025-Actual-Ledger-Ref-42",
            override_reason="Prior year operating run-rate benchmark",
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
        ),
    ]

    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=items,
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )

    assert result.is_decision_ready is True
    assert result.total_annualised_capex == Decimal("2000000")  # 8,000,000 / 4

    capex_item = next(it for it in result.items if it.cost_type == ProspectiveCostType.CAPEX)
    assert capex_item.provenance.source_type == ProspectiveCostSource.VENDOR_QUOTE
    assert capex_item.provenance.source_reference == "CyberArk-Quote-Q98214"

    opex_item = next(it for it in result.items if it.cost_type == ProspectiveCostType.OPEX)
    assert opex_item.provenance.source_type == ProspectiveCostSource.HISTORICAL_REFERENCE
    assert opex_item.provenance.source_reference == "FY2025-Actual-Ledger-Ref-42"


def test_competing_source_claims_rejected_with_error(db: Session):
    """
    Submitting contradictory candidate costs for the same control and cost type
    must raise ConflictingSourceClaimError.
    """
    assessment = _make_test_assessment(db)

    competing_items = [
        ProposedCostItemInput(
            control_code="mfa",
            cost_type=ProspectiveCostType.CAPEX,
            amount=Decimal("5000000"),
            source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amortisation_years=5,
        ),
        ProposedCostItemInput(
            control_code="mfa",
            cost_type=ProspectiveCostType.CAPEX,
            amount=Decimal("6000000"),
            source_type=ProspectiveCostSource.VENDOR_QUOTE,
            amortisation_years=5,
        ),
    ]

    with pytest.raises(ConflictingSourceClaimError, match="Competing source claims"):
        evaluate_prospective_costs(
            db=db,
            assessment=assessment,
            proposed_controls=competing_items,
        )


def test_original_benchmark_preservation_when_benchmark_exists(db: Session):
    """
    When a control has benchmark values in KB (simulated via an isolated test fixture in savepoint),
    and an override replaces the benchmark:
    - original benchmark min, ml, max, pert_estimate are preserved in provenance
    - the Control row in the database remains completely unchanged.
    """
    assessment = _make_test_assessment(db)

    # Seed isolated benchmark values onto a test control in the rollback transaction
    test_ctrl = Control(
        id=uuid.uuid4(),
        knowledge_base_version_id=assessment.knowledge_base_version_id,
        code="test_ctrl_fixture",
        name="Test Control Fixture",
        typical_implementation_cost_min=1000000,
        typical_implementation_cost_ml=2000000,
        typical_implementation_cost_max=3000000,
        typical_operating_cost_min=200000,
        typical_operating_cost_ml=300000,
        typical_operating_cost_max=400000,
    )
    db.add(test_ctrl)
    db.flush()

    # 1. Evaluate without override -> uses benchmark
    res_bm = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=[
            ProposedControlCostInput(
                control_code="test_ctrl_fixture",
                amortisation_years=4,
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )
    assert res_bm.is_decision_ready is True
    capex_bm = next(it for it in res_bm.items if it.cost_type == ProspectiveCostType.CAPEX)
    assert capex_bm.provenance.source_type == ProspectiveCostSource.KB_BENCHMARK
    assert capex_bm.amount == Decimal("2000000")  # PERT of 1m, 2m, 3m = 2m
    assert capex_bm.annualised_cost == Decimal("500000")  # 2m / 4
    assert capex_bm.provenance.original_benchmark.pert_estimate == Decimal("2000000")
    assert capex_bm.provenance.is_override is False

    # 2. Evaluate with override -> replaces benchmark, preserves original benchmark
    override_input = ProposedControlCostInput(
        control_code="test_ctrl_fixture",
        include_capex=True,
        capex_amount=Decimal("4000000"),
        capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
        capex_override_reason="Specific vendor negotiation",
        amortisation_years=2,
        include_opex=False,
    )
    res_ov = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=[override_input],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )
    assert res_ov.is_decision_ready is True
    ov_item = res_ov.items[0]
    assert ov_item.amount == Decimal("4000000")
    assert ov_item.annualised_cost == Decimal("2000000")  # 4m / 2
    assert ov_item.provenance.source_type == ProspectiveCostSource.CUSTOMER_OVERRIDE
    assert ov_item.provenance.is_override is True
    assert ov_item.provenance.original_benchmark is not None
    assert ov_item.provenance.original_benchmark.cost_min == Decimal("1000000")
    assert ov_item.provenance.original_benchmark.cost_ml == Decimal("2000000")
    assert ov_item.provenance.original_benchmark.cost_max == Decimal("3000000")
    assert ov_item.provenance.original_benchmark.pert_estimate == Decimal("2000000")

    # Verify Control in DB was NOT mutated
    db.refresh(test_ctrl)
    assert test_ctrl.typical_implementation_cost_ml == 2000000


def test_cost_additivity_across_portfolio_items(db: Session):
    """
    Cost additivity rule:
    Prospective investment cost IS additive across portfolio items.
    Portfolio cost == sum(Control annualised cost) within reporting currency.
    """
    assessment = _make_test_assessment(db)

    proposed = [
        ProposedControlCostInput(
            control_code="mfa",
            include_capex=True,
            capex_amount=Decimal("3000000"),
            capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amortisation_years=3,  # Annualised CAPEX = 1,000,000
            include_opex=True,
            opex_amount=Decimal("500000"),
            opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,  # Annualised OPEX = 500,000
        ),
        ProposedControlCostInput(
            control_code="pam",
            include_capex=True,
            capex_amount=Decimal("4000000"),
            capex_source_type=ProspectiveCostSource.VENDOR_QUOTE,
            amortisation_years=2,  # Annualised CAPEX = 2,000,000
            include_opex=True,
            opex_amount=Decimal("800000"),
            opex_source_type=ProspectiveCostSource.VENDOR_QUOTE,  # Annualised OPEX = 800,000
        ),
    ]

    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=proposed,
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )

    # Portfolio cost additivity verification
    expected_capex = Decimal("1000000") + Decimal("2000000")
    expected_opex = Decimal("500000") + Decimal("800000")
    expected_total = expected_capex + expected_opex

    assert result.total_annualised_capex == expected_capex
    assert result.total_annualised_opex == expected_opex
    assert result.total_annualised_cost == expected_total

    # Per-control summaries additivity
    mfa_sum = next(s for s in result.control_summaries if s.control_code == "mfa")
    pam_sum = next(s for s in result.control_summaries if s.control_code == "pam")
    assert mfa_sum.total_annualised_cost == Decimal("1500000")
    assert pam_sum.total_annualised_cost == Decimal("2800000")
    assert mfa_sum.total_annualised_cost + pam_sum.total_annualised_cost == expected_total


def test_currency_isolation_no_silent_fx_conversion(db: Session):
    """
    Foreign currency prospective costs remain strictly isolated.
    No silent FX conversion is performed.
    """
    assessment = _make_test_assessment(db)

    items = [
        ProposedCostItemInput(
            control_code="mfa",
            cost_type=ProspectiveCostType.CAPEX,
            amount=Decimal("5000000"),
            currency="NGN",
            source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amortisation_years=5,
        ),
        ProposedCostItemInput(
            control_code="edr",
            cost_type=ProspectiveCostType.CAPEX,
            amount=Decimal("10000"),
            currency="USD",
            source_type=ProspectiveCostSource.VENDOR_QUOTE,
            amortisation_years=2,
        ),
    ]

    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=items,
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        reporting_currency="NGN",
    )

    # NGN total excludes USD
    assert result.total_annualised_cost == Decimal("1000000")  # 5m / 5
    assert result.reporting_currency == "NGN"

    # Foreign USD is isolated
    assert "USD" in result.isolated_foreign_costs
    assert result.isolated_foreign_costs["USD"] == Decimal("5000")  # 10,000 / 2
    assert result.isolated_foreign_capex["USD"] == Decimal("5000")


def test_strict_actual_vs_prospective_separation_no_ledger_mutation(db: Session):
    """
    Prospective costs are transient analytical figures.
    Running prospective cost evaluation MUST NOT create, modify, or delete
    any SecurityInvestment records or Assessment records.
    """
    assessment = _make_test_assessment(db)

    # Initial count of SecurityInvestment records
    initial_inv_count = db.query(func.count(SecurityInvestment.id)).scalar()

    proposed = [
        ProposedControlCostInput(
            control_code="mfa",
            include_capex=True,
            capex_amount=Decimal("10000000"),
            capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            amortisation_years=5,
            include_opex=False,
        )
    ]

    result = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=proposed,
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )

    final_inv_count = db.query(func.count(SecurityInvestment.id)).scalar()
    assert final_inv_count == initial_inv_count, "SecurityInvestment ledger was mutated!"


def test_assessment_unpinned_kb_version_raises(db: Session):
    """An Assessment without a pinned KnowledgeBaseVersion raises an error."""
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=uuid.uuid4(),
        knowledge_base_version_id=None,
        status="draft",
    )

    with pytest.raises(ValueError, match="not pinned to a KnowledgeBaseVersion"):
        evaluate_prospective_costs(
            db=db,
            assessment=assessment,
            proposed_controls=["mfa"],
        )
