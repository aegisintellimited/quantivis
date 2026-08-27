"""
Seed Knowledge Base v1.0 (QUAN-10).

Sources:
- risk_models, cascade_rule_defaults, correlation_defaults: read directly
  from legacy-engine/Cyber_Loss_Model_fixed.xlsx via the verified legacy
  reader functions (read_scenarios, read_cascade_rules,
  read_correlation_matrix) -- NOT a second, independent Excel-reading
  implementation. Uses the same post-QUAN-30/31/34 fixed engine already
  committed at legacy-engine/cyber_loss_monte_carlo_finalv5.py, so this
  script cannot reintroduce that bug class by re-deriving row offsets on
  its own.
- controls, fair_mapping_rules: transcribed from
  docs/fair_mapping_rules_final_v2.md (QUAN-11, finalized 2026-08-27,
  Backups table corrected back to draft v1's original cited single
  values -- see that doc's "Corrections applied" item 5).

cascade_rule_defaults / correlation_defaults store the workbook's single
calibrated reference value as a degenerate point anchor: min == max.
Resolved methodology (QUAN-10): these are a single reference-calibration
anchor from one validated historical reference workbook, NOT an
industry-benchmarked empirical range (ADR-004's structure/magnitude
split). Confirmed safe to represent this way before writing this script:
no schema CHECK constraint requires min < max (backend/app/knowledge_
models.py, backend/alembic/versions/0002_m3_schema.py), and nothing in
quantivis_core samples a distribution from these two columns -- the
simulation always consumes a single calibrated point value
(quantivis_core.types.CascadeRule.uplift / a correlation matrix of point
coefficients), never these KB-level min/max columns directly. To be
widened once real multi-organisation calibration data exists.

fair_mapping_rules.control_code is a plain string column, not a
database-enforced foreign key (see FairMappingRule in knowledge_models.py)
-- referential correctness against controls.code is this script's and
the verification script's responsibility, not the database's.

Idempotent: refuses to run if a KnowledgeBaseVersion with label "v1.0"
already exists, to avoid accidental duplicate seeding.

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.seed_knowledge_base_v1
"""
from __future__ import annotations

import importlib.util
import pathlib

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.knowledge_models import (
    CascadeRuleDefault,
    Control,
    CorrelationDefault,
    FairMappingRule,
    KnowledgeBaseVersion,
    RiskModel,
)

# --- legacy-engine / workbook loader: dual path, same pattern quantivis_core's
# tests use, since legacy-engine/ is bind-mounted at /legacy-engine inside the
# backend container but reachable via a repo-relative path on the host. ---

LEGACY_ENGINE_CANDIDATES = [
    pathlib.Path("/legacy-engine/cyber_loss_monte_carlo_finalv5.py"),
    pathlib.Path(__file__).resolve().parents[2] / "legacy-engine" / "cyber_loss_monte_carlo_finalv5.py",
]
WORKBOOK_CANDIDATES = [
    pathlib.Path("/legacy-engine/Cyber_Loss_Model_fixed.xlsx"),
    pathlib.Path(__file__).resolve().parents[2] / "legacy-engine" / "Cyber_Loss_Model_fixed.xlsx",
]


def _find(candidates):
    for c in candidates:
        if c.exists():
            return c
    return None


