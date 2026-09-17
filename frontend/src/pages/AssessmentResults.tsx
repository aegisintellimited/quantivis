import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { fetchProgrammeValue } from "../api/programmeValue";
import { fetchLatestSimulation } from "../api/simulations";
import { ControlContributionPanel } from "../components/ControlContributionPanel";
import { LossFigure } from "../components/LossFigure";
import { ProgrammeValueDashboard } from "../components/ProgrammeValueDashboard";
import { ErrorState, LoadingState } from "../components/QueryState";
import { ScenarioResultCard } from "../components/ScenarioResultCard";
import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { SimulationTriggerPanel } from "../components/SimulationTriggerPanel";

/**
 * QUAN-44 / QUAN-53 / QUAN-55: displays the real, persisted result of GET
 * /simulations/latest and dynamic GET /programme-value. A 404 on simulations
 * means "no simulation has been run yet for this assessment" -- an ordinary,
 * expected state for a freshly approved assessment, not an error.
 *
 * QUAN-55 synthesizes the authoritative executive Programme Value comparison:
 * Inherent / Baseline Exposure -> Current Residual Exposure -> Estimated Financial Risk Reduction (ΔEAL)
 * -> Annualised Actual Security Investment -> Modelled Net Programme Value & Cost Effectiveness.
 * Gross-of-insurance qualifier (ADR-010) is strictly maintained across all figures.
 */
export function AssessmentResultsPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();

  const simulationQuery = useQuery({
    queryKey: ["latestSimulation", id],
    queryFn: () => fetchLatestSimulation(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  const programmeValueQuery = useQuery({
    queryKey: ["programmeValue", id],
    queryFn: () => fetchProgrammeValue(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  if (simulationQuery.isLoading || programmeValueQuery.isLoading) {
    return <LoadingState />;
  }

  const data = simulationQuery.data;
  const error = simulationQuery.error;
  const classified = error ? classifyApiError(error) : null;
  const noSimulationYet = classified?.kind === "NOT_FOUND";

  if (classified && !noSimulationYet) {
    return <ErrorState error={classified} />;
  }

  return (
    <div>
      <AssessmentSubNav />
      {noSimulationYet || !data ? (
        <div className="rounded-xl border border-white/10 bg-surface-raised p-6 text-sm text-slate-200">
          <p className="font-medium text-slate-100">No simulation has been run yet</p>
          <p className="mt-1 text-slate-400">
            Run a simulation to see the modelled Expected Annual Loss and per-scenario results for this assessment.
          </p>
        </div>
      ) : (
        <>
          {/* QUAN-55: Authoritative Executive Programme Value Dashboard */}
          {programmeValueQuery.data && (
            <ProgrammeValueDashboard assessmentId={id as string} data={programmeValueQuery.data} />
          )}

          {/* QUAN-65: Executive What-If Analysis CTA */}
          <div className="mb-6 rounded-xl border border-accent/30 bg-accent/10 p-5 shadow-card flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="rounded bg-accent/20 px-2 py-0.5 text-xs font-semibold text-accent">
                  Prospective Simulation
                </span>
                <h3 className="text-sm font-semibold text-white">
                  Future Investment Analysis &amp; What-If Modeling
                </h3>
              </div>
              <p className="mt-1 text-xs text-slate-300">
                Simulate the probabilistic risk reduction and Modelled Net Benefit of proposed candidate controls before committing capital.
              </p>
            </div>
            <Link
              to={`/assessments/${id}/investment-analysis`}
              className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white shadow hover:bg-accent/90 transition-colors"
            >
              Simulate Proposed Investments (What-If) →
            </Link>
          </div>

          {/* QUAN-56: Executive Control Contribution & Relative Attribution */}
          <ControlContributionPanel assessmentId={id as string} />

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

      <SimulationTriggerPanel
        assessmentId={id as string}
        onSimulated={() => {
          simulationQuery.refetch();
          programmeValueQuery.refetch();
          queryClient.invalidateQueries({ queryKey: ["controlContribution", id] });
        }}
      />
    </div>
  );
}
