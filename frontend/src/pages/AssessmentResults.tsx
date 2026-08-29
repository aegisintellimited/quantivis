import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { fetchLatestSimulation } from "../api/simulations";
import { LossFigure } from "../components/LossFigure";
import { ErrorState, LoadingState } from "../components/QueryState";
import { ScenarioResultCard } from "../components/ScenarioResultCard";
import { SimulationTriggerPanel } from "../components/SimulationTriggerPanel";

/**
 * QUAN-44: displays the real, persisted result of GET
 * /simulations/latest. A 404 here means "no simulation has been run
 * yet for this assessment" -- an ordinary, expected state for a freshly
 * approved assessment, not an error -- matching QUAN-14 Phase 3's own
 * "zero contributing rules is a neutral expected state, not an error"
 * precedent. Any other error still renders ErrorState as usual.
 *
 * Only shows the most recent run (backend scope, QUAN-15 Phase 3) --
 * older runs exist (append-only) but aren't listed here; the note below
 * says so explicitly rather than silently implying this is the only
 * run that ever existed.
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
