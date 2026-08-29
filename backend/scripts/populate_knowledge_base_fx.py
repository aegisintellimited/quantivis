"""Populate knowledge_base_versions' FX assumption columns (QUAN-15),
added by migration 0006. See ADR-016.

Companion script, not folded into seed_knowledge_base_v1.py -- same
reasoning as populate_risk_model_baselines.py: that script is
idempotent CREATE-only; this is an UPDATE on a row that already exists.

Source: legacy-engine/Cyber_Loss_Model_fixed.xlsx's "FX Assumptions"
sheet, read via the already-verified read_fx() function -- not a
second, independent Excel-reading implementation.

Idempotent: refuses to run if the "v1.0" KnowledgeBaseVersion row
already has a non-null fx_min, to avoid silently overwriting an
already-populated value.

Usage (inside the backend container, real Postgres via DATABASE_URL):
    python3 -m scripts.populate_knowledge_base_fx
"""
from __future__ import annotations

from app.database import SessionLocal
from app.knowledge_models import KnowledgeBaseVersion
from scripts.seed_knowledge_base_v1 import _find, _load_legacy_engine, WORKBOOK_CANDIDATES


def populate(db) -> None:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == "v1.0").one()
    if kb.fx_min is not None:
        raise RuntimeError(
            "knowledge_base_versions 'v1.0' already has a non-null fx_min -- refusing to "
            "overwrite. Clear the fx_* columns manually first if a genuine repopulation is intended."
        )

    legacy = _load_legacy_engine()
    workbook_path = _find(WORKBOOK_CANDIDATES)
    if workbook_path is None:
        raise FileNotFoundError(f"reference workbook not found at any of {WORKBOOK_CANDIDATES}")
    from openpyxl import load_workbook
    wb = load_workbook(workbook_path, data_only=True)

    fx_min, fx_ml, fx_max, base_fx, _reg_multiplier = legacy.read_fx(wb["FX Assumptions"])

    kb.fx_min = float(fx_min)
    kb.fx_ml = float(fx_ml)
    kb.fx_max = float(fx_max)
    kb.base_fx = float(base_fx)

    db.commit()
    print(f"Populated FX assumptions on knowledge_base_versions 'v1.0': "
          f"fx_min={kb.fx_min}, fx_ml={kb.fx_ml}, fx_max={kb.fx_max}, base_fx={kb.base_fx}")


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
