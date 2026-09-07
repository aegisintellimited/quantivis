"""
Unit tests for QUAN-56 Control Contribution domain service (Slice 1).

Tests pure mathematical helpers, allocation invariants, domain aggregation,
LRU cache mechanics, negative marginal handling, and terminology guardrails.
No database or network connection required.
"""
from __future__ import annotations

import uuid
import pytest

from app.control_contribution import (
    FALLBACK_CATEGORY,
    aggregate_domains,
    calculate_eligible_marginal,
    calculate_programme_interaction,
    calculate_raw_marginal,
    calculate_relative_shares,
    clear_control_contribution_cache,
    determine_marginal_status,
    get_control_contribution_cache_info,
)
from app.schemas import (
    AssessmentControlContributionOut,
    ControlContributionDomainOut,
    ControlContributionItemOut,
)


def test_calculate_raw_marginal():
    """M_raw,i = EAL_without_control_i - EAL_full."""
    # Standard positive marginal (control reduces loss)
    assert calculate_raw_marginal(eal_without_control=120.0, eal_full=100.0) == 20.0
    # Zero marginal (no change)
    assert calculate_raw_marginal(eal_without_control=100.0, eal_full=100.0) == 0.0
    # Negative marginal (removing control modelled slightly lower loss)
    assert calculate_raw_marginal(eal_without_control=95.0, eal_full=100.0) == -5.0


def test_calculate_eligible_marginal():
    """M_eligible,i = max(0.0, M_raw,i)."""
    assert calculate_eligible_marginal(20.0) == 20.0
    assert calculate_eligible_marginal(0.0) == 0.0
    assert calculate_eligible_marginal(-15.5) == 0.0


def test_determine_marginal_status():
    """Validates status tags: positive, zero, negative, unimplemented."""
    assert determine_marginal_status(50.0, is_implemented=True) == "positive"
    assert determine_marginal_status(0.0, is_implemented=True) == "zero"
    assert determine_marginal_status(None, is_implemented=True) == "zero"
    assert determine_marginal_status(-10.0, is_implemented=True) == "negative"
    assert determine_marginal_status(50.0, is_implemented=False) == "unimplemented"
    assert determine_marginal_status(None, is_implemented=False) == "unimplemented"


def test_calculate_relative_shares_standard():
    """When positive eligible marginals exist, shares sum to 1.0 (100%)."""
    eligible = {
        "mfa": 60_000.0,
        "sat": 30_000.0,
        "edr": 10_000.0,
    }
    shares, sum_eligible = calculate_relative_shares(eligible)
    assert sum_eligible == 100_000.0
    assert shares is not None
    assert shares["mfa"] == 0.60
    assert shares["sat"] == 0.30
    assert shares["edr"] == 0.10
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-9)


def test_calculate_relative_shares_with_zero_or_negative():
    """Controls with 0 eligible impact receive 0.0 share; positive controls share 100%."""
    eligible = {
        "mfa": 80_000.0,
        "pam": 20_000.0,
        "backup": 0.0,  # e.g. from negative or zero raw marginal clamped to 0
    }
    shares, sum_eligible = calculate_relative_shares(eligible)
    assert sum_eligible == 100_000.0
    assert shares is not None
    assert shares["mfa"] == 0.80
    assert shares["pam"] == 0.20
    assert shares["backup"] == 0.0
    assert sum(shares.values()) == pytest.approx(1.0, abs=1e-9)


def test_calculate_relative_shares_division_by_zero_prevention():
    """When all eligible marginals are 0, shares return None without error."""
    eligible = {"mfa": 0.0, "edr": 0.0}
    shares, sum_eligible = calculate_relative_shares(eligible)
    assert sum_eligible == 0.0
    assert shares is None


def test_mathematical_allocation_identity():
    """
    Validates the fundamental ADR-019 identity:
        ΔEAL == SUM(M_eligible) + I_prog
    """
    delta_eal = 100_000_000.0
    sum_eligible = 35_000_000.0
    i_prog, s_prog = calculate_programme_interaction(delta_eal, sum_eligible)

    assert i_prog == 65_000_000.0
    assert s_prog == 0.65
    # Exact allocation identity verification
    assert (sum_eligible + i_prog) == pytest.approx(delta_eal, abs=1e-6)


