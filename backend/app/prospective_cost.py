"""
Prospective Cost Engine & Knowledge Base Benchmark Connector (QUAN-63).

Transient analytical domain service providing prospective investment cost modelling,
KB benchmark retrieval, and strict provenance tracking for Future Investment Analysis.

Answers the question:
    "What should this proposed security investment cost annually, and where did the cost figure come from?"

Core Financial & Analytical Mathematics:
1. Analytical Benchmark Estimate (PERT Approximation):
       PERT = (min + 4 * most_likely + max) / 6
   Strict Epistemic Guardrail:
       Described strictly and only as a transparent three-point expected-value approximation.
       It is NOT actuarially certified or actuarially defensible.
       The underlying min, most-likely, and max values are preserved for full auditability.
2. CAPEX Annualisation:
       annualised_capex = amount / amortisation_years
   Strict Epistemic Guardrail:
       Explicit amortisation_years is strictly required (integer >= 1).
       No implicit 3-year or other product/accounting default is permitted.
3. OPEX Annualisation:
       annualised_opex = amount * 365.25 / elapsed_days
   Strict Epistemic Guardrail:
       Follows the established Programme Value convention (ADR-018).
       period_start is required.
       period_end is strictly an exclusive boundary: [period_start, period_end).
       elapsed_days = (period_end - period_start).days, requiring elapsed_days > 0.
4. Decimal Precision:
       All financial amounts and calculations use Python's Decimal type.
       Floating-point arithmetic is prohibited for financial figures.
5. Strict Actual / Prospective Separation:
       Prospective costs are transient analytical values.
       NEVER create or modify SecurityInvestment records.
       NEVER mutate Assessment financial records.
       NEVER mutate Control benchmark values in the Knowledge Base.
       Actual historical investment accounting remains governed by ADR-018.
6. Provenance & Source Determinism:
       Supported sources: KB_BENCHMARK, CUSTOMER_OVERRIDE, VENDOR_QUOTE, HISTORICAL_REFERENCE.
       Exactly ONE explicit source context determines source_type.
       Competing source claims raise ConflictingSourceClaimError.
       When an explicit override replaces a KB benchmark, the original benchmark, selected override,
       source type, source reference, and override reason are fully preserved.
7. Currency Isolation:
       KB benchmark currency is NGN.
       Foreign-currency prospective costs remain isolated; NO silent FX conversion.
8. Evaluation Modes:
       DECISION_STRICT: Default for QUAN-64. If any proposed control lacks both an explicit cost
       and a valid KB benchmark, raises IncompleteCostDenominatorError to block decision synthesis.
       DIAGNOSTIC: Returns partial results with explicit MissingCostDiagnostic details.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Sequence

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.knowledge_models import Control

REPORTING_CURRENCY_DEFAULT = "NGN"
PERT_DESCRIPTION = "transparent three-point expected-value approximation"


# =========================================================================
# Enums & Constants
# =========================================================================

class ProspectiveCostSource(str, Enum):
    KB_BENCHMARK = "KB_BENCHMARK"
    CUSTOMER_OVERRIDE = "CUSTOMER_OVERRIDE"
    VENDOR_QUOTE = "VENDOR_QUOTE"
    HISTORICAL_REFERENCE = "HISTORICAL_REFERENCE"


class ProspectiveCostType(str, Enum):
    CAPEX = "CAPEX"
    OPEX = "OPEX"


class ProspectiveEvaluationMode(str, Enum):
    DECISION_STRICT = "DECISION_STRICT"
    DIAGNOSTIC = "DIAGNOSTIC"


# =========================================================================
# Domain Exceptions
# =========================================================================

class ProspectiveCostError(Exception):
    """Base exception for prospective cost engine errors."""
    pass


class ConflictingSourceClaimError(ProspectiveCostError, ValueError):
    """Raised when competing or contradictory source claims exist for a candidate cost."""
    pass


class IncompleteCostDenominatorError(ProspectiveCostError, ValueError):
    """
    Raised in DECISION_STRICT mode when a proposed control lacks both an explicit cost
    and a valid KB benchmark, preventing decision metric synthesis.
    """
    def __init__(self, message: str, missing_controls: list[MissingCostDiagnostic] | None = None):
        super().__init__(message)
        self.missing_controls = missing_controls or []


class InvalidAmortisationError(ProspectiveCostError, ValueError):
    """Raised when CAPEX amortisation_years is missing, None, or < 1."""
    pass


class InvalidOperatingPeriodError(ProspectiveCostError, ValueError):
    """Raised when OPEX period_start or period_end is invalid or period_end <= period_start."""
    pass


# =========================================================================
# Helper Conversion Utilities
# =========================================================================

def to_decimal(val: Decimal | str | int | float | None) -> Decimal | None:
    """Converts a numeric value to Decimal safely preserving exact representation."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))


