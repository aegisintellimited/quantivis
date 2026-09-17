import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models import Role


# --- Auth ---

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None
    organisation_name: str = Field(min_length=1)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Organisations ---

class OrganisationOut(BaseModel):
    id: uuid.UUID
    name: str
    industry: str | None
    country: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipOut(BaseModel):
    organisation: OrganisationOut
    role: Role

    model_config = {"from_attributes": True}


class MeOut(BaseModel):
    user: UserOut
    memberships: list[MembershipOut]


# --- Organisation invitations (QUAN-45) ---

class InvitationCreateIn(BaseModel):
    email: EmailStr
    role: Role


class InvitationOut(BaseModel):
    """token is the RAW invite token -- present only in the create
    response, exactly once. Never re-derivable afterward; only its
    SHA-256 hash is persisted."""
    id: uuid.UUID
    organisation_id: uuid.UUID
    email: EmailStr
    role: Role
    token: str
    expires_at: datetime


class InvitationAcceptIn(BaseModel):
    token: str


# --- Assessments (QUAN-37) ---

class AssessmentOut(BaseModel):
    """Minimal by design (QUAN-37): id + status only. Not a general
    Assessment representation -- that's future Assessment CRUD scope."""
    id: uuid.UUID
    status: str

    model_config = {"from_attributes": True}


# --- Assessment listing (QUAN-48 / QUAN-69.2) ---

class AssessmentSummaryOut(BaseModel):
    id: uuid.UUID
    status: str
    created_at: datetime
    annual_cyber_budget: Decimal | None = None

    model_config = {"from_attributes": True}


# --- Assessment creation (QUAN-40) ---

class AssessmentCreateIn(BaseModel):
    """Deliberately just organisation_id -- no risk-model selection input.
    See app/routers/assessments.py's create_assessment for why (the MVP
    always selects every applicable risk model, per
    AssessmentRiskModelSelection's own docstring)."""
    organisation_id: uuid.UUID


# --- Assessment profile update & detail (QUAN-67.1) ---

class AssessmentUpdateIn(BaseModel):
    """
    Authoritative request schema for Assessment profile and cyber budget mutation.
    Uses true partial-update semantics with exclude_unset=True:
    - Omitted field: untouched (not in model_fields_set)
    - Explicit null: intentional None value, subject to field nullability
    - Positive/non-negative constraints on financial and scale fields
    """
    industry: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=255)
    annual_revenue: Decimal | None = Field(default=None, ge=0)
    employees: int | None = Field(default=None, ge=1)
    customer_count: int | None = Field(default=None, ge=0)
    business_units: str | None = None
    cloud_providers: str | None = None
    critical_applications: str | None = None
    critical_third_parties: str | None = None
    regulatory_frameworks: str | None = None
    avg_revenue_per_day: Decimal | None = Field(default=None, ge=0)
    max_tolerable_outage_hours: Decimal | None = Field(default=None, ge=0)
    annual_cyber_budget: Decimal | None = Field(default=None, ge=0)


class AssessmentDetailOut(BaseModel):
    """
    Authoritative response contract for Assessment Detail view.
    Exposes full organisation profile, operational scale, cyber budget,
    timestamps, and latest review signoff metadata.

    IMPORTANT: Internal review notes are NOT part of the general AssessmentDetailOut
    contract and are strictly omitted to protect internal review deliberation.
    """
    id: uuid.UUID
    organisation_id: uuid.UUID
    organisation_name: str | None = None
    knowledge_base_version_id: uuid.UUID
    status: str

    # Profile & Context Metadata
    industry: str | None = None
    country: str | None = None
    business_units: str | None = None
    cloud_providers: str | None = None
    critical_applications: str | None = None
    critical_third_parties: str | None = None
    regulatory_frameworks: str | None = None

    # Operational Scale Metrics
    annual_revenue: Decimal | None = None
    employees: int | None = None
    customer_count: int | None = None
    avg_revenue_per_day: Decimal | None = None
    max_tolerable_outage_hours: Decimal | None = None

    # Financial Planning Constraint
    annual_cyber_budget: Decimal | None = None

    # Timestamps
    created_at: datetime
    updated_at: datetime

    # Review Signoff Metadata (executive/audit context; NO internal review notes)
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}


# --- Review Gate (QUAN-14, backend slice) ---

class ReviewDecisionIn(BaseModel):
    status: Literal["approved", "rejected"]
    notes: str | None = None


# --- Control Maturity Questionnaire (QUAN-12) ---

class ControlResponseIn(BaseModel):
    control_code: str
    maturity_level: Literal["not_implemented", "basic", "intermediate", "advanced"]


class ControlResponsesIn(BaseModel):
    responses: list[ControlResponseIn]


