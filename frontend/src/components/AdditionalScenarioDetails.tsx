import type { CalibratedScenarioOut } from "../api/assessments";

/**
 * QUAN-14 Phase 3: fx_share, secondary_probability, secondary_loss_*,
 * and confidence are never adjusted by any calibration rule -- they are
 * passed through from the risk model's baseline unchanged (see
 * calibration_engine.py's _calibrate_risk_model: "No FairMappingRule
 * ever targets these -- straight passthrough, always."). Deliberately
 * NOT labeled "Reference Values" -- that term already means the
 * pre-adjustment baseline for a calibrated FAIR parameter elsewhere in
 * this codebase, and reusing it here would create exactly the kind of
 * terminology collision the calibration docs warn against.
 */

function Field({ label, value }: { label: string; value: string | number | null }) {
  if (value === null) return null;
  return (
    <div>
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 font-mono text-sm text-slate-200">{value}</div>
    </div>
  );
}

export function AdditionalScenarioDetails({ scenario }: { scenario: CalibratedScenarioOut }) {
  return (
    <div className="mt-4 rounded-lg border border-white/5 bg-surface-raised/50 p-4">
      <h4 className="text-sm font-medium text-slate-300">
        Additional Scenario Details{" "}
        <span className="font-normal text-slate-500">(not adjusted by calibration — shown as provided)</span>
      </h4>
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-3">
        <Field label="FX Share" value={scenario.fx_share} />
        <Field label="Secondary Probability" value={scenario.secondary_probability} />
        <Field label="Secondary Loss (Min)" value={scenario.secondary_loss_min} />
        <Field label="Secondary Loss (ML)" value={scenario.secondary_loss_ml} />
        <Field label="Secondary Loss (Max)" value={scenario.secondary_loss_max} />
        <Field label="Confidence" value={scenario.confidence} />
      </div>
    </div>
  );
}