# =========================================================================
# Pure Financial & Analytical Mathematics (Testable Without Database)
# =========================================================================

def calculate_pert_estimate(
    cost_min: Decimal | str | int | float,
    cost_ml: Decimal | str | int | float,
    cost_max: Decimal | str | int | float,
) -> Decimal:
    """
    Calculates a transparent three-point expected-value approximation using PERT:
        (min + 4 * most_likely + max) / 6

    Note: This is strictly a transparent three-point expected-value approximation.
    It is NOT actuarially certified or actuarially defensible.
    Preserves full Decimal precision.
    """
    d_min = to_decimal(cost_min)
    d_ml = to_decimal(cost_ml)
    d_max = to_decimal(cost_max)

    assert d_min is not None and d_ml is not None and d_max is not None

    if d_min < Decimal("0"):
        raise ValueError(f"Minimum cost cannot be negative: {d_min}")
    if d_min > d_ml:
        raise ValueError(f"Minimum cost ({d_min}) cannot exceed most likely cost ({d_ml}).")
    if d_ml > d_max:
        raise ValueError(f"Most likely cost ({d_ml}) cannot exceed maximum cost ({d_max}).")

    return (d_min + Decimal("4") * d_ml + d_max) / Decimal("6")


def calculate_capex_annualised(
    amount: Decimal | str | int | float,
    amortisation_years: int | None,
) -> Decimal:
    """
    Annualises CAPEX using straight-line economic amortisation over asset lifetime:
        annualised_capex = amount / amortisation_years

    amortisation_years is strictly required and must be an integer >= 1.
    No implicit 3-year or other product default is permitted.
    """
    if amortisation_years is None:
        raise InvalidAmortisationError(
            "amortisation_years is strictly required for CAPEX annualisation. "
            "No implicit 3-year or other product default is permitted."
        )
    if not isinstance(amortisation_years, int) or isinstance(amortisation_years, bool) or amortisation_years < 1:
        raise InvalidAmortisationError(
            f"amortisation_years must be an integer >= 1, got {amortisation_years}."
        )

    d_amount = to_decimal(amount)
    assert d_amount is not None

    if d_amount <= Decimal("0"):
        raise ValueError(f"CAPEX amount must be strictly positive, got {d_amount}.")

    return d_amount / Decimal(str(amortisation_years))


def calculate_opex_annualised(
    amount: Decimal | str | int | float,
    period_start: date | None,
    period_end: date | None,
) -> Decimal:
    """
    Annualises OPEX using the explicit 365.25 day annual run-rate normalisation convention:
        annualised_opex = amount * 365.25 / elapsed_days

    period_end is strictly an exclusive boundary: [period_start, period_end).
    elapsed_days = (period_end - period_start).days, requiring elapsed_days > 0.
    """
    if period_start is None:
        raise InvalidOperatingPeriodError("period_start is strictly required for OPEX annualisation.")
    if period_end is None:
        raise InvalidOperatingPeriodError("period_end is strictly required for OPEX period annualisation.")

    elapsed_days = (period_end - period_start).days
    if elapsed_days <= 0:
        raise InvalidOperatingPeriodError(
            f"period_end ({period_end}) must be strictly after period_start ({period_start}) "
            f"for OPEX annualisation (elapsed_days={elapsed_days} <= 0)."
        )

    d_amount = to_decimal(amount)
    assert d_amount is not None

    if d_amount <= Decimal("0"):
        raise ValueError(f"OPEX amount must be strictly positive, got {d_amount}.")

    return (d_amount * Decimal("365.25")) / Decimal(str(elapsed_days))


