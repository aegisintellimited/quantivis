import type { AssessmentCalibrationOut } from "../api/assessments";
import { ScenarioCard } from "./ScenarioCard";
import { ScenarioRelationships } from "./ScenarioRelationships";

/**
 * QUAN-14 Phase 3/5: replaces the Phase 2 raw CalibrationDump with
 * styled, reviewer-facing presentation of scenario-level FAIR values,
 * plus (Phase 5) real presentation of cascades/correlations via
 * ScenarioRelationships -- kept as its own section after all
 * ScenarioCards, never nested inside one, so it stays visually and
 * semantically separate from organisation-specific control calibration.
 */

export function CalibrationResult({ calibration }: { calibration: AssessmentCalibrationOut }) {
  return (
    <div>
      <p className="text-sm text-slate-400">
        Assessment {calibration.assessment_id} — status: {calibration.status}
      </p>

      <div className="mt-6 flex flex-col gap-6">
        {calibration.scenarios.map((scenario) => (
          <ScenarioCard key={scenario.id} scenario={scenario} />
        ))}
      </div>

      <ScenarioRelationships calibration={calibration} />
    </div>
  );
}
