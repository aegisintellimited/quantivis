import type { CalibratedScenarioOut } from "../api/assessments";
import { AdditionalScenarioDetails } from "./AdditionalScenarioDetails";
import { ParameterComparison } from "./ParameterComparison";

export function ScenarioCard({ scenario }: { scenario: CalibratedScenarioOut }) {
  return (
    <div className="rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <div className="flex items-baseline gap-2">
        <h3 className="text-lg font-semibold text-white">{scenario.name}</h3>
        <span className="font-mono text-xs tracking-widest text-gold">{scenario.code}</span>
      </div>

      <div className="mt-4 flex flex-col gap-3">
        {scenario.parameters.map((parameter) => (
          <ParameterComparison key={parameter.target_parameter} parameter={parameter} />
        ))}
      </div>

      <AdditionalScenarioDetails scenario={scenario} />
    </div>
  );
}