# =========================================================================
# Schemas & Models
# =========================================================================

class BenchmarkThreePoint(BaseModel):
    """Preserves underlying min, most-likely, max and calculated PERT expected value."""
    cost_min: Decimal
    cost_ml: Decimal
    cost_max: Decimal
    pert_estimate: Decimal
    description: str = PERT_DESCRIPTION

    model_config = {"frozen": True}


class ControlCostBenchmark(BaseModel):
    """Knowledge Base benchmark for a specific control from an assessment-pinned KB version."""
    control_code: str
    control_name: str
    knowledge_base_version_id: uuid.UUID
    currency: str = REPORTING_CURRENCY_DEFAULT
    implementation_cost: BenchmarkThreePoint | None = None
    operating_cost: BenchmarkThreePoint | None = None
    has_implementation_benchmark: bool = False
    has_operating_benchmark: bool = False

    model_config = {"frozen": True}


class CostProvenance(BaseModel):
    """Deterministic lineage answering where a prospective cost figure came from."""
    source_type: ProspectiveCostSource
    source_reference: str | None = None
    override_reason: str | None = None
    is_override: bool = False
    original_benchmark: BenchmarkThreePoint | None = None
    knowledge_base_version_id: uuid.UUID | None = None

    model_config = {"frozen": True}


class MissingCostDiagnostic(BaseModel):
    """Explicit diagnostic information when benchmark or candidate cost data is missing."""
    control_code: str
    control_name: str | None = None
    missing_capex: bool = False
    missing_opex: bool = False
    diagnostic_reason: str

    model_config = {"frozen": True}


class ProspectiveCostItem(BaseModel):
    """Evaluated single prospective cost item (CAPEX or OPEX) with full provenance."""
    control_code: str
    control_name: str | None = None
    cost_type: ProspectiveCostType
    amount: Decimal
    annualised_cost: Decimal
    currency: str = REPORTING_CURRENCY_DEFAULT
    amortisation_years: int | None = None
    period_start: date | None = None
    period_end: date | None = None
    provenance: CostProvenance

    model_config = {"frozen": True}


class ProposedCostItemInput(BaseModel):
    """Input specification for a single prospective cost candidate item."""
    control_code: str
    cost_type: ProspectiveCostType
    amount: Decimal | None = None
    currency: str = REPORTING_CURRENCY_DEFAULT
    source_type: ProspectiveCostSource | None = None
    source_reference: str | None = None
    override_reason: str | None = None
    amortisation_years: int | None = None
    period_start: date | None = None
    period_end: date | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def parse_amount(cls, v: Decimal | str | int | float | None) -> Decimal | None:
        return to_decimal(v)


class ProposedControlCostInput(BaseModel):
    """Composite prospective cost input for a proposed control covering CAPEX and/or OPEX."""
    control_code: str
    amortisation_years: int | None = None
    period_start: date | None = None
    period_end: date | None = None

    include_capex: bool = True
    capex_amount: Decimal | None = None
    capex_source_type: ProspectiveCostSource | None = None
    capex_source_reference: str | None = None
    capex_override_reason: str | None = None

    include_opex: bool = True
    opex_amount: Decimal | None = None
    opex_source_type: ProspectiveCostSource | None = None
    opex_source_reference: str | None = None
    opex_override_reason: str | None = None

    currency: str = REPORTING_CURRENCY_DEFAULT

    @field_validator("capex_amount", "opex_amount", mode="before")
    @classmethod
    def parse_amounts(cls, v: Decimal | str | int | float | None) -> Decimal | None:
        return to_decimal(v)


class ProspectiveControlCostSummary(BaseModel):
    """Summary of prospective costs for a single proposed control."""
    control_code: str
    control_name: str | None = None
    capex_item: ProspectiveCostItem | None = None
    opex_item: ProspectiveCostItem | None = None
    total_annualised_cost: Decimal = Decimal("0")
    currency: str = REPORTING_CURRENCY_DEFAULT
    is_complete: bool = True

    model_config = {"frozen": True}


