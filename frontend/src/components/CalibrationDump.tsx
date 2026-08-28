import type { AssessmentCalibrationOut, ParameterOut } from "../api/assessments";
import { isScalarValue } from "../api/assessments";

/**
 * QUAN-14 Phase 2: deliberately raw. Dumps every field of an
 * AssessmentCalibrationOut as plain text -- no FAIR-value formatting,
 * no badges, no compounding-threshold styling, no approve/reject UI.
 * All of that is explicitly out of scope for this phase.
 */

function ParameterValue({ value }: { value: ParameterOut["baseline"] }) {
  if (isScalarValue(value)) {
    return <span>{value.value}</span>;
  }
  return (
    <span>
      min {value.min}, ml {value.ml}, max {value.max}
    </span>
  );
}

export function CalibrationDump({ calibration }: { calibration: AssessmentCalibrationOut }) {
  return (
    <div>
      <p>
        Assessment {calibration.assessment_id} -- status: {calibration.status}
      </p>

      {calibration.scenarios.map((scenario) => (
        <div key={scenario.id}>
          <h3>
            #{scenario.sequence_number} {scenario.code} -- {scenario.name}
          </h3>
          {scenario.parameters.map((parameter) => (
            <div key={parameter.target_parameter}>
              <p>
                {parameter.target_parameter}: baseline <ParameterValue value={parameter.baseline} />, calibrated{" "}
                <ParameterValue value={parameter.calibrated} />, residual exposure fraction{" "}
                {parameter.residual_exposure_fraction}
              </p>
              <ul>
                {parameter.contributing_rules.map((rule) => (
                  <li key={rule.fair_mapping_rule_id}>
                    {rule.control_code} ({rule.maturity_level}): x{rule.adjustment_value}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ))}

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
