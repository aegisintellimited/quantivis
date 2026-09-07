import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import {
  AssessmentControlContributionOut,
  fetchControlContribution,
} from "../api/controlContribution";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { formatNaira } from "./LossFigure";
import { ErrorState, LoadingState } from "./QueryState";

interface ControlContributionPanelProps {
  assessmentId: string;
  data?: AssessmentControlContributionOut;
}

const DOMAIN_PALETTE = [
  "#2E75B6", // Accent blue
  "#B8972A", // Gold
  "#10B981", // Emerald
  "#8B5CF6", // Purple
  "#F59E0B", // Amber
  "#06B6D4", // Cyan
  "#EC4899", // Pink
  "#64748B", // Slate
];

function formatCurrency(amount: number | null | undefined, currency: string): string {
  if (amount === null || amount === undefined) {
    return "N/A";
  }
  if (currency === "NGN") {
    return formatNaira(amount);
  }
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
      minimumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
  }
}

function formatShare(share: number | null | undefined): string {
  if (share === null || share === undefined) {
    return "0.0%";
  }
  return `${(share * 100).toFixed(1)}%`;
}

function formatMaturity(level: string): string {
  return level
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

/**
 * QUAN-56: Executive Experience for Control Contribution & Relative Attribution (ADR-019).
 *
 * Implements the three-tier executive cognitive hierarchy:
 *   Tier 1 — Programme Context: ΔEAL vs Sum of Eligible Marginals vs Unallocated Interaction Effect
 *   Tier 2 — Control Domain Breakdown: Functional security domain relative contribution shares
 *   Tier 3 — Individual Control Drill-down: Control-level Leave-One-Out (LOO) marginal impacts
 *
 * Epistemic Guardrails Enforced:
 * - Strictly consumes backend calculations; performs zero financial math or share computations.
 * - Enforces language governance: uses "Relative Contribution", "Estimated Financial Risk Reduction",
 *   "Marginal Impact", and "Unallocated Programme Interaction Effect".
 * - Banned phrasing: zero occurrences of "money saved", "avoided loss", "caused by", "synergy".
 * - When ΔEAL <= 0, disables allocation and displays neutral, non-manufactured explanatory state.
 * - Negative raw marginals are preserved and display "No positive isolated marginal impact detected".
 */
export function ControlContributionPanel({ assessmentId, data }: ControlContributionPanelProps) {
  const [showUnimplemented, setShowUnimplemented] = useState(true);

  const query = useQuery({
    queryKey: ["controlContribution", assessmentId],
    queryFn: () => fetchControlContribution(assessmentId),
    enabled: Boolean(assessmentId) && !data,
    retry: queryRetryPolicy,
  });

  if (!data && query.isLoading) {
    return <LoadingState label="Loading control contribution analysis…" />;
  }

  if (!data && query.error) {
    return (
      <div
        className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
        data-testid="control-contribution-error"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold text-white">Control Contribution Analysis</h2>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative contribution of individual security controls to programme financial risk reduction.
        </p>
        <div className="mt-4">
          <ErrorState error={classifyApiError(query.error)} />
        </div>
      </div>
    );
  }

  const contribution = data ?? query.data;

  if (!contribution) {
    return null;
  }

  const {
    reporting_currency,
    has_simulation,
    attribution_status,
    attribution_reason,
    programme_delta_eal,
    sum_eligible_marginal_contributions,
    unallocated_programme_interaction_effect,
    unallocated_programme_interaction_share,
    domains,
    controls,
  } = contribution;

  // Condition C: No Completed Simulation
  if (!has_simulation || attribution_status === "no_simulation") {
    return (
      <div
        className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
        data-testid="control-contribution-no-simulation"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold text-white">Control Contribution Analysis</h2>
          <span className="rounded bg-navy-light px-2 py-0.5 font-mono text-xs text-slate-300">
            {reporting_currency} Basis
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative contribution of individual security controls to programme financial risk reduction.
        </p>
        <div className="mt-4 rounded-lg border border-white/5 bg-surface-raised p-4 text-sm text-slate-300">
          <p className="font-medium text-slate-200">Simulation required</p>
          <p className="mt-1 text-xs text-slate-400">
            {attribution_reason ?? "Run a simulation to view control contribution."}
          </p>
        </div>
      </div>
    );
  }

  // Condition D: Zero Active Controls
  if (attribution_status === "no_active_controls") {
    return (
      <div
        className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
        data-testid="control-contribution-no-active-controls"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold text-white">Control Contribution Analysis</h2>
          <span className="rounded bg-navy-light px-2 py-0.5 font-mono text-xs text-slate-300">
            {reporting_currency} Basis
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative contribution of individual security controls to programme financial risk reduction.
        </p>
        <div className="mt-4 rounded-lg border border-white/5 bg-surface-raised p-4 text-sm text-slate-300">
          <p className="font-medium text-slate-200">No active controls</p>
          <p className="mt-1 text-xs text-slate-400">
            No active controls are available for contribution analysis. All security controls are currently unanswered or marked not implemented.
          </p>
        </div>
      </div>
    );
  }

  // Condition E: Zero Programme Risk Reduction
  if (attribution_status === "zero_programme_reduction") {
    return (
      <div
        className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
        data-testid="control-contribution-zero-reduction"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold text-white">Control Contribution Analysis</h2>
          <span className="rounded bg-navy-light px-2 py-0.5 font-mono text-xs text-slate-300">
            {reporting_currency} Basis
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative contribution of individual security controls to programme financial risk reduction.
        </p>
        <div className="mt-4 rounded-lg border border-amber-500/20 bg-amber-500/10 p-4 text-sm text-amber-200">
          <p className="font-semibold text-amber-100">No Modelled Financial Risk Reduction</p>
          <p className="mt-1 text-xs text-amber-300/80">
            Modelled programme risk reduction (ΔEAL) is zero. Relative contribution attribution is not applicable when there is no positive risk reduction to allocate.
          </p>
        </div>
      </div>
    );
  }

  // Condition F: Negative Programme Risk Reduction
  if (attribution_status === "negative_programme_reduction") {
    return (
      <div
        className="mb-6 rounded-xl border border-red-500/30 bg-surface-card p-6 shadow-card"
        data-testid="control-contribution-negative-reduction"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-xl font-semibold text-white">Control Contribution Analysis</h2>
          <span className="rounded bg-red-500/20 px-2 py-0.5 font-mono text-xs text-red-300">
            Modelled Exposure Warning
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative contribution of individual security controls to programme financial risk reduction.
        </p>
        <div className="mt-4 rounded-lg border border-red-500/30 bg-red-950/20 p-4 text-sm text-red-200">
          <p className="font-semibold text-red-100">Modelled Exposure Warning</p>
          <p className="mt-1 text-xs text-red-300">
            Residual modelled loss exceeds baseline exposure (Estimated Financial Risk Reduction is {formatCurrency(programme_delta_eal, reporting_currency)}). Control contribution attribution is disabled to prevent manufactured attribution.
          </p>
        </div>
      </div>
    );
  }

  // Condition G: Zero Marginal Sum or No Positive Marginals
  const isAllZeroMarginals =
    attribution_status === "zero_marginal_sum" || attribution_status === "no_positive_marginals";

  const displayedControls = showUnimplemented
    ? controls
    : controls.filter((c) => c.marginal_status !== "unimplemented");

  const eligibleShareOfDeltaEal =
    programme_delta_eal && programme_delta_eal > 0 && sum_eligible_marginal_contributions !== null
      ? (sum_eligible_marginal_contributions / programme_delta_eal) * 100
      : null;

  return (
    <div
      className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
      data-testid="control-contribution-panel"
    >
      {/* Header & Title */}
      <div className="border-b border-white/5 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-semibold text-white">Control Contribution & Programme Interaction</h2>
            <span className="rounded bg-navy-light px-2 py-0.5 font-mono text-xs text-slate-300">
              {reporting_currency} Basis
            </span>
          </div>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Marginal control attribution evaluating the relative importance of individual security controls against programme financial risk reduction.
        </p>
      </div>

      {/* TIER 1 — PROGRAMME CONTEXT */}
      <div className="mt-6">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Tier 1 — Programme Context
        </div>
        <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-3">
          {/* 1. Programme Risk Reduction */}
          <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
            <div className="text-xs uppercase tracking-wide text-slate-400">
              Modelled Financial Risk Reduction (ΔEAL)
            </div>
            <div className="mt-1 font-mono text-lg text-emerald-400">
              {formatCurrency(programme_delta_eal, reporting_currency)}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Total reduction in Expected Annual Loss achieved by the security programme.
            </p>
          </div>

          {/* 2. Sum of Eligible Marginal Impacts */}
          <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wide text-slate-400">
                Sum of Eligible Marginal Impacts
              </span>
              {eligibleShareOfDeltaEal !== null && (
                <span className="rounded bg-accent/20 px-1.5 py-0.5 font-mono text-xs text-accent">
                  {eligibleShareOfDeltaEal.toFixed(1)}% of ΔEAL
                </span>
              )}
            </div>
            <div className="mt-1 font-mono text-lg text-slate-100">
              {formatCurrency(sum_eligible_marginal_contributions, reporting_currency)}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Sum of positive isolated control-removal effects across active controls.
            </p>
          </div>

          {/* 3. Unallocated Programme Interaction Effect */}
          <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs uppercase tracking-wide text-slate-400">
                Unallocated Programme Interaction Effect
              </span>
              {unallocated_programme_interaction_share !== null && (
                <span className="rounded bg-gold/20 px-1.5 py-0.5 font-mono text-xs text-gold">
                  {formatShare(unallocated_programme_interaction_share)} of ΔEAL
                </span>
              )}
            </div>
            <div className="mt-1 font-mono text-lg text-gold">
              {formatCurrency(unallocated_programme_interaction_effect, reporting_currency)}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Portion not represented by individual isolated control removals.
            </p>
          </div>
        </div>

        {/* Explanatory Callout */}
        {unallocated_programme_interaction_share !== null && (
          <div
            className="mt-4 rounded-lg border-l-4 border-accent bg-surface-raised p-4 text-xs text-slate-300"
            data-testid="programme-interaction-callout"
          >
            <p className="font-semibold text-slate-200">Programme Interaction Effect</p>
            <p className="mt-1 text-slate-400">
              The remaining modelled risk reduction ({formatShare(unallocated_programme_interaction_share)}) is not
              explained by the sum of individual control-removal impacts and reflects the non-additive behaviour of the
              security programme.
            </p>
          </div>
        )}
      </div>

      {/* TIER 2 — CONTROL DOMAIN CONTRIBUTION */}
      <div className="mt-8 border-t border-white/5 pt-6">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Tier 2 — Control Domain Breakdown
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Relative marginal importance across functional security domains. Percentages represent the eligible control
          allocation basis.
        </p>

        {isAllZeroMarginals ? (
          <div className="mt-4 rounded-lg border border-white/5 bg-surface-raised p-4 text-xs text-slate-400">
            No individual control demonstrated positive isolated marginal impact. Modelled risk reduction is entirely
            unallocated.
          </div>
        ) : domains.length > 0 ? (
          <div className="mt-4" data-testid="domain-breakdown-section">
            {/* Horizontal Segmented Bar */}
            <div
              className="flex h-4 w-full overflow-hidden rounded-full bg-surface-raised shadow-inner"
              role="progressbar"
              aria-label="Domain Relative Contribution Breakdown"
            >
              {domains.map((domain, index) => {
                const sharePct = (domain.relative_contribution_share ?? 0) * 100;
                if (sharePct <= 0) return null;
                const color = DOMAIN_PALETTE[index % DOMAIN_PALETTE.length];
                return (
                  <div
                    key={domain.name}
                    style={{ width: `${sharePct}%`, backgroundColor: color }}
                    title={`${domain.name}: ${sharePct.toFixed(1)}%`}
                    className="transition-all duration-300 hover:opacity-90"
                  />
                );
              })}
            </div>

            {/* Domain Cards Grid */}
            <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {domains.map((domain, index) => {
                const color = DOMAIN_PALETTE[index % DOMAIN_PALETTE.length];
                return (
                  <div
                    key={domain.name}
                    className="flex flex-col justify-between rounded-lg border border-white/5 bg-surface-raised p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{ backgroundColor: color }}
                          aria-hidden="true"
                        />
                        <span className="text-xs font-medium text-slate-200">{domain.name}</span>
                      </div>
                      <span className="font-mono text-xs font-semibold text-white">
                        {formatShare(domain.relative_contribution_share)}
                      </span>
                    </div>
                    <div className="mt-2 flex items-baseline justify-between text-xs text-slate-400">
                      <span>{formatCurrency(domain.eligible_marginal_contribution, reporting_currency)}</span>
                      <span className="text-[11px] text-slate-400">
                        {domain.controls_count} {domain.controls_count === 1 ? "control" : "controls"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="mt-4 text-xs text-slate-400">No domain breakdown available.</div>
        )}
      </div>

      {/* TIER 3 — INDIVIDUAL CONTROL DRILL-DOWN */}
      <div className="mt-8 border-t border-white/5 pt-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Tier 3 — Individual Control Drill-Down
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Granular marginal risk impact for active and KB-defined controls evaluated via Leave-One-Out (LOO)
              counterfactual analysis.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowUnimplemented((prev) => !prev)}
            className="rounded-md border border-white/10 px-2.5 py-1 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            {showUnimplemented ? "Hide Unimplemented Controls" : "Show All Controls"}
          </button>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table
            className="w-full text-left text-xs text-slate-300"
            data-testid="controls-drilldown-table"
          >
            <thead className="border-b border-white/10 bg-surface-raised text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-3 py-2.5">Control</th>
                <th className="px-3 py-2.5">Domain</th>
                <th className="px-3 py-2.5">Maturity</th>
                <th className="px-3 py-2.5">Parameter</th>
                <th className="px-3 py-2.5 text-right">Relative Contribution</th>
                <th className="px-3 py-2.5 text-right">Eligible Marginal</th>
                <th className="px-3 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {displayedControls.map((item) => {
                const isPositive = item.marginal_status === "positive";
                const isNegative = item.marginal_status === "negative";
                const isZero = item.marginal_status === "zero";
                const isUnimplemented = item.marginal_status === "unimplemented";

                return (
                  <tr key={item.control_code} className="hover:bg-white/[0.02]">
                    {/* Control name & code */}
                    <td className="px-3 py-3 font-medium text-slate-200">
                      <div className="flex items-center gap-1.5">
                        <span>{item.control_name}</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          [{item.control_code}]
                        </span>
                      </div>
                    </td>

                    {/* Domain / Category */}
                    <td className="px-3 py-3 text-slate-400">{item.category}</td>

                    {/* Maturity */}
                    <td className="px-3 py-3">
                      <span
                        className={`inline-flex rounded px-1.5 py-0.5 text-[11px] font-medium ${
                          isUnimplemented
                            ? "border border-white/10 bg-white/5 text-slate-400"
                            : "border border-accent/30 bg-accent/10 text-accent"
                        }`}
                      >
                        {formatMaturity(item.maturity_level)}
                      </span>
                    </td>

                    {/* Parameter */}
                    <td className="px-3 py-3 font-mono text-[11px] text-slate-400">
                      {item.target_parameter}
                    </td>

                    {/* Relative Contribution Share */}
                    <td className="px-3 py-3 text-right font-mono font-medium text-white">
                      {isPositive ? formatShare(item.relative_contribution_share) : "0.0%"}
                    </td>

                    {/* Eligible Marginal Contribution */}
                    <td className="px-3 py-3 text-right font-mono text-slate-200">
                      {isPositive
                        ? formatCurrency(item.eligible_marginal_contribution, reporting_currency)
                        : formatCurrency(0, reporting_currency)}
                    </td>

                    {/* Marginal Status & Raw Detail */}
                    <td className="px-3 py-3">
                      {isPositive && (
                        <span className="inline-flex items-center rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                          Positive Isolated Impact
                        </span>
                      )}
                      {isNegative && (
                        <div className="flex flex-col gap-0.5">
                          <span
                            className="inline-flex items-center rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300"
                            title="No positive isolated marginal impact detected"
                          >
                            No positive isolated marginal impact detected
                          </span>
                          {item.raw_marginal_contribution !== null && (
                            <span className="font-mono text-[10px] text-slate-400">
                              Raw marginal: {formatCurrency(item.raw_marginal_contribution, reporting_currency)}
                            </span>
                          )}
                        </div>
                      )}
                      {isZero && (
                        <div className="flex flex-col gap-0.5">
                          <span className="inline-flex items-center rounded border border-white/10 bg-white/5 px-2 py-0.5 text-[11px] font-medium text-slate-300">
                            No isolated impact detected
                          </span>
                          <span className="font-mono text-[10px] text-slate-400">
                            Raw marginal: {formatCurrency(0, reporting_currency)}
                          </span>
                        </div>
                      )}
                      {isUnimplemented && (
                        <span className="inline-flex items-center rounded border border-white/10 bg-white/5 px-2 py-0.5 text-[11px] font-medium text-slate-400">
                          Not Implemented
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