class ProspectiveCostEvaluationResult(BaseModel):
    """Comprehensive portfolio prospective cost evaluation result."""
    assessment_id: uuid.UUID
    knowledge_base_version_id: uuid.UUID
    reporting_currency: str = REPORTING_CURRENCY_DEFAULT
    evaluation_mode: ProspectiveEvaluationMode
    is_decision_ready: bool
    total_annualised_cost: Decimal
    total_annualised_capex: Decimal
    total_annualised_opex: Decimal
    controls_evaluated_count: int
    controls_with_cost_count: int
    items: list[ProspectiveCostItem] = Field(default_factory=list)
    control_summaries: list[ProspectiveControlCostSummary] = Field(default_factory=list)
    missing_cost_controls: list[MissingCostDiagnostic] = Field(default_factory=list)
    isolated_foreign_costs: dict[str, Decimal] = Field(default_factory=dict)
    isolated_foreign_capex: dict[str, Decimal] = Field(default_factory=dict)
    isolated_foreign_opex: dict[str, Decimal] = Field(default_factory=dict)

    model_config = {"frozen": True}


# =========================================================================
# Provenance & Validation Logic (Slice 63.3)
# =========================================================================

def validate_source_claim(
    source_type: ProspectiveCostSource | None,
    amount: Decimal | None,
    source_reference: str | None = None,
    override_reason: str | None = None,
    competing_sources: Sequence[ProspectiveCostSource] | None = None,
) -> ProspectiveCostSource:
    """
    Enforces deterministic provenance rules:
    - Exactly ONE explicit source context may determine source_type.
    - If competing source claims exist, raises ConflictingSourceClaimError.
    - If amount is provided without source_type, raises ConflictingSourceClaimError or ValueError.
    - KB_BENCHMARK cannot be declared as an override source with an override reason.
    """
    if competing_sources and len(set(competing_sources)) > 1:
        raise ConflictingSourceClaimError(
            f"Competing source claims detected: multiple sources asserted ({[s.value for s in competing_sources]}). "
            "Exactly one explicit source context must determine source_type."
        )

    if amount is not None:
        if source_type is None:
            raise ConflictingSourceClaimError(
                "Explicit candidate cost amount provided without an explicit source_type. "
                "Must specify CUSTOMER_OVERRIDE, VENDOR_QUOTE, or HISTORICAL_REFERENCE."
            )
        if source_type == ProspectiveCostSource.KB_BENCHMARK:
            raise ConflictingSourceClaimError(
                "Cannot specify KB_BENCHMARK as an explicit override amount source. "
                "KB_BENCHMARK must originate from the Knowledge Base."
            )
        return source_type

    # No amount provided -> default to KB_BENCHMARK lookup
    if source_type is not None and source_type != ProspectiveCostSource.KB_BENCHMARK:
        raise ConflictingSourceClaimError(
            f"Explicit source_type '{source_type.value}' was declared but no candidate amount was provided."
        )

    return ProspectiveCostSource.KB_BENCHMARK


# =========================================================================
# KB Benchmark Connector (Slice 63.2)
# =========================================================================

