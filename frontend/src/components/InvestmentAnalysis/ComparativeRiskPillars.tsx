import { formatNaira, InvestmentAnalysisOut } from "../../api/investmentAnalysis";

interface ComparativeRiskPillarsProps {
  data: InvestmentAnalysisOut;
}

/**
 * QUAN-65 Slice 65.2: Comparative Risk Pillars.
 *
 * Side-by-side comparison of:
 * - Current Residual Risk (actual calibrated state)
 * - Projected Future Risk (prospective What-If state)
 * - Modelled Risk Reduction (ΔEAL, ΔP95, ΔP99)
 *
 * Epistemic & Policy Guardrails:
 * - Clear visual distinction between actual and prospective states (Rule 9).
 * - Mandatory qualifier: "(before insurance recovery)" across all loss metrics (ADR-010).
 * - Portfolio non-additivity banner when proposed_controls.length > 1 (Rule 12).
 * - Negative risk reductions are never clamped (Rule 7).
 */
export function ComparativeRiskPillars({ data }: ComparativeRiskPillarsProps) {
  const { risk_evaluation, delta_eal, delta_p95, delta_p99 } = data;
  const current = risk_evaluation.current_residual;
  const prospective = risk_evaluation.prospective_future;
  const isPortfolio = risk_evaluation.proposed_controls_evaluated.length > 1;

  return (
    <div className="space-y-4" data-testid="comparative-risk-pillars">
      {/* Portfolio Non-Additivity Callout (Rule 12) */}
      {isPortfolio && (
        <div
          className="rounded-lg border border-accent/30 bg-accent/10 p-4 text-xs text-slate-200"
          data-testid="portfolio-non-additivity-callout"
        >
          <div className="flex items-start gap-2">
            <span className="font-semibold text-accent uppercase tracking-wider text-[10px] mt-0.5">
              Portfolio Evaluation:
            </span>
            <p className="leading-relaxed">
              This package is evaluated as one combined future security state and one Monte Carlo simulation. Individual control benefits are not summed.
            </p>
          </div>
        </div>
      )}

      {/* Comparative Exposure Grid */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Pillar 1: Current Residual Exposure (Actual) */}
        <div
          className="rounded-xl border border-white/10 bg-surface-card p-5 shadow-card"
          data-testid="pillar-current-residual"
        >
          <div className="flex items-center justify-between border-b border-white/5 pb-3">
            <div>
              <span className="text-xs uppercase tracking-wider text-slate-400 font-semibold">
                Current Residual Exposure
              </span>
              <div className="text-[11px] text-slate-500">
                (before insurance recovery)
              </div>
            </div>
            <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-slate-300">
              Current Actual
            </span>
          </div>

          <div className="mt-4 space-y-3">
            <div>
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Expected Annual Loss (Mean)
              </div>
              <div className="font-mono text-xl font-bold text-slate-100">
                {formatNaira(current.eal_mean)}
              </div>
            </div>

            <div>
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Median Annual Loss
              </div>
              <div className="font-mono text-sm text-slate-300">
                {formatNaira(current.eal_median)}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1 border-t border-white/5">
              <div>
                <div className="text-[10px] uppercase text-slate-400">95th Percentile</div>
                <div className="font-mono text-xs text-slate-200">{formatNaira(current.p95)}</div>
              </div>
              <div>
                <div className="text-[10px] uppercase text-slate-400">99th Percentile</div>
                <div className="font-mono text-xs text-slate-200">{formatNaira(current.p99)}</div>
              </div>
            </div>
          </div>
          <p className="mt-4 text-[11px] text-slate-500 italic">
            Calibrated baseline risk from approved assessment.
          </p>
        </div>

        {/* Pillar 2: Estimated Risk Reduction (Δ Deltas) */}
        <div
          className="rounded-xl border border-accent/20 bg-surface-raised p-5 shadow-card flex flex-col justify-between"
          data-testid="pillar-risk-reduction"
        >
          <div>
            <div className="flex items-center justify-between border-b border-white/5 pb-3">
              <div>
                <span className="text-xs uppercase tracking-wider text-accent font-semibold">
                  Modelled Risk Reduction
                </span>
                <div className="text-[11px] text-slate-500">
                  (before insurance recovery)
                </div>
              </div>
              <span className="rounded bg-accent/20 px-2 py-0.5 text-[10px] font-mono text-accent">
                Δ Current − Future
              </span>
            </div>

            <div className="mt-4 space-y-3">
              <div>
                <div className="text-[11px] uppercase tracking-wide text-slate-400">
                  Δ Expected Annual Loss (ΔEAL)
                </div>
                <div
                  className={`font-mono text-2xl font-bold ${
                    delta_eal < 0
                      ? "text-rose-400"
                      : delta_eal > 0
                      ? "text-emerald-400"
                      : "text-slate-100"
                  }`}
                  data-testid="comparative-delta-eal"
                >
                  {formatNaira(delta_eal)}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 pt-2 border-t border-white/5">
                <div>
                  <div className="text-[10px] uppercase text-slate-400">Δ 95th Percentile</div>
                  <div
                    className={`font-mono text-xs font-semibold ${
                      delta_p95 < 0 ? "text-rose-400" : "text-emerald-400"
                    }`}
                  >
                    {formatNaira(delta_p95)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-slate-400">Δ 99th Percentile</div>
                  <div
                    className={`font-mono text-xs font-semibold ${
                      delta_p99 < 0 ? "text-rose-400" : "text-emerald-400"
                    }`}
                  >
                    {formatNaira(delta_p99)}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-4 rounded bg-navy-light/60 p-2.5 text-[11px] text-slate-400">
            {delta_eal < 0 ? (
              <span className="text-rose-300">
                Negative reduction preserved: proposed configuration models an increase in annual loss.
              </span>
            ) : (
              "Modelled probabilistic delta across 10,000 Monte Carlo simulation trials."
            )}
          </div>
        </div>

        {/* Pillar 3: Projected Future Risk (Prospective) */}
        <div
          className="rounded-xl border border-white/10 bg-surface-card p-5 shadow-card"
          data-testid="pillar-projected-future"
        >
          <div className="flex items-center justify-between border-b border-white/5 pb-3">
            <div>
              <span className="text-xs uppercase tracking-wider text-slate-400 font-semibold">
                Projected Future Exposure
              </span>
              <div className="text-[11px] text-slate-500">
                (before insurance recovery)
              </div>
            </div>
            <span className="rounded bg-accent/20 px-2 py-0.5 text-[10px] font-semibold text-accent">
              What-If Future
            </span>
          </div>

          <div className="mt-4 space-y-3">
            <div>
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Projected EAL (Mean)
              </div>
              <div className="font-mono text-xl font-bold text-slate-100">
                {formatNaira(prospective.eal_mean)}
              </div>
            </div>

            <div>
              <div className="text-[11px] uppercase tracking-wide text-slate-400">
                Projected Median Loss
              </div>
              <div className="font-mono text-sm text-slate-300">
                {formatNaira(prospective.eal_median)}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1 border-t border-white/5">
              <div>
                <div className="text-[10px] uppercase text-slate-400">95th Percentile</div>
                <div className="font-mono text-xs text-slate-200">{formatNaira(prospective.p95)}</div>
              </div>
              <div>
                <div className="text-[10px] uppercase text-slate-400">99th Percentile</div>
                <div className="font-mono text-xs text-slate-200">{formatNaira(prospective.p99)}</div>
              </div>
            </div>
          </div>
          <p className="mt-4 text-[11px] text-slate-500 italic">
            Simulated posture if all proposed controls reach target maturity.
          </p>
        </div>
      </div>

      {/* Per-Scenario Delta Breakdown (if scenarios exist) */}
      {risk_evaluation.scenarios && risk_evaluation.scenarios.length > 0 && (
        <div
          className="rounded-xl border border-white/10 bg-surface-card p-5 shadow-card"
          data-testid="scenarios-breakdown"
        >
          <div className="flex items-center justify-between border-b border-white/5 pb-3">
            <div>
              <h4 className="text-sm font-semibold text-white">Scenario-Level Risk Reduction</h4>
              <p className="text-xs text-slate-400">
                Modelled impact by threat scenario (before insurance recovery).
              </p>
            </div>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="border-b border-white/10 bg-surface-raised uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-3 py-2">Scenario</th>
                  <th className="px-3 py-2 text-right">Current EAL (Mean)</th>
                  <th className="px-3 py-2 text-right">Projected EAL (Mean)</th>
                  <th className="px-3 py-2 text-right">Risk Reduction (ΔMean)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5 font-mono">
                {risk_evaluation.scenarios.map((sc) => (
                  <tr key={sc.scenario_code} className="hover:bg-white/5">
                    <td className="px-3 py-2.5 font-sans font-medium text-slate-200">
                      {sc.scenario_name}
                      <span className="ml-2 font-mono text-[10px] text-slate-500">
                        ({sc.scenario_code})
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right text-slate-300">
                      {formatNaira(sc.current_mean)}
                    </td>
                    <td className="px-3 py-2.5 text-right text-slate-300">
                      {formatNaira(sc.prospective_mean)}
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right font-semibold ${
                        sc.delta_mean < 0
                          ? "text-rose-400"
                          : sc.delta_mean > 0
                          ? "text-emerald-400"
                          : "text-slate-400"
                      }`}
                    >
                      {formatNaira(sc.delta_mean)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
