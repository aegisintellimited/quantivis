import type { SimulationScenarioResultOut } from "../api/simulations";
import { formatNaira, LossFigure } from "./LossFigure";

/**
 * QUAN-44 / QUAN-53: one risk scenario's simulated result. contribution_pct's
 * framing deliberately matches ResidualExposureFraction.tsx's own
 * "modelled result, not a real-world measurement" register -- this
 * page must not reintroduce the "risk score" framing QUAN-14 banned.
 */
const CONTRIBUTION_CAPTION =
  "This scenario's share of the total Expected Annual Loss across all simulated scenarios — a modelled contribution, not a real-world measurement.";

export function ScenarioResultCard({ result }: { result: SimulationScenarioResultOut }) {
  return (
    <div className="rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <div className="flex items-baseline gap-2">
        <h3 className="text-lg font-semibold text-white">{result.risk_model_name}</h3>
        <span className="font-mono text-xs tracking-widest text-gold">{result.risk_model_code}</span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <LossFigure kind="mean" value={result.mean} />
        <LossFigure kind="median" value={result.median} />
        <LossFigure kind="p95" value={result.p95} />
        <LossFigure kind="p99" value={result.p99} />
      </div>

      {result.baseline_mean !== null && result.realised_reduction_mean !== null && (
        <div className="mt-4 grid grid-cols-1 gap-4 border-t border-white/5 pt-4 sm:grid-cols-2">
          <div>
            <div className="text-xs uppercase tracking-wide text-slate-500">
              Baseline EAL (before insurance recovery)
            </div>
            <div className="mt-1 font-mono text-sm text-slate-300">{formatNaira(result.baseline_mean)}</div>
          </div>
          <div>
            <div className="text-xs uppercase tracking-wide text-emerald-400/80">
              Estimated Risk Reduction (before insurance recovery)
            </div>
            <div className="mt-1 font-mono text-sm text-emerald-300">
              {formatNaira(result.realised_reduction_mean)}
            </div>
          </div>
        </div>
      )}

      {result.contribution_pct !== null && (
        <div className="mt-4 border-t border-white/5 pt-4">
          <div className="text-xs uppercase tracking-wide text-slate-500">Share of total modelled loss</div>
          <div className="mt-1 font-mono text-lg text-slate-100">{result.contribution_pct.toFixed(1)}%</div>
          <p className="mt-1 text-xs text-slate-400">{CONTRIBUTION_CAPTION}</p>
        </div>
      )}
    </div>
  );
}