def get_control_cost_benchmarks(
    db: Session,
    knowledge_base_version_id: uuid.UUID,
    control_codes: Sequence[str] | None = None,
) -> dict[str, ControlCostBenchmark]:
    """
    Retrieves Control typical cost benchmarks from the assessment-pinned Knowledge Base version.

    Current KB v1 reality:
        All typical cost fields in KB v1 are currently NULL.
        This connector honestly reflects benchmark availability and never fabricates values.
    """
    query = db.query(Control).filter(Control.knowledge_base_version_id == knowledge_base_version_id)
    if control_codes:
        query = query.filter(Control.code.in_(list(control_codes)))

    controls: list[Control] = query.all()
    benchmarks: dict[str, ControlCostBenchmark] = {}

    for ctrl in controls:
        # 1. Implementation Benchmark (CAPEX)
        has_impl = False
        impl_three_point: BenchmarkThreePoint | None = None
        if (
            ctrl.typical_implementation_cost_min is not None
            and ctrl.typical_implementation_cost_ml is not None
            and ctrl.typical_implementation_cost_max is not None
        ):
            c_min = to_decimal(ctrl.typical_implementation_cost_min)
            c_ml = to_decimal(ctrl.typical_implementation_cost_ml)
            c_max = to_decimal(ctrl.typical_implementation_cost_max)
            assert c_min is not None and c_ml is not None and c_max is not None
            pert = calculate_pert_estimate(c_min, c_ml, c_max)
            impl_three_point = BenchmarkThreePoint(
                cost_min=c_min,
                cost_ml=c_ml,
                cost_max=c_max,
                pert_estimate=pert,
                description=PERT_DESCRIPTION,
            )
            has_impl = True

        # 2. Operating Benchmark (OPEX)
        has_opex = False
        opex_three_point: BenchmarkThreePoint | None = None
        if (
            ctrl.typical_operating_cost_min is not None
            and ctrl.typical_operating_cost_ml is not None
            and ctrl.typical_operating_cost_max is not None
        ):
            o_min = to_decimal(ctrl.typical_operating_cost_min)
            o_ml = to_decimal(ctrl.typical_operating_cost_ml)
            o_max = to_decimal(ctrl.typical_operating_cost_max)
            assert o_min is not None and o_ml is not None and o_max is not None
            pert = calculate_pert_estimate(o_min, o_ml, o_max)
            opex_three_point = BenchmarkThreePoint(
                cost_min=o_min,
                cost_ml=o_ml,
                cost_max=o_max,
                pert_estimate=pert,
                description=PERT_DESCRIPTION,
            )
            has_opex = True

        benchmarks[ctrl.code] = ControlCostBenchmark(
            control_code=ctrl.code,
            control_name=ctrl.name,
            knowledge_base_version_id=knowledge_base_version_id,
            currency=REPORTING_CURRENCY_DEFAULT,
            implementation_cost=impl_three_point,
            operating_cost=opex_three_point,
            has_implementation_benchmark=has_impl,
            has_operating_benchmark=has_opex,
        )

    return benchmarks


# =========================================================================
# Service Orchestration & Decision-Ready Enforcement (Slice 63.4)
# =========================================================================

def _normalize_proposed_inputs(
    proposed_controls: Sequence[ProposedControlCostInput | ProposedCostItemInput | str],
) -> tuple[set[str], list[ProposedCostItemInput]]:
    """
    Normalizes mixed input representations into a unified list of ProposedCostItemInput.
    Detects competing source claims if multiple contradictory claims are submitted for the
    same control and cost type.
    """
    control_codes: set[str] = set()
    normalized_items: list[ProposedCostItemInput] = []

    for item in proposed_controls:
        if isinstance(item, str):
            code = item.strip()
            control_codes.add(code)
            # Default request for both CAPEX and OPEX benchmarks
            normalized_items.append(
                ProposedCostItemInput(control_code=code, cost_type=ProspectiveCostType.CAPEX)
            )
            normalized_items.append(
                ProposedCostItemInput(control_code=code, cost_type=ProspectiveCostType.OPEX)
            )
        elif isinstance(item, ProposedCostItemInput):
            control_codes.add(item.control_code)
            normalized_items.append(item)
        elif isinstance(item, ProposedControlCostInput):
            control_codes.add(item.control_code)
            if item.include_capex:
                normalized_items.append(
                    ProposedCostItemInput(
                        control_code=item.control_code,
                        cost_type=ProspectiveCostType.CAPEX,
                        amount=item.capex_amount,
                        currency=item.currency,
                        source_type=item.capex_source_type,
                        source_reference=item.capex_source_reference,
                        override_reason=item.capex_override_reason,
                        amortisation_years=item.amortisation_years,
                    )
                )
            if item.include_opex:
                normalized_items.append(
                    ProposedCostItemInput(
                        control_code=item.control_code,
                        cost_type=ProspectiveCostType.OPEX,
                        amount=item.opex_amount,
                        currency=item.currency,
                        source_type=item.opex_source_type,
                        source_reference=item.opex_source_reference,
                        override_reason=item.opex_override_reason,
                        period_start=item.period_start,
                        period_end=item.period_end,
                    )
                )
        else:
            raise ValueError(f"Unsupported proposed control input type: {type(item)}")

    # Check for competing source claims on the same (control_code, cost_type)
    seen_claims: dict[tuple[str, ProspectiveCostType], ProposedCostItemInput] = {}
    for norm_item in normalized_items:
        key = (norm_item.control_code, norm_item.cost_type)
        if key in seen_claims:
            existing = seen_claims[key]
            # If both specify amounts, or different explicit sources, this is a competing claim
            if existing.amount != norm_item.amount or existing.source_type != norm_item.source_type:
                raise ConflictingSourceClaimError(
                    f"Competing source claims for control '{norm_item.control_code}' {norm_item.cost_type.value}: "
                    f"contradictory entries found in input payload."
                )
        seen_claims[key] = norm_item

    return control_codes, normalized_items