def _load_legacy_engine():
    path = _find(LEGACY_ENGINE_CANDIDATES)
    if path is None:
        raise FileNotFoundError(f"legacy-engine not found at any of {LEGACY_ENGINE_CANDIDATES}")
    spec = importlib.util.spec_from_file_location("legacy_engine", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Scenario code slugs, approved (QUAN-10). Order matches the workbook's row
# order exactly, as returned by read_scenarios() -- this IS the ordering
# contract (QUAN-5), not a separate thing to keep in sync by hand.
SCENARIO_CODES = [
    "vendor_data_breach",
    "core_banking_outage",
    "ransomware",
    "insider_fraud",
    "ddos",
    "third_party_api_compromise",
    "owasp_vulnerability",
    "bec_payment_fraud",
]

# Transcribed from docs/fair_mapping_rules_final_v2.md. Typical implementation/
# operating cost ranges are deliberately left NULL: that document does not
# specify industry-typical cost benchmarks for these controls, and inventing
# cost figures here would be exactly the fabricated-precision this process
# exists to avoid.
CONTROLS = [
    dict(code="mfa", name="Multi-Factor Authentication", category="Identity & Access",
         description="Multi-factor authentication for user and admin accounts."),
    dict(code="security_awareness_training", name="Security Awareness Training", category="Human Layer",
         description="Ongoing phishing simulation and security awareness training."),
    dict(code="offline_immutable_backups", name="Offline / Immutable Backups", category="Data Protection",
         description="Offline or immutable backup infrastructure, tested recovery."),
    dict(code="pam", name="Privileged Access Management", category="Identity & Access",
         description="Privileged credential vaulting, session recording, and rotation."),
    dict(code="edr", name="Endpoint Detection & Response", category="Detection & Response",
         description="Endpoint detection and response / extended detection and response."),
    dict(code="siem", name="SIEM", category="Detection & Response",
         description="Security information and event management, log aggregation and correlation."),
    dict(code="mdr", name="Managed Detection & Response", category="Detection & Response",
         description="Outsourced 24x7 monitoring, threat hunting, and containment."),
    dict(code="waf", name="Web Application Firewall", category="Application Security",
         description="Web application and API protection (WAF/WAAP)."),
    dict(code="secure_email_gateway", name="Secure Email Gateway", category="Email Security",
         description="Inbound email filtering, sandboxing, and post-delivery threat removal."),
    dict(code="incident_response_plan", name="Incident Response Plan", category="Governance & Response",
         description="Documented, tested incident response plan and retainer."),
]

# (control_code, maturity_level, target_parameter, adjustment_value, rationale, source_citation)
# Backups basic/intermediate/advanced use 0.90/0.55/0.25 -- draft v1's
# original, individually-cited single values -- NOT final_v2's accidental
# range widening (0.85-0.90/0.45-0.55/0.20-0.25), which traced to no new
# evidence and has no home in this schema's single-value adjustment_value
# column. See docs/fair_mapping_rules_final_v2.md's "Corrections applied"
# item 5 and QUAN-10.
FAIR_MAPPING_RULES = [
    ("mfa", "not_implemented", "vulnerability", 1.00,
     "Baseline: no MFA in place, Vulnerability unadjusted from the calibrated Scenario Input value.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("mfa", "basic", "vulnerability", 0.25,
     "Traceable to Google/NYU/UCSD 2019 study: 76% of targeted (SMS-based) account-takeover attempts blocked (1 - 0.76 ~= 0.25 residual).",
     'Thomas & Moscicki, Google Security Blog, "New Research: How Effective is Basic Account Hygiene at Preventing Hijacking" (2019)'),
    ("mfa", "intermediate", "vulnerability", 0.15,
     "Between the targeted-attack figure and the phishing-resistant tier.",
     "Jerkovic et al., arXiv:2305.00945 (2023)"),
    ("mfa", "advanced", "vulnerability", 0.02,
     "Anchored to Jerkovic et al. 98.56-99.22% peer-reviewed figure, held at 98% for margin.",
     "Jerkovic et al., arXiv:2305.00945 (2023)"),

    ("security_awareness_training", "not_implemented", "vulnerability", 1.00,
     "Baseline: no training programme, Vulnerability unadjusted (33.1% phish-prone rate).",
     "docs/fair_mapping_rules_final_v2.md"),
    ("security_awareness_training", "basic", "vulnerability", 0.60,
     "Weaker than a sustained program -- one-off annual training only.",
     'KnowBe4, "2025 Phishing by Industry Benchmarking Report"'),
    ("security_awareness_training", "intermediate", "vulnerability", 0.35,
     "Between the 90-day and 12-month benchmark points.",
     'KnowBe4, "2025 Phishing by Industry Benchmarking Report"'),
    ("security_awareness_training", "advanced", "vulnerability", 0.28,
     "Anchored to Proofpoint's actual reported 9.3% overall failure rate (down from 10% baseline in 2022), not the uncorroborated 4.6% figure.",
     'Proofpoint, "2024 State of the Phish" (9.3% figure, corrected)'),

    ("offline_immutable_backups", "not_implemented", "primary_loss_ml", 1.00,
     "Baseline: no backup resilience programme, Primary Loss Magnitude unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("offline_immutable_backups", "basic", "primary_loss_ml", 0.90,
     "Minimal protection, matches the ~76-96% backup-compromise rate profile. Reverted to draft v1's original cited value.",
     'Sophos, "The State of Ransomware 2025/2026"'),
    ("offline_immutable_backups", "intermediate", "primary_loss_ml", 0.55,
     "Genuine isolation from primary compromise. Reverted to draft v1's original cited value.",
     'Sophos, "The State of Ransomware 2025/2026"'),
    ("offline_immutable_backups", "advanced", "primary_loss_ml", 0.25,
     "Anchored to Sophos and Veeam's independently-converging ~8x cost-ratio finding (median $375K intact vs. $3M compromised). Reverted to draft v1's original cited value.",
     'Sophos, "The State of Ransomware 2025/2026"; Veeam, "2024 Ransomware Trends Report"'),

    ("pam", "not_implemented", "vulnerability", 1.00,
     "Baseline: standing privileges, no PAM controls, Vulnerability unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("pam", "basic", "vulnerability", 0.75,
     "Stops casual misuse, not active credential-dumping attackers.",
     'Gartner, "Magic Quadrant for Privileged Access Management" (2023)'),
    ("pam", "intermediate", "vulnerability", 0.40,
     "Meaningfully hinders lateral movement.",
     'Gartner, "Magic Quadrant for Privileged Access Management" (2023)'),
    ("pam", "advanced", "vulnerability", 0.15,
     "Inferred from general privilege-escalation-reduction trends -- Gartner's PAM Magic Quadrant and Forrester's Wave for Privileged Identity Management are real, current vendor-positioning reports, not sources of this specific percentage; treated as a calibrated estimate, not a directly measured figure.",
     'Gartner, "Magic Quadrant for Privileged Access Management" (2023); Forrester, "The Forrester Wave: Privileged Identity Management, Q4 2023"; BeyondTrust, "2024 Microsoft Vulnerabilities Report"'),

    ("edr", "not_implemented", "primary_loss_ml", 1.00,
     "Baseline: >200-day dwell time cohort, Primary Loss Magnitude unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("edr", "basic", "primary_loss_ml", 0.85,
     "Minor dwell-time reduction from legacy AV plus basic alerting.",
     'IBM, "Cost of a Data Breach Report 2025"'),
    ("edr", "intermediate", "primary_loss_ml", 0.65,
     "Shifts more incidents into the faster-containment bracket.",
     'IBM, "Cost of a Data Breach Report 2025"'),
    ("edr", "advanced", "primary_loss_ml", 0.45,
     "Anchored to IBM's cost delta between <200-day and >200-day containment ($3.61M vs $5.49M).",
     'IBM, "Cost of a Data Breach Report 2025" (corrected from 2024)'),

    ("siem", "not_implemented", "primary_loss_ml", 1.00,
     "Baseline: no centralized visibility, Primary Loss Magnitude unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("siem", "basic", "primary_loss_ml", 0.90,
     "Inferred from general alert-fatigue findings -- SANS' 2023 SOC Survey is a real, substantial annual report, but no available source confirms a specific quantitative figure for minimal reduction due to alert fatigue; treated as a calibrated estimate.",
     'SANS Institute, "2023 SOC Survey"'),
    ("siem", "intermediate", "primary_loss_ml", 0.75,
     "Anchored to IBM's detection-speed cost data.",
     'IBM, "Cost of a Data Breach Report 2025"'),
    ("siem", "advanced", "primary_loss_ml", 0.55,
     "Same IBM anchor, attributed proportionally to SIEM's contribution within broader security AI and automation savings.",
     'IBM, "Cost of a Data Breach Report 2025" (corrected year)'),

    ("mdr", "not_implemented", "primary_loss_ml", 1.00,
     "Baseline: internal 8x5 coverage only, Primary Loss Magnitude unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("mdr", "basic", "primary_loss_ml", 0.75,
     "Out-of-hours attacks still land largely unmitigated under 8x5 managed monitoring.",
     'CrowdStrike, "2024 Global Threat Report"'),
    ("mdr", "intermediate", "primary_loss_ml", 0.50,
     "Cuts out-of-hours dwell time directly with 24x7 monitoring.",
     'CrowdStrike, "2024 Global Threat Report"'),
    ("mdr", "advanced", "primary_loss_ml", 0.35,
     "CrowdStrike's confirmed-real breakout-time data (62-min avg 2024) supports the directional case; specific multiplier is inferred, not a literal quote from the report.",
     'CrowdStrike, "2024 Global Threat Report"; IBM, "Cost of a Data Breach Report 2025" (corrected year)'),

    ("waf", "not_implemented", "vulnerability", 1.00,
     "Baseline: unprotected application layer, Vulnerability unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("waf", "basic", "vulnerability", 0.70,
     "Blocks known/noisy exploits only (signature-based).",
     'Verizon, "2024 Data Breach Investigations Report"'),
    ("waf", "intermediate", "vulnerability", 0.40,
     "Mitigates most automated/basic targeted attacks (behavioral + managed rules).",
     'F5 Labs, "2023 Application Protection Report"'),
    ("waf", "advanced", "vulnerability", 0.15,
     "DBIR measures attack frequency/success broadly; translated to a vulnerability multiplier as a calibrated estimate.",
     'Verizon, "2024 Data Breach Investigations Report"; F5 Labs, "2023 Application Protection Report"'),

    ("secure_email_gateway", "not_implemented", "tef", 1.00,
     "Baseline: everything reaches the inbox, Threat Event Frequency unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("secure_email_gateway", "basic", "tef", 0.50,
     "Drops bulk unsophisticated volume via spam filtering and SPF.",
     'Proofpoint, "2024 State of the Phish"'),
    ("secure_email_gateway", "intermediate", "tef", 0.15,
     "Stops most commodity malware via DMARC, sandboxing, and URL rewriting.",
     'Gartner, "Market Guide for Email Security" (2023)'),
    ("secure_email_gateway", "advanced", "tef", 0.05,
     "Maps blocking efficacy directly to reduced user-facing threat events (ICES, behavioral AI, post-delivery clawback).",
     'Proofpoint, "2024 State of the Phish"; Gartner, "Market Guide for Email Security" (2023)'),

    ("incident_response_plan", "not_implemented", "primary_loss_ml", 1.00,
     "Baseline: ad-hoc response, Primary Loss Magnitude unadjusted.",
     "docs/fair_mapping_rules_final_v2.md"),
    ("incident_response_plan", "basic", "primary_loss_ml", 0.90,
     "Marginal improvement -- documented but untested processes fail under real pressure.",
     'IBM, "Cost of a Data Breach Report 2025"'),
    ("incident_response_plan", "intermediate", "primary_loss_ml", 0.70,
     "Meaningful containment-time reduction from annual tabletop exercises.",
     'IBM, "Cost of a Data Breach Report 2025"'),
    ("incident_response_plan", "advanced", "primary_loss_ml", 0.50,
     "Directly anchored: IBM reports organisations with high IR readiness save $2.66M vs. low readiness.",
     'IBM, "Cost of a Data Breach Report 2025" (corrected from 2024)'),
]


def seed(db: Session) -> None:
    existing = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == "v1.0").first()
    if existing is not None:
        raise RuntimeError(
            "KnowledgeBaseVersion 'v1.0' already exists -- refusing to reseed. "
            "Delete it manually first if a genuine reseed is intended."
        )

    legacy = _load_legacy_engine()
    workbook_path = _find(WORKBOOK_CANDIDATES)
    if workbook_path is None:
        raise FileNotFoundError(f"reference workbook not found at any of {WORKBOOK_CANDIDATES}")
    from openpyxl import load_workbook
    wb = load_workbook(workbook_path, data_only=True)

    scenarios = legacy.read_scenarios(wb["Scenario Inputs"])
    scenario_names = [s["name"] for s in scenarios]
    if len(scenarios) != 8:
        raise RuntimeError(f"expected 8 scenarios from the reference workbook, got {len(scenarios)}")

    cascade_rules = legacy.read_cascade_rules(wb, scenario_names)
    if len(cascade_rules) != 4:
        raise RuntimeError(f"expected 4 cascade rules from the reference workbook, got {len(cascade_rules)}")

    correlation_matrix = legacy.read_correlation_matrix(wb, scenario_names)

    kb_version = KnowledgeBaseVersion(
        label="v1.0",
        is_current=True,
        changelog=(
            "Initial Knowledge Base: 8 reference risk scenarios (sequence_number "
            "preserved from the fixed reference workbook's row order), cascade and "
            "correlation defaults sourced from the same workbook as single "
            "reference-calibration point anchors (min == max, not industry-"
            "benchmarked empirical ranges), 10-control catalogue, and "
            "fair_mapping_rules per docs/fair_mapping_rules_final_v2.md (QUAN-11)."
        ),
    )
    db.add(kb_version)
    db.flush()

    # --- risk_models ---
    risk_model_by_name = {}
    for i, (name, code) in enumerate(zip(scenario_names, SCENARIO_CODES), start=1):
        rm = RiskModel(
            knowledge_base_version_id=kb_version.id,
            code=code,
            name=name,
            sequence_number=i,
        )
        db.add(rm)
        risk_model_by_name[name] = rm
    db.flush()

    # --- cascade_rule_defaults: min == max point anchor, see module docstring ---
    for i, rule in enumerate(cascade_rules, start=1):
        trigger_rm = risk_model_by_name[rule["trigger"]]
        affected_rm = risk_model_by_name[rule["affected"]]
        db.add(CascadeRuleDefault(
            knowledge_base_version_id=kb_version.id,
            trigger_risk_model_id=trigger_rm.id,
            affected_risk_model_id=affected_rm.id,
            default_uplift_min=rule["uplift"],
            default_uplift_max=rule["uplift"],
            sequence_number=i,
        ))

    # --- correlation_defaults: min == max point anchor, see module docstring ---
    n = len(scenario_names)
    for i in range(n):
        for j in range(i + 1, n):
            coeff = float(correlation_matrix[i][j])
            if abs(coeff) < 1e-9:
                continue
            db.add(CorrelationDefault(
                knowledge_base_version_id=kb_version.id,
                risk_model_a_id=risk_model_by_name[scenario_names[i]].id,
                risk_model_b_id=risk_model_by_name[scenario_names[j]].id,
                default_coefficient_min=coeff,
                default_coefficient_max=coeff,
            ))

    # --- controls ---
    for c in CONTROLS:
        db.add(Control(
            knowledge_base_version_id=kb_version.id,
            code=c["code"],
            name=c["name"],
            description=c["description"],
            category=c["category"],
        ))
    db.flush()

    # --- fair_mapping_rules ---
    for control_code, maturity_level, target_parameter, adjustment_value, rationale, source_citation in FAIR_MAPPING_RULES:
        db.add(FairMappingRule(
            knowledge_base_version_id=kb_version.id,
            control_code=control_code,
            maturity_level=maturity_level,
            target_parameter=target_parameter,
            adjustment_type="multiplier",
            adjustment_value=adjustment_value,
            rationale=rationale,
            source_citation=source_citation,
        ))

    db.commit()
    print(
        f"Seeded Knowledge Base v1.0 (id={kb_version.id}): "
        f"{len(scenario_names)} risk_models, {len(cascade_rules)} cascade_rule_defaults, "
        f"{len(CONTROLS)} controls, {len(FAIR_MAPPING_RULES)} fair_mapping_rules."
    )


def main():
    db = SessionLocal()
    try:
        seed(db)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
