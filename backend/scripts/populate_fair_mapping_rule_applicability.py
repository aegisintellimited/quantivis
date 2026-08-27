"""
Populate fair_mapping_rule_applicability (QUAN-13 Phase 3), the join table
added empty by migration 0004.

Source: the resolved control -> scenario map from the QUAN-13
applicability investigation (2026-08-27), transcribed directly from the
"Applicable scenarios" lines now in docs/fair_mapping_rules_final_v2.md
(added by commit 72a0eea). Hardcoded here, not parsed from the markdown
at runtime -- deliberate, per the explicit instruction that this must not
become a runtime dependency on parsing that document.

4 controls (mfa, security_awareness_training, offline_immutable_backups,
edr) trace directly to text already in the document. 6 controls (pam,
waf, siem, mdr, secure_email_gateway, incident_response_plan) are tagged
"modelling_judgment" on FairMappingRule.basis -- decided separately by
Oluleke, not derived from the cited research. This script does not care
about that distinction (it populates applicability rows regardless of
basis); the distinction is visible via FairMappingRule.basis, already
populated by migration 0004.

Every control's 4 maturity-level rows (not_implemented/basic/
intermediate/advanced) share the same scenario applicability -- maturity
affects adjustment_value, not which scenarios the rule targets.

Companion script, not folded into seed_knowledge_base_v1.py: same
reasoning as populate_risk_model_baselines.py -- this is a population
step on tables that already exist and are already seeded, run once,
separately gated (QUAN-13 Phase 3 vs. QUAN-10's Phase-1 seed).

Idempotent: refuses to run if fair_mapping_rule_applicability already
has any rows.

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.populate_fair_mapping_rule_applicability
"""
from __future__ import annotations

from app.database import SessionLocal
from app.knowledge_models import FairMappingRule, FairMappingRuleApplicability, RiskModel

ALL_SCENARIOS = [
    "vendor_data_breach",
    "core_banking_outage",
    "ransomware",
    "insider_fraud",
    "ddos",
    "third_party_api_compromise",
    "owasp_vulnerability",
    "bec_payment_fraud",
]

# control_code -> applicable risk_models.code list. Resolved 2026-08-27
# (Step 2 of the QUAN-13 applicability investigation); see
# docs/fair_mapping_rules_final_v2.md for the per-control citation of
# where each list comes from.
APPLICABILITY_MAP: dict[str, list[str]] = {
    "mfa": ["bec_payment_fraud", "ransomware", "third_party_api_compromise"],
    "security_awareness_training": ["bec_payment_fraud", "ransomware"],
    "offline_immutable_backups": ["ransomware"],
    "pam": ["ransomware", "insider_fraud", "third_party_api_compromise"],
    "edr": ALL_SCENARIOS,
    "siem": ALL_SCENARIOS,
    "mdr": ALL_SCENARIOS,
    "waf": ["owasp_vulnerability"],
    "secure_email_gateway": ["bec_payment_fraud", "ransomware"],
    "incident_response_plan": ALL_SCENARIOS,
}

EXPECTED_TOTAL_ROWS = 176  # sum(4 maturity rows * len(scenarios)) per control, verified by hand in Step 2


def populate(db) -> None:
    already_populated = db.query(FairMappingRuleApplicability).first()
    if already_populated is not None:
        raise RuntimeError(
            "fair_mapping_rule_applicability already has rows -- refusing to "
            "populate again. Clear the table manually first if a genuine "
            "repopulation is intended."
        )

    rules = db.query(FairMappingRule).all()
    if len(rules) != 40:
        raise RuntimeError(f"expected 40 fair_mapping_rules rows, got {len(rules)}")

    risk_models = db.query(RiskModel).all()
    if len(risk_models) != 8:
        raise RuntimeError(f"expected 8 risk_models rows, got {len(risk_models)}")
    risk_model_by_code = {rm.code: rm for rm in risk_models}

    if set(APPLICABILITY_MAP) != {r.control_code for r in rules}:
        raise RuntimeError(
            f"APPLICABILITY_MAP control_codes {sorted(APPLICABILITY_MAP)} do not "
            f"match fair_mapping_rules control_codes {sorted({r.control_code for r in rules})}"
        )

    created = 0
    for rule in rules:
        scenario_codes = APPLICABILITY_MAP[rule.control_code]
        for code in scenario_codes:
            risk_model = risk_model_by_code.get(code)
            if risk_model is None:
                raise RuntimeError(f"APPLICABILITY_MAP references unknown risk_models.code {code!r}")
            db.add(FairMappingRuleApplicability(fair_mapping_rule_id=rule.id, risk_model_id=risk_model.id))
            created += 1

    if created != EXPECTED_TOTAL_ROWS:
        raise RuntimeError(f"expected to create {EXPECTED_TOTAL_ROWS} rows, computed {created} -- aborting before commit")

    db.commit()
    print(f"Populated fair_mapping_rule_applicability with {created} rows.")


def main():
    db = SessionLocal()
    try:
        populate(db)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