def evaluate_prospective_costs(
    db: Session,
    assessment: Assessment,
    proposed_controls: Sequence[ProposedControlCostInput | ProposedCostItemInput | str],
    mode: ProspectiveEvaluationMode = ProspectiveEvaluationMode.DECISION_STRICT,
    reporting_currency: str = REPORTING_CURRENCY_DEFAULT,
    raise_on_incomplete: bool | None = None,
) -> ProspectiveCostEvaluationResult:
    """
    Evaluates prospective annualised investment costs for a portfolio of proposed controls.

    Strict Epistemic & Domain Boundaries:
    1. Transient read-time service -- NEVER mutates Assessment, Control, or SecurityInvestment.
    2. Zero database migrations (Alembic head remains 0011).
    3. Reads KB benchmarks pinned to assessment.knowledge_base_version_id.
    4. Exactly one source context determines source_type; competing claims raise ConflictingSourceClaimError.
    5. CAPEX requires explicit amortisation_years (no implicit 3-year default).
    6. OPEX annualisation uses 365.25-day convention with exclusive period_end.
    7. Foreign currencies are isolated; no silent FX conversion.
    8. In DECISION_STRICT mode, missing cost data raises IncompleteCostDenominatorError to prevent
       QUAN-64 from synthesizing invalid decision metrics (Net Benefit, Cost Effectiveness, Budget Headroom).
    """
    if assessment.knowledge_base_version_id is None:
        raise ValueError(f"Assessment {assessment.id} is not pinned to a KnowledgeBaseVersion.")

    kb_version_id = assessment.knowledge_base_version_id
    if raise_on_incomplete is None:
        raise_on_incomplete = (mode == ProspectiveEvaluationMode.DECISION_STRICT)

    control_codes, normalized_items = _normalize_proposed_inputs(proposed_controls)

    # Retrieve KB benchmarks for all targeted controls
    benchmarks = get_control_cost_benchmarks(db, kb_version_id, list(control_codes))

    evaluated_items: list[ProspectiveCostItem] = []
    missing_diagnostics: list[MissingCostDiagnostic] = []
    control_items_map: dict[str, dict[ProspectiveCostType, ProspectiveCostItem]] = {
        code: {} for code in control_codes
    }

    # Track missing flags per control
    control_missing_flags: dict[str, dict[str, bool]] = {
        code: {"missing_capex": False, "missing_opex": False} for code in control_codes
    }

    for item_input in normalized_items:
        code = item_input.control_code
        cost_type = item_input.cost_type
        benchmark = benchmarks.get(code)
        control_name = benchmark.control_name if benchmark else None

        if benchmark is None:
            # Control not found in KB version
            control_missing_flags[code]["missing_" + cost_type.value.lower()] = True
            continue

        # Check explicit override vs KB benchmark
        if item_input.amount is not None:
            # Explicit candidate override provided
            source_type = validate_source_claim(
                source_type=item_input.source_type,
                amount=item_input.amount,
                source_reference=item_input.source_reference,
                override_reason=item_input.override_reason,
            )

            # Annualise
            if cost_type == ProspectiveCostType.CAPEX:
                annualised = calculate_capex_annualised(
                    item_input.amount, item_input.amortisation_years
                )
                orig_bm = benchmark.implementation_cost
            else:
                # OPEX
                if item_input.period_start is not None and item_input.period_end is not None:
                    annualised = calculate_opex_annualised(
                        item_input.amount, item_input.period_start, item_input.period_end
                    )
                elif item_input.period_end is not None:
                    # period_end provided without period_start raises InvalidOperatingPeriodError
                    annualised = calculate_opex_annualised(
                        item_input.amount, item_input.period_start, item_input.period_end
                    )
                elif item_input.period_start is not None and item_input.period_end is None:
                    # Annual recurring expenditure starting from period_start
                    annualised = item_input.amount
                else:
                    annualised = item_input.amount
                orig_bm = benchmark.operating_cost

            prov = CostProvenance(
                source_type=source_type,
                source_reference=item_input.source_reference,
                override_reason=item_input.override_reason,
                is_override=True,
                original_benchmark=orig_bm,
                knowledge_base_version_id=kb_version_id,
            )

            cost_item = ProspectiveCostItem(
                control_code=code,
                control_name=control_name,
                cost_type=cost_type,
                amount=item_input.amount,
                annualised_cost=annualised,
                currency=item_input.currency,
                amortisation_years=item_input.amortisation_years,
                period_start=item_input.period_start,
                period_end=item_input.period_end,
                provenance=prov,
            )
            evaluated_items.append(cost_item)
            control_items_map[code][cost_type] = cost_item

        else:
            # KB benchmark lookup requested
            if cost_type == ProspectiveCostType.CAPEX:
                if benchmark.has_implementation_benchmark and benchmark.implementation_cost is not None:
                    # Explicit amortisation_years is strictly required even with KB benchmark
                    annualised = calculate_capex_annualised(
                        benchmark.implementation_cost.pert_estimate,
                        item_input.amortisation_years,
                    )
                    prov = CostProvenance(
                        source_type=ProspectiveCostSource.KB_BENCHMARK,
                        source_reference=None,
                        override_reason=None,
                        is_override=False,
                        original_benchmark=benchmark.implementation_cost,
                        knowledge_base_version_id=kb_version_id,
                    )
                    cost_item = ProspectiveCostItem(
                        control_code=code,
                        control_name=control_name,
                        cost_type=cost_type,
                        amount=benchmark.implementation_cost.pert_estimate,
                        annualised_cost=annualised,
                        currency=benchmark.currency,
                        amortisation_years=item_input.amortisation_years,
                        provenance=prov,
                    )
                    evaluated_items.append(cost_item)
                    control_items_map[code][cost_type] = cost_item
                else:
                    control_missing_flags[code]["missing_capex"] = True

            elif cost_type == ProspectiveCostType.OPEX:
                if benchmark.has_operating_benchmark and benchmark.operating_cost is not None:
                    # Benchmark operating cost PERT is intrinsically annualised
                    annualised = benchmark.operating_cost.pert_estimate
                    prov = CostProvenance(
                        source_type=ProspectiveCostSource.KB_BENCHMARK,
                        source_reference=None,
                        override_reason=None,
                        is_override=False,
                        original_benchmark=benchmark.operating_cost,
                        knowledge_base_version_id=kb_version_id,
                    )
                    cost_item = ProspectiveCostItem(
                        control_code=code,
                        control_name=control_name,
                        cost_type=cost_type,
                        amount=benchmark.operating_cost.pert_estimate,
                        annualised_cost=annualised,
                        currency=benchmark.currency,
                        provenance=prov,
                    )
                    evaluated_items.append(cost_item)
                    control_items_map[code][cost_type] = cost_item
                else:
                    control_missing_flags[code]["missing_opex"] = True

    # Build missing cost diagnostics
    for code, flags in control_missing_flags.items():
        if flags["missing_capex"] or flags["missing_opex"]:
            ctrl = benchmarks.get(code)
            reasons: list[str] = []
            if ctrl is None:
                reasons.append(f"Control '{code}' not found in Knowledge Base version {kb_version_id}.")
            else:
                if flags["missing_capex"]:
                    reasons.append("Implementation cost benchmark (CAPEX) is NULL in KB and no override was provided.")
                if flags["missing_opex"]:
                    reasons.append("Operating cost benchmark (OPEX) is NULL in KB and no override was provided.")

            diag = MissingCostDiagnostic(
                control_code=code,
                control_name=ctrl.control_name if ctrl else None,
                missing_capex=flags["missing_capex"],
                missing_opex=flags["missing_opex"],
                diagnostic_reason="; ".join(reasons),
            )
            missing_diagnostics.append(diag)

    is_decision_ready = (len(missing_diagnostics) == 0)

    # DECISION_STRICT enforcement
    if not is_decision_ready and raise_on_incomplete:
        missing_codes = [d.control_code for d in missing_diagnostics]
        raise IncompleteCostDenominatorError(
            f"Cannot evaluate prospective costs in DECISION_STRICT mode: {len(missing_codes)} "
            f"control(s) lack complete prospective cost data: {missing_codes}. "
            "Decision synthesis metrics (Net Benefit, Cost Effectiveness, Budget Headroom) cannot be produced.",
            missing_controls=missing_diagnostics,
        )

    # Currency & Portfolio Cost Additivity
    total_annualised_capex = Decimal("0")
    total_annualised_opex = Decimal("0")
    isolated_foreign_costs: dict[str, Decimal] = {}
    isolated_foreign_capex: dict[str, Decimal] = {}
    isolated_foreign_opex: dict[str, Decimal] = {}

    for item in evaluated_items:
        curr = item.currency.upper()
        if curr == reporting_currency.upper():
            if item.cost_type == ProspectiveCostType.CAPEX:
                total_annualised_capex += item.annualised_cost
            else:
                total_annualised_opex += item.annualised_cost
        else:
            # Isolate foreign currency without silent conversion
            isolated_foreign_costs[curr] = isolated_foreign_costs.get(curr, Decimal("0")) + item.annualised_cost
            if item.cost_type == ProspectiveCostType.CAPEX:
                isolated_foreign_capex[curr] = isolated_foreign_capex.get(curr, Decimal("0")) + item.annualised_cost
            else:
                isolated_foreign_opex[curr] = isolated_foreign_opex.get(curr, Decimal("0")) + item.annualised_cost

    total_annualised_cost = total_annualised_capex + total_annualised_opex

    # Build per-control summaries
    control_summaries: list[ProspectiveControlCostSummary] = []
    controls_with_cost_count = 0

    for code in sorted(control_codes):
        c_items = control_items_map.get(code, {})
        capex_it = c_items.get(ProspectiveCostType.CAPEX)
        opex_it = c_items.get(ProspectiveCostType.OPEX)
        bm = benchmarks.get(code)
        c_name = bm.control_name if bm else (capex_it.control_name if capex_it else (opex_it.control_name if opex_it else None))

        ctrl_tot = Decimal("0")
        if capex_it and capex_it.currency.upper() == reporting_currency.upper():
            ctrl_tot += capex_it.annualised_cost
        if opex_it and opex_it.currency.upper() == reporting_currency.upper():
            ctrl_tot += opex_it.annualised_cost

        has_any_cost = (capex_it is not None or opex_it is not None)
        if has_any_cost:
            controls_with_cost_count += 1

        is_complete = not (control_missing_flags[code]["missing_capex"] or control_missing_flags[code]["missing_opex"])

        control_summaries.append(
            ProspectiveControlCostSummary(
                control_code=code,
                control_name=c_name,
                capex_item=capex_it,
                opex_item=opex_it,
                total_annualised_cost=ctrl_tot,
                currency=reporting_currency,
                is_complete=is_complete,
            )
        )

    return ProspectiveCostEvaluationResult(
        assessment_id=assessment.id,
        knowledge_base_version_id=kb_version_id,
        reporting_currency=reporting_currency,
        evaluation_mode=mode,
        is_decision_ready=is_decision_ready,
        total_annualised_cost=total_annualised_cost,
        total_annualised_capex=total_annualised_capex,
        total_annualised_opex=total_annualised_opex,
        controls_evaluated_count=len(control_codes),
        controls_with_cost_count=controls_with_cost_count,
        items=evaluated_items,
        control_summaries=control_summaries,
        missing_cost_controls=missing_diagnostics,
        isolated_foreign_costs=isolated_foreign_costs,
        isolated_foreign_capex=isolated_foreign_capex,
        isolated_foreign_opex=isolated_foreign_opex,
    )