def test_programme_interaction_single_control_edge_case():
    """
    Case B (Single Control):
    When exactly 1 control is active and accounts for all risk reduction,
    I_prog is 0.0 and s_prog is 0.0.
    """
    delta_eal = 50_000_000.0
    sum_eligible = 50_000_000.0
    i_prog, s_prog = calculate_programme_interaction(delta_eal, sum_eligible)
    assert i_prog == 0.0
    assert s_prog == 0.0
    assert (sum_eligible + i_prog) == delta_eal


def test_programme_interaction_zero_or_negative_delta_eal():
    """
    Cases G & H:
    When delta_eal <= 0, interaction metrics are None.
    """
    # ΔEAL == 0
    i_prog, s_prog = calculate_programme_interaction(0.0, 0.0)
    assert i_prog is None
    assert s_prog is None

    # ΔEAL < 0
    i_prog_neg, s_prog_neg = calculate_programme_interaction(-15_000_000.0, 0.0)
    assert i_prog_neg is None
    assert s_prog_neg is None


def test_negative_marginal_absorbed_into_interaction_residual():
    """
    Case D: Negative raw marginals are preserved in M_raw, clamped to 0 in M_eligible,
    and their numerical difference is absorbed into I_prog.
    """
    delta_eal = 100_000.0
    raw_marginals = {
        "mfa": 30_000.0,
        "edr": 10_000.0,
        "noisy_ctrl": -5_000.0,  # Negative raw marginal
    }
    eligible_marginals = {c: calculate_eligible_marginal(m) for c, m in raw_marginals.items()}
    assert eligible_marginals["noisy_ctrl"] == 0.0

    shares, sum_eligible = calculate_relative_shares(eligible_marginals)
    assert sum_eligible == 40_000.0
    assert shares["mfa"] == 0.75
    assert shares["edr"] == 0.25
    assert shares["noisy_ctrl"] == 0.0

    i_prog, s_prog = calculate_programme_interaction(delta_eal, sum_eligible)
    assert i_prog == 60_000.0  # Absorb difference between delta_eal and eligible sum
    assert sum_eligible + i_prog == delta_eal


def test_domain_aggregation_and_ordering():
    """
    Validates roll-up of controls into functional security domains (Control.category).
    Verifies that domain relative shares sum to 100% and domains sort descending by share.
    """
    controls = [
        ControlContributionItemOut(
            control_code="mfa",
            control_name="MFA",
            category="Identity & Access",
            maturity_level="intermediate",
            target_parameter="vulnerability",
            raw_marginal_contribution=40_000.0,
            eligible_marginal_contribution=40_000.0,
            relative_contribution_share=0.40,
            marginal_status="positive",
        ),
        ControlContributionItemOut(
            control_code="pam",
            control_name="PAM",
            category="Identity & Access",
            maturity_level="basic",
            target_parameter="vulnerability",
            raw_marginal_contribution=20_000.0,
            eligible_marginal_contribution=20_000.0,
            relative_contribution_share=0.20,
            marginal_status="positive",
        ),
        ControlContributionItemOut(
            control_code="edr",
            control_name="EDR",
            category="Detection & Response",
            maturity_level="intermediate",
            target_parameter="primary_loss_ml",
            raw_marginal_contribution=30_000.0,
            eligible_marginal_contribution=30_000.0,
            relative_contribution_share=0.30,
            marginal_status="positive",
        ),
        ControlContributionItemOut(
            control_code="general_ctrl",
            control_name="General Control",
            category="",  # empty category -> should fall back to FALLBACK_CATEGORY
            maturity_level="basic",
            target_parameter="vulnerability",
            raw_marginal_contribution=10_000.0,
            eligible_marginal_contribution=10_000.0,
            relative_contribution_share=0.10,
            marginal_status="positive",
        ),
        ControlContributionItemOut(
            control_code="unimplemented_ctrl",
            control_name="Unimplemented Control",
            category="Detection & Response",
            maturity_level="not_implemented",
            target_parameter="primary_loss_ml",
            raw_marginal_contribution=0.0,
            eligible_marginal_contribution=0.0,
            relative_contribution_share=0.0,
            marginal_status="unimplemented",
        ),
    ]

    domains = aggregate_domains(controls, sum_eligible=100_000.0, is_attribution_available=True)

    # 3 distinct domains: "Identity & Access", "Detection & Response", "General Security Controls"
    assert len(domains) == 3

    # Check top domain: "Identity & Access" has 40% + 20% = 60%
    top = domains[0]
    assert top.name == "Identity & Access"
    assert top.relative_contribution_share == pytest.approx(0.60, abs=1e-6)
    assert top.eligible_marginal_contribution == 60_000.0
    assert top.controls_count == 2

    # Second domain: "Detection & Response" has 30% + 0% = 30%
    second = domains[1]
    assert second.name == "Detection & Response"
    assert second.relative_contribution_share == pytest.approx(0.30, abs=1e-6)
    assert second.eligible_marginal_contribution == 30_000.0
    assert second.controls_count == 2  # 1 active + 1 unimplemented

    # Third domain: Fallback category has 10%
    third = domains[2]
    assert third.name == FALLBACK_CATEGORY
    assert third.relative_contribution_share == pytest.approx(0.10, abs=1e-6)
    assert third.controls_count == 1

    # Sum of domain relative shares is 100%
    total_domain_share = sum(d.relative_contribution_share for d in domains if d.relative_contribution_share)
    assert total_domain_share == pytest.approx(1.0, abs=1e-6)