# --- Security Investments (QUAN-54) ---

InvestmentCategory = Literal[
    "product_licence",
    "internal_headcount",
    "mssp",
    "professional_services",
    "infrastructure",
]

CostType = Literal["opex", "capex", "OPEX", "CAPEX"]


class SecurityInvestmentCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    category: InvestmentCategory
    cost_type: CostType
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    period_start: date
    period_end: date | None = None
    amortisation_years: int | None = Field(default=None, ge=1, le=50)
    control_code: str | None = None
    is_reference_cost: bool = False
    notes: str | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        v_clean = v.strip().upper()
        if not re.match(r"^[A-Z]{3}$", v_clean):
            raise ValueError("Currency must be a valid 3-letter ISO 4217 code (e.g. 'USD', 'NGN', 'EUR').")
        return v_clean

    @field_validator("cost_type")
    @classmethod
    def normalize_cost_type(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("control_code")
    @classmethod
    def clean_control_code(cls, v: str | None) -> str | None:
        if v is not None:
            v_clean = v.strip()
            return v_clean if v_clean else None
        return None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v_clean = v.strip()
        if not v_clean:
            raise ValueError("Investment name cannot be empty.")
        return v_clean

    @model_validator(mode="after")
    def validate_cost_type_rules(self) -> Self:
        cost_type = self.cost_type.upper()
        if cost_type == "OPEX":
            if self.period_end is None:
                raise ValueError("period_end is required for OPEX investments.")
            if self.period_end <= self.period_start:
                raise ValueError("period_end must be strictly after period_start for OPEX investments.")
            if self.amortisation_years is not None:
                raise ValueError("amortisation_years must be null/omitted for OPEX investments.")
        elif cost_type == "CAPEX":
            if self.amortisation_years is None:
                raise ValueError("amortisation_years is required for CAPEX investments.")
            if self.period_end is not None and self.period_end < self.period_start:
                raise ValueError("period_end cannot be before period_start for CAPEX investments.")
        return self


class SecurityInvestmentUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: InvestmentCategory | None = None
    cost_type: CostType | None = None
    amount: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    period_start: date | None = None
    period_end: date | None = None
    amortisation_years: int | None = Field(default=None, ge=1, le=50)
    control_code: str | None = None
    is_reference_cost: bool | None = None
    notes: str | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_clean = v.strip().upper()
        if not re.match(r"^[A-Z]{3}$", v_clean):
            raise ValueError("Currency must be a valid 3-letter ISO 4217 code (e.g. 'USD', 'NGN', 'EUR').")
        return v_clean

    @field_validator("cost_type")
    @classmethod
    def normalize_cost_type(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip().upper()

    @field_validator("category")
    @classmethod
    def normalize_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip().lower()

    @field_validator("control_code")
    @classmethod
    def clean_control_code(cls, v: str | None) -> str | None:
        if v is not None:
            v_clean = v.strip()
            return v_clean if v_clean else None
        return None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_clean = v.strip()
        if not v_clean:
            raise ValueError("Investment name cannot be empty.")
        return v_clean


class SecurityInvestmentOut(BaseModel):
    id: uuid.UUID
    assessment_id: uuid.UUID
    name: str
    category: str
    cost_type: str
    amount: float
    currency: str
    period_start: date
    period_end: date | None
    amortisation_years: int | None
    control_code: str | None
    is_reference_cost: bool
    notes: str | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# --- Programme Value (QUAN-55) ---

class ExposureMetrics(BaseModel):
    eal_mean: float | None = None
    eal_median: float | None = None
    p95: float | None = None
    p99: float | None = None


class RiskReductionMetrics(BaseModel):
    estimated_financial_risk_reduction: float | None = None
    estimated_financial_risk_reduction_eal_mean: float | None = None
    delta_p95: float | None = None
    delta_p99: float | None = None


class InvestmentSummary(BaseModel):
    annualised_actual_opex: float
    annualised_actual_capex: float
    annualised_actual_investment: float
    actual_investments_count: int
    reference_investments_count: int
    annualised_reference_cost_by_currency: dict[str, float] = Field(default_factory=dict)
    non_matching_annualised_actual_spend: dict[str, float] = Field(default_factory=dict)


class ProgrammeValueMetrics(BaseModel):
    modelled_net_programme_value: float | None = None
    cost_effectiveness: float | None = None
    cost_effectiveness_ratio: float | None = None
    qualifier: str


class ProgrammeValueOut(BaseModel):
    assessment_id: uuid.UUID
    reporting_currency: str = "NGN"
    has_simulation: bool
    has_actual_investments: bool
    has_matching_actual_investments: bool
    simulation_run_id: uuid.UUID | None = None
    simulation_completed_at: datetime | None = None
    baseline_exposure: ExposureMetrics | None = None
    residual_exposure: ExposureMetrics | None = None
    risk_reduction: RiskReductionMetrics | None = None
    investment_summary: InvestmentSummary
    programme_value: ProgrammeValueMetrics


# --- Control Contribution (QUAN-56 / ADR-019) ---

class ControlContributionDomainOut(BaseModel):
    name: str
    raw_marginal_contribution: float | None = None
    eligible_marginal_contribution: float | None = None
    relative_contribution_share: float | None = None
    controls_count: int


class ControlContributionItemOut(BaseModel):
    control_code: str
    control_name: str
    category: str
    maturity_level: str
    target_parameter: str
    raw_marginal_contribution: float | None = None
    eligible_marginal_contribution: float | None = None
    relative_contribution_share: float | None = None
    marginal_status: Literal["positive", "zero", "negative", "unimplemented"]


class AssessmentControlContributionOut(BaseModel):
    assessment_id: uuid.UUID
    has_simulation: bool
    simulation_run_id: uuid.UUID | None = None
    reporting_currency: str = "NGN"
    attribution_status: str
    attribution_reason: str | None = None
    programme_delta_eal: float | None = None
    sum_eligible_marginal_contributions: float | None = None
    sum_raw_marginal_contributions: float | None = None
    unallocated_programme_interaction_effect: float | None = None
    unallocated_programme_interaction_share: float | None = None
    domains: list[ControlContributionDomainOut] = Field(default_factory=list)
    controls: list[ControlContributionItemOut] = Field(default_factory=list)


# --- Prospective Cost Engine (QUAN-63) ---
from app.prospective_cost import (  # noqa: E402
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
    ProspectiveControlCostSummary,
    ProspectiveCostError,
    ProspectiveCostEvaluationResult,
    ProspectiveCostItem,
    ProspectiveCostSource,
    ProspectiveCostType,
    ProspectiveEvaluationMode,
)


# --- Prospective Risk Orchestration Core (QUAN-62) ---

class ProposedControlMaturity(BaseModel):
    """One proposed control maturity modification."""
    control_code: str = Field(..., description="Stable control code from pinned KB (e.g. 'mfa')")
    proposed_maturity_level: str = Field(..., description="Target maturity: not_implemented, basic, intermediate, advanced")


class ProspectiveRiskRequest(BaseModel):
    """Input payload for prospective risk evaluation."""
    proposed_controls: list[ProposedControlMaturity] = Field(default_factory=list)
    reporting_currency: str = Field(default="NGN")


class ProspectiveDistributionMetrics(BaseModel):
    """Distributional risk metrics for a simulation state."""
    eal_mean: float
    eal_median: float
    p95: float
    p99: float


class ProspectiveScenarioDelta(BaseModel):
    """Per-scenario comparison between current residual and prospective state."""
    scenario_code: str
    scenario_name: str
    current_mean: float
    prospective_mean: float
    delta_mean: float


class ProspectiveRiskEvaluationResult(BaseModel):
    """Authoritative result of prospective risk analysis."""
    assessment_id: uuid.UUID
    knowledge_base_version_id: uuid.UUID
    reporting_currency: str
    trials: int
    seed: int
    correlated: bool
    is_cached: bool
    current_residual: ProspectiveDistributionMetrics
    prospective_future: ProspectiveDistributionMetrics
    delta_eal: float
    delta_p95: float
    delta_p99: float
    scenarios: list[ProspectiveScenarioDelta]
    proposed_controls_evaluated: list[ProposedControlMaturity]


# --- Investment Analysis Decision Synthesis & Budget Headroom (QUAN-64) ---

class ProposedControlInvestmentIn(BaseModel):
    """
    Input specification for a proposed control modification and candidate cost item.
    Reuses QUAN-63 provenance and source semantics.
    """
    control_code: str = Field(..., description="Control code from pinned Knowledge Base (e.g. 'mfa')")
    proposed_maturity_level: str = Field(..., description="Target maturity: not_implemented, basic, intermediate, advanced")

    # Candidate cost specifications
    include_capex: bool = Field(default=True, description="Whether to evaluate CAPEX for this control")
    capex_amount: Decimal | None = Field(default=None, description="Candidate CAPEX amount")
    capex_source_type: ProspectiveCostSource | None = Field(default=None, description="Explicit source type for CAPEX")
    capex_source_reference: str | None = Field(default=None, description="Document/vendor reference for CAPEX override")
    capex_override_reason: str | None = Field(default=None, description="Business rationale for CAPEX override")

    include_opex: bool = Field(default=True, description="Whether to evaluate OPEX for this control")
    opex_amount: Decimal | None = Field(default=None, description="Candidate recurring OPEX amount")
    opex_source_type: ProspectiveCostSource | None = Field(default=None, description="Explicit source type for OPEX")
    opex_source_reference: str | None = Field(default=None, description="Document/vendor reference for OPEX override")
    opex_override_reason: str | None = Field(default=None, description="Business rationale for OPEX override")

    # Shared fallback source/provenance fields
    source_type: ProspectiveCostSource | None = Field(default=None, description="Default source type for both CAPEX/OPEX if not specified separately")
    source_reference: str | None = Field(default=None, description="Default source reference for both CAPEX/OPEX")
    override_reason: str | None = Field(default=None, description="Default override reason for both CAPEX/OPEX")

    # Amortisation & Operating Period
    amortisation_years: int | None = Field(default=None, description="Asset lifetime in years for CAPEX straight-line amortisation (>= 1)")
    period_start: date | None = Field(default=None, description="OPEX period start date")
    period_end: date | None = Field(default=None, description="OPEX exclusive period end date [start, end)")

    currency: str = Field(default="NGN", description="Currency of candidate costs (default NGN)")

    @field_validator("capex_amount", "opex_amount", mode="before")
    @classmethod
    def parse_amounts(cls, v: Any) -> Decimal | None:
        from app.prospective_cost import to_decimal
        return to_decimal(v)


class InvestmentAnalysisIn(BaseModel):
    """
    Unified request contract for both single-control screening and multi-control portfolio analysis.
    """
    proposed_controls: list[ProposedControlInvestmentIn] = Field(
        ...,
        min_length=1,
        description="List of candidate control modifications and their prospective costs (at least one required)",
    )
    reporting_currency: str = Field(
        default="NGN",
        description="Primary reporting currency (default 'NGN')",
    )
    mode: ProspectiveEvaluationMode = Field(
        default=ProspectiveEvaluationMode.DECISION_STRICT,
        description="Evaluation mode: DECISION_STRICT (requires complete costs) or DIAGNOSTIC",
    )
    trials: int = Field(default=10_000, ge=1, description="Number of Monte Carlo trials (default 10,000)")
    seed: int = Field(default=42, description="Deterministic PRNG seed (default 42)")
    correlated: bool = Field(default=True, description="Whether to apply copula correlation (default True)")


class BudgetHeadroomOut(BaseModel):
    """Authoritative actual budget and headroom metrics."""
    annual_cyber_budget: Decimal | None = None
    committed_actual_annualised_spend: Decimal = Decimal("0")
    remaining_budget_headroom: Decimal | None = None
    prospective_budget_surplus_deficit: Decimal | None = None
    actual_investments_count: int = 0
    reference_investments_count: int = 0
    non_matching_annualised_actual_spend: dict[str, Decimal] = Field(default_factory=dict)

    model_config = {"frozen": True}


class DecisionSynthesisOut(BaseModel):
    """Authoritative executive decision synthesis metrics."""
    decision_ready: bool
    modelled_net_benefit: Decimal | None = None
    cost_effectiveness: Decimal | None = None
    breakeven_expenditure: Decimal | None = None
    status_reason: str | None = None

    model_config = {"frozen": True}


class InvestmentAnalysisOut(BaseModel):
    """
    Authoritative response contract for Investment Analysis Decision Synthesis & Budget Headroom.
    Combines paired Monte Carlo risk evaluation (QUAN-62), prospective cost evaluation (QUAN-63),
    and actual budget headroom metrics into an executive decision artifact.
    """
    assessment_id: uuid.UUID
    knowledge_base_version_id: uuid.UUID
    reporting_currency: str = "NGN"
    mode: ProspectiveEvaluationMode
    decision_ready: bool
    is_cached: bool = False

    # Risk Reduction (QUAN-62)
    delta_eal: float
    delta_p95: float
    delta_p99: float
    risk_evaluation: ProspectiveRiskEvaluationResult

    # Prospective Cost (QUAN-63)
    prospective_annualised_cost: Decimal
    cost_evaluation: ProspectiveCostEvaluationResult

    # Decision Synthesis (QUAN-64)
    decision_synthesis: DecisionSynthesisOut
    modelled_net_benefit: Decimal | None = None
    cost_effectiveness: Decimal | None = None
    breakeven_expenditure: Decimal | None = None

    # Budget Headroom (QUAN-64)
    budget_headroom: BudgetHeadroomOut
    remaining_budget_headroom: Decimal | None = None
    prospective_budget_surplus_deficit: Decimal | None = None

    # Diagnostics
    status_reason: str | None = None
    missing_cost_controls: list[MissingCostDiagnostic] = Field(default_factory=list)

    model_config = {"frozen": True}

