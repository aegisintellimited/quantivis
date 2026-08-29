import type { AssessmentCalibrationOut } from "../api/assessments";
import { ScenarioCard } from "./ScenarioCard";

/**
 * QUAN-14 Phase 3: replaces the Phase 2 raw CalibrationDump with
 * styled, reviewer-facing presentation of scenario-level FAIR values.
 * Cascades and correlations are deliberately left exactly as Phase 2
 * built them (raw, unstyled) -- real cascade/correlation UI is a later
 * phase; this phase does not build it and does not hide the data
 * either.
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

      <div>
        <h3>Cascades</h3>
        <ul>
          {calibration.cascades.map((cascade) => (
            <li key={`${cascade.trigger_risk_model_code}-${cascade.affected_risk_model_code}`}>
              {cascade.trigger_risk_model_code} -&gt; {cascade.affected_risk_model_code}: uplift {cascade.uplift}
            </li>
          ))}
        </ul>
      </div>

      <div>
        <h3>Correlations</h3>
        <ul>
          {calibration.correlations.map((correlation) => (
            <li key={`${correlation.scenario_a_code}-${correlation.scenario_b_code}`}>
              {correlation.scenario_a_code} &amp; {correlation.scenario_b_code}: {correlation.coefficient}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
