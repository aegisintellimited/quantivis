"""
Verify the Knowledge Base v1.0 seed (QUAN-10) against the real PostgreSQL
database. Prints an explicit PASS/FAIL per check and exits 1 on any
failure -- no check is allowed to silently pass by omission.

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.verify_knowledge_base_v1
"""
from __future__ import annotations

import json
import pathlib
import sys

from sqlalchemy import text

from app.database import SessionLocal
from app.knowledge_models import (
    CascadeRuleDefault,
    Control,
    CorrelationDefault,
    FairMappingRule,
    KnowledgeBaseVersion,
    RiskModel,
)
from scripts.seed_knowledge_base_v1 import CONTROLS, FAIR_MAPPING_RULES, SCENARIO_CODES

GOLDEN_MASTER_SUMMARY = (
    pathlib.Path(__file__).resolve().parents[1]
    / "tests" / "fixtures" / "golden_master" / "golden_master_v4_seed42_trials10000_summary.json"
)

PLACEHOLDER_STRINGS = {"tbd", "todo", "n/a - placeholder", "placeholder", "xxx"}

failures = []


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}" + (f" -- {detail}" if detail else ""))
    if not condition:
        failures.append((label, detail))
    return condition


def main():
    db = SessionLocal()
    try:
        with open(GOLDEN_MASTER_SUMMARY) as f:
            expected_scenario_names = json.load(f)["scenario_names"]

        print("=" * 70)
        print("1. risk_models")
        print("=" * 70)
        risk_models = db.query(RiskModel).order_by(RiskModel.sequence_number).all()
        check("risk_models count == 8", len(risk_models) == 8, f"actual: {len(risk_models)}")
        actual_names = [rm.name for rm in risk_models]
        check(
            "risk_models order matches golden-master scenario_names, index for index",
            actual_names == expected_scenario_names,
            f"actual: {actual_names}\n         expected: {expected_scenario_names}",
        )
        actual_codes = [rm.code for rm in risk_models]
        check(
            "risk_models codes match the approved list, in order",
            actual_codes == SCENARIO_CODES,
            f"actual: {actual_codes}",
        )
        check(
            "risk_models sequence_number is 1..8 in order",
            [rm.sequence_number for rm in risk_models] == list(range(1, 9)),
            f"actual: {[rm.sequence_number for rm in risk_models]}",
        )

        print()
        print("=" * 70)
        print("2. controls")
        print("=" * 70)
        controls = db.query(Control).order_by(Control.code).all()
        check("controls count == 10", len(controls) == 10, f"actual: {len(controls)}")
        expected_codes = sorted(c["code"] for c in CONTROLS)
        actual_control_codes = sorted(c.code for c in controls)
        check(
            "controls codes match the expected 10",
            actual_control_codes == expected_codes,
            f"actual: {actual_control_codes}",
        )

        print()
        print("=" * 70)
        print("3. fair_mapping_rules")
        print("=" * 70)
        rules = db.query(FairMappingRule).all()
        check(
            "fair_mapping_rules count matches the finalized mapping document",
            len(rules) == len(FAIR_MAPPING_RULES),
            f"actual: {len(rules)}, expected: {len(FAIR_MAPPING_RULES)}",
        )
        null_or_empty_rationale = [r.id for r in rules if not r.rationale or not r.rationale.strip()]
        check("every fair_mapping_rules row has non-null, non-empty rationale", not null_or_empty_rationale, f"offending ids: {null_or_empty_rationale}")
        null_or_empty_citation = [r.id for r in rules if not r.source_citation or not r.source_citation.strip()]
        check("every fair_mapping_rules row has non-null, non-empty source_citation", not null_or_empty_citation, f"offending ids: {null_or_empty_citation}")
        placeholder_hits = [
            r.id for r in rules
            if r.source_citation.strip().lower() in PLACEHOLDER_STRINGS
            or r.rationale.strip().lower() in PLACEHOLDER_STRINGS
        ]
        check("no fair_mapping_rules row uses an obvious placeholder (TBD etc.)", not placeholder_hits, f"offending ids: {placeholder_hits}")
        control_codes_set = {c.code for c in controls}
        bad_fk = [r.id for r in rules if r.control_code not in control_codes_set]
        check("every fair_mapping_rules.control_code resolves to an existing control", not bad_fk, f"offending ids: {bad_fk}")

        print()
        print("=" * 70)
        print("4. cascade_rule_defaults")
        print("=" * 70)
        cascades = db.query(CascadeRuleDefault).order_by(CascadeRuleDefault.sequence_number).all()
        check("cascade_rule_defaults count == 4", len(cascades) == 4, f"actual: {len(cascades)}")
        risk_model_by_id = {rm.id: rm for rm in risk_models}
        ransomware_to_core_banking = None
        for c in cascades:
            trig = risk_model_by_id[c.trigger_risk_model_id]
            aff = risk_model_by_id[c.affected_risk_model_id]
            if trig.code == "ransomware" and aff.code == "core_banking_outage":
                ransomware_to_core_banking = c
        check("Ransomware -> Core Banking Outage cascade rule exists", ransomware_to_core_banking is not None)
        if ransomware_to_core_banking is not None:
            check(
                "Ransomware -> Core Banking Outage uplift == 0.4",
                float(ransomware_to_core_banking.default_uplift_min) == 0.4
                and float(ransomware_to_core_banking.default_uplift_max) == 0.4,
                f"min={ransomware_to_core_banking.default_uplift_min}, max={ransomware_to_core_banking.default_uplift_max}",
            )
        point_anchor_ok = all(float(c.default_uplift_min) == float(c.default_uplift_max) for c in cascades)
        check("every cascade_rule_defaults row is a point anchor (min == max), not an invented range", point_anchor_ok)

        print()
        print("=" * 70)
        print("5. correlation_defaults")
        print("=" * 70)
        correlations = db.query(CorrelationDefault).all()
        check("correlation_defaults has records", len(correlations) > 0, f"actual: {len(correlations)}")
        ransomware_id = next(rm.id for rm in risk_models if rm.code == "ransomware")
        core_banking_id = next(rm.id for rm in risk_models if rm.code == "core_banking_outage")
        pair_0_55 = None
        for c in correlations:
            ids = {c.risk_model_a_id, c.risk_model_b_id}
            if ids == {ransomware_id, core_banking_id}:
                pair_0_55 = c
        check("Ransomware <-> Core Banking Outage correlation pair exists", pair_0_55 is not None)
        if pair_0_55 is not None:
            check(
                "Ransomware <-> Core Banking Outage coefficient == 0.55 (engine's own documented pairing)",
                float(pair_0_55.default_coefficient_min) == 0.55 and float(pair_0_55.default_coefficient_max) == 0.55,
                f"min={pair_0_55.default_coefficient_min}, max={pair_0_55.default_coefficient_max}",
            )
        corr_point_anchor_ok = all(
            float(c.default_coefficient_min) == float(c.default_coefficient_max) for c in correlations
        )
        check("every correlation_defaults row is a point anchor (min == max)", corr_point_anchor_ok)

        print()
        print("=" * 70)
        print("6. knowledge_base_versions")
        print("=" * 70)
        v1_versions = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == "v1.0").all()
        check("exactly one v1.0 KnowledgeBaseVersion exists", len(v1_versions) == 1, f"actual: {len(v1_versions)}")
        kb_version = v1_versions[0] if v1_versions else None
        check("v1.0 is_current == True", kb_version is not None and kb_version.is_current is True)

        print()
        print("=" * 70)
        print("7. Referential integrity")
        print("=" * 70)
        if kb_version is not None:
            check(
                "every risk_models row references v1.0",
                all(rm.knowledge_base_version_id == kb_version.id for rm in risk_models),
            )
            check(
                "every controls row references v1.0",
                all(c.knowledge_base_version_id == kb_version.id for c in controls),
            )
            check(
                "every fair_mapping_rules row references v1.0",
                all(r.knowledge_base_version_id == kb_version.id for r in rules),
            )
            check(
                "every cascade_rule_defaults row references v1.0",
                all(c.knowledge_base_version_id == kb_version.id for c in cascades),
            )
            check(
                "every correlation_defaults row references v1.0",
                all(c.knowledge_base_version_id == kb_version.id for c in correlations),
            )
        risk_model_ids = {rm.id for rm in risk_models}
        check(
            "every cascade_rule_defaults trigger/affected resolves to a real risk_model",
            all(c.trigger_risk_model_id in risk_model_ids and c.affected_risk_model_id in risk_model_ids for c in cascades),
        )
        check(
            "every correlation_defaults risk_model_a/b resolves to a real risk_model",
            all(c.risk_model_a_id in risk_model_ids and c.risk_model_b_id in risk_model_ids for c in correlations),
        )

        print()
        print("=" * 70)
        print("8. Database integrity")
        print("=" * 70)
        dup_codes = db.execute(
            text("SELECT code, COUNT(*) FROM risk_models GROUP BY code HAVING COUNT(*) > 1")
        ).fetchall()
        check("no duplicate risk_models.code", not dup_codes, f"dupes: {dup_codes}")
        dup_control_codes = db.execute(
            text("SELECT code, COUNT(*) FROM controls GROUP BY code HAVING COUNT(*) > 1")
        ).fetchall()
        check("no duplicate controls.code", not dup_control_codes, f"dupes: {dup_control_codes}")
        orphan_cascades = db.execute(
            text(
                "SELECT id FROM cascade_rule_defaults c "
                "WHERE NOT EXISTS (SELECT 1 FROM risk_models r WHERE r.id = c.trigger_risk_model_id) "
                "OR NOT EXISTS (SELECT 1 FROM risk_models r WHERE r.id = c.affected_risk_model_id)"
            )
        ).fetchall()
        check("no orphaned cascade_rule_defaults rows", not orphan_cascades, f"orphans: {orphan_cascades}")

    finally:
        db.close()

    print()
    print("=" * 70)
    if failures:
        print(f"VERIFICATION FAILED: {len(failures)} check(s) failed")
        for label, detail in failures:
            print(f"  - {label}: {detail}")
        print("=" * 70)
        sys.exit(1)
    else:
        print("ALL CHECKS PASSED")
        print("=" * 70)


if __name__ == "__main__":
    main()
