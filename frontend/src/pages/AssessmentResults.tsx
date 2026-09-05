import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { fetchLatestSimulation } from "../api/simulations";
import { formatNaira, LossFigure } from "../components/LossFigure";
import { ErrorState, LoadingState } from "../components/QueryState";
import { ScenarioResultCard } from "../components/ScenarioResultCard";
import { SimulationTriggerPanel } from "../components/SimulationTriggerPanel";

/**
 * QUAN-44 / QUAN-53: displays the real, persisted result of GET
 * /simulations/latest. A 404 here means "no simulation has been run
 * yet for this assessment" -- an ordinary, expected state for a freshly
 * approved assessment, not an error.
 *
 * QUAN-53 adds the executive Programme Value comparison:
 * Inherent / Baseline Exposure -> Current Residual Exposure -> Estimated Financial Risk Reduction (ΔEAL).
 * Gross-of-insurance qualifier (ADR-010) is strictly maintained across all figures.
 */
export function AssessmentResultsPage() {
  const { id } = useParams<{ id: string }>();

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["latestSimulation", id],
    queryFn: () => fetchLatestSimulation(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  if (isLoading) {
    return <LoadingState />;
  }

  const classified = error ? classifyApiError(error) : null;
  const noSimulationYet = classified?.kind === "NOT_FOUND";

  if (classified && !noSimulationYet) {
    return <ErrorState error={classified} />;
  }

  return (
    <div>
      {noSimulationYet || !data ? (
        <div className="rounded-xl border border-white/10 bg-surface-raised p-6 text-sm text-slate-200">
          <p className="font-medium text-slate-100">No simulation has been run yet</p>
          <p className="mt-1 text-slate-400">
            Run a simulation to see the modelled Expected Annual Loss and per-scenario results for this assessment.
          </p>
        </div>
      ) : (
        <>
          {/* QUAN-53: Programme Value Overview (Baseline -> Residual -> Reduction) */}
          {data.baseline_eal_mean !== null && data.realised_reduction_eal_mean !== null && (
            <div className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h2 className="text-lg font-semibold text-white">Programme Value Summary</h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Modelled financial risk comparison between baseline reference state and calibrated residual state.
                  </p>
                </div>
                <Link
                  to={`/assessments/${id}/investments`}
                  className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
                >
                  Security Investments Ledger
                </Link>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
                {/* 1. Baseline Exposure */}
                <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Baseline Exposure
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Reference Model v1 benchmark prior to organisation-specific controls.
                  </p>
                  <div className="mt-3">
                    <div className="text-xs uppercase tracking-wide text-slate-500">
                      Baseline Expected Annual Loss (before insurance recovery)
                    </div>
                    <div className="mt-1 font-mono text-xl font-medium text-slate-100">
                      {formatNaira(data.baseline_eal_mean)}
                    </div>
                  </div>
                  {data.baseline_p95 !== null && (
                    <div className="mt-3 border-t border-white/5 pt-2 text-xs text-slate-400">
                      <span className="text-slate-500">Baseline P95 (before insurance recovery): </span>
                      <span className="font-mono text-slate-300">{formatNaira(data.baseline_p95)}</span>
                    </div>
                  )}
                  {data.baseline_p99 !== null && (
                    <div className="mt-1 text-xs text-slate-400">
                      <span className="text-slate-500">Baseline P99 (before insurance recovery): </span>
                      <span className="font-mono text-slate-300">{formatNaira(data.baseline_p99)}</span>
                    </div>
                  )}
                </div>

                {/* 2. Residual Exposure */}
                <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Residual Exposure
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    Modelled exposure reflecting calibrated security control effectiveness.
                  </p>
                  <div className="mt-3">
                    <div className="text-xs uppercase tracking-wide text-slate-500">
                      Residual Expected Annual Loss (before insurance recovery)
                    </div>
                    <div className="mt-1 font-mono text-xl font-medium text-slate-100">
                      {data.eal_mean !== null ? formatNaira(data.eal_mean) : "—"}
                    </div>
                  </div>
                  {data.p95 !== null && (
                    <div className="mt-3 border-t border-white/5 pt-2 text-xs text-slate-400">
                      <span className="text-slate-500">Residual P95 (before insurance recovery): </span>
                      <span className="font-mono text-slate-300">{formatNaira(data.p95)}</span>
                    </div>
                  )}
                  {data.p99 !== null && (
                    <div className="mt-1 text-xs text-slate-400">
                      <span className="text-slate-500">Residual P99 (before insurance recovery): </span>
                      <span className="font-mono text-slate-300">{formatNaira(data.p99)}</span>
                    </div>
                  )}
                </div>

                {/* 3. Estimated Financial Risk Reduction */}
                <div className="rounded-lg border border-emerald-500/20 bg-emerald-950/10 p-4">
                  <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
                    Estimated Financial Risk Reduction
                  </div>
                  <p className="mt-1 text-xs text-emerald-400/80">
                    Modelled difference between baseline and residual exposure (ΔEAL).
                  </p>
                  <div className="mt-3">
                    <div className="text-xs uppercase tracking-wide text-emerald-400/80">
                      Estimated Financial Risk Reduction (before insurance recovery)
                    </div>
                    <div className="mt-1 font-mono text-xl font-medium text-emerald-300">
                      {formatNaira(data.realised_reduction_eal_mean)}
                    </div>
                  </div>
                  {data.realised_reduction_p95 !== null && (
                    <div className="mt-3 border-t border-emerald-500/10 pt-2 text-xs text-emerald-400/80">
                      <span className="text-emerald-500/70">ΔP95 (before insurance recovery): </span>
                      <span className="font-mono text-emerald-200">{formatNaira(data.realised_reduction_p95)}</span>
                    </div>
                  )}
                  {data.realised_reduction_p99 !== null && (
                    <div className="mt-1 text-xs text-emerald-400/80">
                      <span className="text-emerald-500/70">ΔP99 (before insurance recovery): </span>
                      <span className="font-mono text-emerald-200">{formatNaira(data.realised_reduction_p99)}</span>
                    </div>
                  )}
                  <p className="mt-3 text-xs text-slate-400">
                    A modelled reduction in expected annual loss across simulated trials — not a prediction or commercial guarantee.
                  </p>
                </div>
              </div>
            </div>
          )}

          <div className="rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
            <h2 className="text-lg font-semibold text-white">Simulation results</h2>
            <p className="mt-1 text-xs text-slate-400">Showing the most recent simulation run for this assessment.</p>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              {data.eal_mean !== null && <LossFigure kind="mean" value={data.eal_mean} />}
              {data.eal_median !== null && <LossFigure kind="median" value={data.eal_median} />}
              {data.p95 !== null && <LossFigure kind="p95" value={data.p95} />}
              {data.p99 !== null && <LossFigure kind="p99" value={data.p99} />}
            </div>
          </div>

          <div className="mt-6 flex flex-col gap-4">
            {data.scenario_results.map((result) => (
              <ScenarioResultCard key={result.risk_model_code} result={result} />
            ))}
          </div>
        </>
      )}

      <SimulationTriggerPanel assessmentId={id as string} onSimulated={() => refetch()} />
    </div>
  );
}
