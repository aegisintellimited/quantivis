import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.schemas import AssessmentUpdateIn, AssessmentDetailOut, AssessmentSummaryOut


def test_valid_partial_payload_accepted():
    # Updating only annual_cyber_budget
    payload = {"annual_cyber_budget": 500000.0}
    schema = AssessmentUpdateIn.model_validate(payload)
    assert schema.annual_cyber_budget == Decimal("500000")

    # exclude_unset returns only what was provided
    dump = schema.model_dump(exclude_unset=True)
    assert dump == {"annual_cyber_budget": Decimal("500000")}
    assert "industry" not in dump
    assert "annual_revenue" not in dump


def test_omitted_fields_distinguishable_from_explicit_null():
    # Omitted payload
    empty_schema = AssessmentUpdateIn.model_validate({})
    assert empty_schema.model_fields_set == set()
    assert empty_schema.model_dump(exclude_unset=True) == {}
    assert "annual_cyber_budget" not in empty_schema.model_dump(exclude_unset=True)

    # Explicit null payload
    null_schema = AssessmentUpdateIn.model_validate({"annual_cyber_budget": None})
    assert "annual_cyber_budget" in null_schema.model_fields_set
    assert null_schema.model_dump(exclude_unset=True) == {"annual_cyber_budget": None}
    assert null_schema.annual_cyber_budget is None


def test_explicit_null_follows_nullability_rules():
    # All 13 profile & scale fields are nullable in DB and accept explicit None
    all_null_payload = {
        "industry": None,
        "country": None,
        "annual_revenue": None,
        "employees": None,
        "customer_count": None,
        "business_units": None,
        "cloud_providers": None,
        "critical_applications": None,
        "critical_third_parties": None,
        "regulatory_frameworks": None,
        "avg_revenue_per_day": None,
        "max_tolerable_outage_hours": None,
        "annual_cyber_budget": None,
    }
    schema = AssessmentUpdateIn.model_validate(all_null_payload)
    dump = schema.model_dump(exclude_unset=True)
    assert len(dump) == 13
    for k, v in dump.items():
        assert v is None, f"Expected None for {k}"


def test_invalid_negative_values_rejected():
    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"annual_cyber_budget": -100})
    assert "greater than or equal to 0" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"annual_revenue": -1})
    assert "greater than or equal to 0" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"avg_revenue_per_day": -0.01})
    assert "greater than or equal to 0" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"max_tolerable_outage_hours": -5})
    assert "greater than or equal to 0" in str(exc.value)


def test_employees_and_customer_constraints_enforced():
    # employees >= 1
    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"employees": 0})
    assert "greater than or equal to 1" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"employees": -1})
    assert "greater than or equal to 1" in str(exc.value)

    valid_emp = AssessmentUpdateIn.model_validate({"employees": 1})
    assert valid_emp.employees == 1

    # customer_count >= 0
    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"customer_count": -1})
    assert "greater than or equal to 0" in str(exc.value)

    valid_cust = AssessmentUpdateIn.model_validate({"customer_count": 0})
    assert valid_cust.customer_count == 0


def test_string_limits_enforced():
    # max_length=255 for industry and country
    valid_str = "a" * 255
    valid_schema = AssessmentUpdateIn.model_validate({
        "industry": valid_str,
        "country": valid_str,
    })
    assert valid_schema.industry == valid_str
    assert valid_schema.country == valid_str

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"industry": "a" * 256})
    assert "at most 255 characters" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        AssessmentUpdateIn.model_validate({"country": "b" * 256})
    assert "at most 255 characters" in str(exc.value)


def test_assessment_detail_out_contains_approved_fields():
    now = datetime.now(timezone.utc)
    assessment_id = uuid.uuid4()
    org_id = uuid.uuid4()
    kb_id = uuid.uuid4()

    detail = AssessmentDetailOut(
        id=assessment_id,
        organisation_id=org_id,
        organisation_name="Apex Bank PLC",
        knowledge_base_version_id=kb_id,
        status="approved",
        industry="Financial Services",
        country="Nigeria",
        annual_revenue=Decimal("15000000000"),
        employees=1200,
        customer_count=500000,
        business_units="Retail, Corporate",
        cloud_providers="AWS, Azure",
        critical_applications="Core Banking",
        critical_third_parties="Switching Provider",
        regulatory_frameworks="NDPA, CBN Guidelines",
        avg_revenue_per_day=Decimal("41000000"),
        max_tolerable_outage_hours=Decimal("4"),
        annual_cyber_budget=Decimal("750000000"),
        created_at=now,
        updated_at=now,
        reviewed_by_name="Ada Lovelace",
        reviewed_at=now,
    )
    data = detail.model_dump()
    assert data["id"] == assessment_id
    assert data["organisation_id"] == org_id
    assert data["organisation_name"] == "Apex Bank PLC"
    assert data["knowledge_base_version_id"] == kb_id
    assert data["status"] == "approved"
    assert data["annual_cyber_budget"] == Decimal("750000000")
    assert data["reviewed_by_name"] == "Ada Lovelace"
    assert data["reviewed_at"] == now


def test_internal_review_notes_are_not_exposed():
    # AssessmentDetailOut must NOT define any review notes fields
    field_names = set(AssessmentDetailOut.model_fields.keys())
    assert "notes" not in field_names
    assert "review_notes" not in field_names
    assert "internal_notes" not in field_names
    assert "comments" not in field_names

    # Extra attributes on underlying object must not leak into model_dump
    class MockReviewRecord:
        id = uuid.uuid4()
        organisation_id = uuid.uuid4()
        knowledge_base_version_id = uuid.uuid4()
        status = "approved"
        industry = "Banking"
        country = "Nigeria"
        annual_revenue = Decimal("1000000")
        employees = 100
        customer_count = 10000
        business_units = "HQ"
        cloud_providers = "AWS"
        critical_applications = "Portal"
        critical_third_parties = "Vendor"
        regulatory_frameworks = "CBN"
        avg_revenue_per_day = Decimal("2700")
        max_tolerable_outage_hours = Decimal("8")
        annual_cyber_budget = Decimal("50000")
        created_at = datetime.now(timezone.utc)
        updated_at = datetime.now(timezone.utc)
        notes = "TOP SECRET internal audit notes - DO NOT EXPOSE"
        review_notes = "Confidential reviewer deliberations"

    detail = AssessmentDetailOut.model_validate(MockReviewRecord(), from_attributes=True)
    dumped = detail.model_dump()
    assert "notes" not in dumped
    assert "review_notes" not in dumped
    assert "TOP SECRET" not in str(dumped)


def test_assessment_summary_out_includes_annual_cyber_budget():
    summary = AssessmentSummaryOut(
        id=uuid.uuid4(),
        status="approved",
        created_at=datetime.now(timezone.utc),
        annual_cyber_budget=Decimal("500000000"),
    )
    assert summary.annual_cyber_budget == Decimal("500000000")
