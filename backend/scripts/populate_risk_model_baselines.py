"""
Populate risk_models' "Reference Model v1" baseline FAIR columns (QUAN-13),
added by migration 0003.

Companion script, not folded into seed_knowledge_base_v1.py: that script
is idempotent CREATE-only (refuses to run if a "v1.0" KnowledgeBaseVersion
already exists). This script does the opposite shape of operation --
UPDATE on risk_models rows that already exist -- so it gets its own
clearly-named, separately re-runnable script rather than overloading the
original seed's create-only semantics.

Source: legacy-engine/Cyber_Loss_Model_fixed.xlsx, read via the already-
verified read_scenarios() function -- NOT a second, independent Excel-
reading implementation, same reuse-not-reimplement pattern already used
for cascade_rule_defaults/correlation_defaults in seed_knowledge_base_v1.py.

These are "Reference Model v1" values (QUAN-13 design investigation,
Section E): Quantivis's own internally-authored starting assumption,
sourced from one validated historical calibration exercise -- not an
industry benchmark, not empirically validated across multiple
organisations. To be replaced or supplemented as real evidence
accumulates.

Idempotent: refuses to run if any risk_models row already has a non-null
baseline_confidence, to avoid silently overwriting an already-populated
set. (The other 12 baseline_* columns were populated in an earlier run
of this same script, before baseline_confidence existed -- QUAN-13
Phase 4b added the one new field below; re-writing the other 12 columns
here is a harmless no-op re-assignment of the same values from the same
authoritative source, not a second independent population.)

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.populate_risk_model_baselines
"""
from __future__ import annotations

from app.database import SessionLocal
from app.knowledge_models import RiskModel
from scripts.seed_knowledge_base_v1 import _find, _load_legacy_engine, WORKBOOK_CANDIDATES


def populate(db) -> None:
    already_populated = db.query(RiskModel).filter(RiskModel.baseline_confidence.isnot(None)).first()
    if already_populated is not None:
        raise RuntimeError(
            "At least one risk_models row already has a non-null baseline_confidence -- "
            "refusing to overwrite. Clear the baseline_* columns manually first if a "
            "genuine repopulation is intended."
        )

    legacy = _load_legacy_engine()
    workbook_path = _find(WORKBOOK_CANDIDATES)
    if workbook_path is None:
        raise FileNotFoundError(f"reference workbook not found at any of {WORKBOOK_CANDIDATES}")
    from openpyxl import load_workbook
    wb = load_workbook(workbook_path, data_only=True)

    scenarios = legacy.read_scenarios(wb["Scenario Inputs"])
    if len(scenarios) != 8:
        raise RuntimeError(f"expected 8 scenarios from the reference workbook, got {len(scenarios)}")
    scenario_by_name = {s["name"]: s for s in scenarios}

    risk_models = db.query(RiskModel).all()
    if len(risk_models) != 8:
        raise RuntimeError(f"expected 8 risk_models rows already seeded, got {len(risk_models)}")

    updated = 0
    for rm in risk_models:
        s = scenario_by_name.get(rm.name)
        if s is None:
            raise RuntimeError(f"risk_models row {rm.code!r} (name={rm.name!r}) has no matching workbook scenario")

        rm.baseline_tef_min = float(s["tmin"])
        rm.baseline_tef_ml = float(s["tml"])
        rm.baseline_tef_max = float(s["tmax"])
        rm.baseline_vulnerability = float(s["vuln"])
        rm.baseline_primary_loss_min = float(s["pmin"])
        rm.baseline_primary_loss_ml = float(s["pml"])
        rm.baseline_primary_loss_max = float(s["pmax"])
        rm.baseline_fx_share = float(s["fxshare"])
        rm.baseline_secondary_probability = float(s["sprob"])
        rm.baseline_secondary_loss_min = float(s["smin"])
        rm.baseline_secondary_loss_ml = float(s["sml"])
        rm.baseline_secondary_loss_max = float(s["smax"])
        rm.baseline_confidence = str(s["confidence"]) if s["confidence"] is not None else None
        updated += 1

    db.commit()
    print(f"Populated Reference Model v1 baseline columns (incl. baseline_confidence) on {updated} risk_models rows.")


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
