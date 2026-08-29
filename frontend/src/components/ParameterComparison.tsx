import type { MinMlMaxValueOut, ParameterOut, ScalarValueOut } from "../api/assessments";
import { isScalarValue } from "../api/assessments";
import { CompoundingIndicator } from "./CompoundingIndicator";
import { ContributingRule } from "./ContributingRule";
import { ResidualExposureFraction } from "./ResidualExposureFraction";

const PARAMETER_LABELS: Record<string, string> = {
  vulnerability: "Vulnerability",
  tef: "TEF",
  primary_loss: "Primary Loss",
};

function ScalarValueDisplay({ value }: { value: ScalarValueOut }) {
  return <span className="font-mono text-sm text-slate-100">{value.value}</span>;
}

function MinMlMaxValueDisplay({ value }: { value: MinMlMaxValueOut }) {
  return (
    <div className="flex gap-3 font-mono text-sm text-slate-100">
      <span>
        <span className="text-slate-500">min</span> {value.min}
      </span>
      <span>
        <span className="text-slate-500">ml</span> {value.ml}
      </span>
      <span>
        <span className="text-slate-500">max</span> {value.max}
      </span>
    </div>
  );
}

function ValueDisplay({ value }: { value: ScalarValueOut | MinMlMaxValueOut }) {
  return isScalarValue(value) ? <ScalarValueDisplay value={value} /> : <MinMlMaxValueDisplay value={value} />;
}

export function ParameterComparison({ parameter }: { parameter: ParameterOut }) {
  const label = PARAMETER_LABELS[parameter.target_parameter] ?? parameter.target_parameter;

  return (
    <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
      <h4 className="text-sm font-medium text-slate-200">{label}</h4>

      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-[1fr_auto_1fr] md:items-center">
        <div>
          <div className="text-xs uppercase tracking-wide text-slate-500">Baseline</div>
          <div className="mt-1">
            <ValueDisplay value={parameter.baseline} />
          </div>
        </div>
        <div className="hidden text-slate-600 md:block" aria-hidden="true">
          →
        </div>
        <div>
          <div className="text-xs uppercase tracking-wide text-slate-500">Calibrated</div>
          <div className="mt-1">
            <ValueDisplay value={parameter.calibrated} />
          </div>
        </div>
      </div>

      <ResidualExposureFraction
        targetParameter={parameter.target_parameter}
        residualExposureFraction={parameter.residual_exposure_fraction}
        contributingRuleCount={parameter.contributing_rules.length}
      />

      <CompoundingIndicator
        residualExposureFraction={parameter.residual_exposure_fraction}
        contributingRuleCount={parameter.contributing_rules.length}
      />

      {parameter.contributing_rules.length > 0 && (
        <ul className="mt-3 flex flex-col gap-2">
          {parameter.contributing_rules.map((rule) => (
            <ContributingRule key={rule.fair_mapping_rule_id} rule={rule} />
          ))}
        </ul>
      )}
    </div>
  );
}