def test_cache_clear_and_info():
    """Verifies that LRU cache helper functions operate without error."""
    clear_control_contribution_cache()
    info = get_control_contribution_cache_info()
    assert info.currsize == 0
    assert info.maxsize == 128


def test_pydantic_schema_serialization():
    """Verifies that AssessmentControlContributionOut serializes cleanly to dict/JSON."""
    out = AssessmentControlContributionOut(
        assessment_id=uuid.uuid4(),
        has_simulation=True,
        simulation_run_id=uuid.uuid4(),
        reporting_currency="NGN",
        attribution_status="available",
        attribution_reason=None,
        programme_delta_eal=100_000.0,
        sum_eligible_marginal_contributions=30_000.0,
        sum_raw_marginal_contributions=30_000.0,
        unallocated_programme_interaction_effect=70_000.0,
        unallocated_programme_interaction_share=0.70,
        domains=[
            ControlContributionDomainOut(
                name="Identity & Access",
                raw_marginal_contribution=30_000.0,
                eligible_marginal_contribution=30_000.0,
                relative_contribution_share=1.0,
                controls_count=1,
            )
        ],
        controls=[
            ControlContributionItemOut(
                control_code="mfa",
                control_name="Multi-Factor Authentication",
                category="Identity & Access",
                maturity_level="intermediate",
                target_parameter="vulnerability",
                raw_marginal_contribution=30_000.0,
                eligible_marginal_contribution=30_000.0,
                relative_contribution_share=1.0,
                marginal_status="positive",
            )
        ],
    )
    serialized = out.model_dump()
    assert serialized["attribution_status"] == "available"
    assert len(serialized["domains"]) == 1
    assert len(serialized["controls"]) == 1
    assert serialized["programme_delta_eal"] == 100_000.0


def test_terminology_guardrails_in_code():
    """
    Verifies that prohibited causal and financial claims are completely absent
    from the module docstring and schema definitions.
    """
    import app.control_contribution as cc

    source_code = open(cc.__file__).read().lower()

    prohibited_terms = [
        "money saved",
        "savings caused by",
        "caused the reduction",
        "proven synergy",
        "controls reinforcing each other",
        "controls working together to create",
        "defence-in-depth savings",
        "statistically negligible",
        "simulation noise",
        "within simulation variance",
    ]

    for term in prohibited_terms:
        # Check that prohibited term does not appear in logic or docstrings
        # (excluding explicit 'prohibited' negative statements)
        occurrences = source_code.count(term)
        # In docstrings we may say 'No claims of statistical significance...'
        # but the prohibited phrases themselves must never be asserted
        assert occurrences == 0, f"Prohibited terminology found in control_contribution.py: '{term}'"
