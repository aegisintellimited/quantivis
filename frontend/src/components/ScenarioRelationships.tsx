import type { AssessmentCalibrationOut } from "../api/assessments";
import { CascadeRow } from "./CascadeRow";
import { CorrelationRow } from "./CorrelationRow";

/**
 * QUAN-14 Phase 5: cascades and correlations are Knowledge Base
 * defaults (per docs/adr/ADR-004-cascade-correlation-split.md: "Knowledge
 * Library holds the relationship... organisation-agnostic threat
 * knowledge, true across any bank") -- not something the organisation's
 * control answers produced. This section is deliberately a separate,
 * later block on the page, never nested inside a ScenarioCard, so it
 * never reads as part of the organisation-specific calibration above it.
 *
 * Resolves trigger/affected/scenario codes to names using the
 * calibration's own already-fetched scenarios list -- no new API call,
 * no invented data.
 */
export function ScenarioRelationships({ calibration }: { calibration: AssessmentCalibrationOut }) {
  const nameByCode = new Map(calibration.scenarios.map((scenario) => [scenario.code, scenario.name]));
  const resolve = (code: string) => nameByCode.get(code) ?? code;

  return (
    <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <h3 className="text-lg font-semibold text-white">
        Scenario Relationships{" "}
        <span className="text-sm font-normal text-slate-500">
          (defined by the Knowledge Base — not affected by your organisation's controls)
        </span>
      </h3>

      <div className="mt-4">
        <h4 className="text-sm font-medium text-slate-200">Cascades</h4>
        <ul className="mt-2 flex flex-col gap-1.5">
          {calibration.cascades.map((cascade) => (
            <CascadeRow
              key={`${cascade.trigger_risk_model_code}-${cascade.affected_risk_model_code}`}
              triggerName={resolve(cascade.trigger_risk_model_code)}
              affectedName={resolve(cascade.affected_risk_model_code)}
              uplift={cascade.uplift}
            />
          ))}
        </ul>
      </div>

      <div className="mt-6">
        <h4 className="text-sm font-medium text-slate-200">Correlations</h4>
        <ul className="mt-2 flex flex-col gap-1.5">
          {calibration.correlations.map((correlation) => (
            <CorrelationRow
              key={`${correlation.scenario_a_code}-${correlation.scenario_b_code}`}
              scenarioAName={resolve(correlation.scenario_a_code)}
              scenarioBName={resolve(correlation.scenario_b_code)}
              coefficient={correlation.coefficient}
            />
          ))}
        </ul>
      </div>
    </div>
  );
}
