import {
  formatCurrency,
  formatNaira,
  InvestmentAnalysisOut,
  parseDecimal,
} from "../../api/investmentAnalysis";

interface BudgetHeadroomBarProps {
  data: InvestmentAnalysisOut;
}

/**
 * QUAN-65 Slice 65.3: Budget Headroom & Surplus/Deficit Component.
 *
 * Renders the authoritative QUAN-64 budget impact metrics:
 * - Annual Cyber Budget
 * - Committed Actual Annualised Spend (from Security Investment ledger)
 * - Remaining Budget Headroom
 * - Prospective Budget Surplus / Deficit
 *
 * Epistemic & Policy Guardrails:
 * - Uses exact approved terminology: "Remaining Budget Headroom", "Prospective Budget Surplus / Deficit" (Rule 8).
 * - Distinguishes actual committed spend vs prospective candidate spend (Rule 9).
 * - Never clamps negative surplus/deficit (Rule 7).
 * - Handles null Annual Cyber Budget with explicit messaging.
 * - Isolates foreign currency without FX conversion and renders approved isolation copy (Rule 11).
 */
export function BudgetHeadroomBar({ data }: BudgetHeadroomBarProps) {
  const { budget_headroom, prospective_annualised_cost, cost_evaluation } = data;

  const budgetNum = parseDecimal(budget_headroom.annual_cyber_budget);
  const committedSpendNum = parseDecimal(budget_headroom.committed_actual_annualised_spend) ?? 0;
  const remainingHeadroomNum = parseDecimal(budget_headroom.remaining_budget_headroom);
  const prospectiveCostNum = parseDecimal(prospective_annualised_cost) ?? 0;
  const surplusDeficitNum = parseDecimal(budget_headroom.prospective_budget_surplus_deficit);

  // Check for foreign currencies in actual investments and candidate costs
  const actualForeign = budget_headroom.non_matching_annualised_actual_spend || {};
  const prospectiveForeign = cost_evaluation?.isolated_foreign_costs || {};

  const allForeignCurrencies = Array.from(
    new Set([...Object.keys(actualForeign), ...Object.keys(prospectiveForeign)])
  );

  const hasForeignSpend = allForeignCurrencies.length > 0;

  const isDeficit = surplusDeficitNum !== null && surplusDeficitNum < 0;
  const isBudgetNull = budgetNum === null;

  // Calculate percentage widths for headroom bar if budget is set
  let committedPct = 0;
  let prospectivePct = 0;
  let surplusPct = 0;

  if (budgetNum && budgetNum > 0) {
    committedPct = Math.min(100, Math.max(0, (committedSpendNum / budgetNum) * 100));
    if (isDeficit) {
      prospectivePct = Math.min(100 - committedPct, Math.max(0, (prospectiveCostNum / budgetNum) * 100));
      surplusPct = 0;
    } else {
      prospectivePct = Math.min(100 - committedPct, Math.max(0, (prospectiveCostNum / budgetNum) * 100));
      surplusPct = Math.max(0, 100 - committedPct - prospectivePct);
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-white/10 bg-surface-card p-6 shadow-card" data-testid="budget-headroom-bar">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/5 pb-3">
        <div>
          <h3 className="text-lg font-semibold text-white">Budget Impact & Headroom Analysis</h3>
          <p className="mt-1 text-xs text-slate-400">
            Authoritative evaluation of prospective candidate spend against current organisation budget headroom.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded bg-navy-light px-2.5 py-1 text-xs font-mono text-slate-300">
            {budget_headroom.actual_investments_count} Committed Investment(s)
          </span>
        </div>
      </div>

      {/* Case A: Budget is configured */}
      {!isBudgetNull ? (
        <div className="space-y-4">
          {/* Key Metric Tiles */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {/* Annual Cyber Budget */}
            <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
              <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                Annual Cyber Budget
              </div>
              <div className="text-[10px] text-slate-500 mt-0.5">Authorised organisational ceiling</div>
              <div className="mt-2 font-mono text-xl font-bold text-slate-100" data-testid="value-annual-budget">
                {formatNaira(budgetNum)}
              </div>
            </div>

            {/* Committed Actual Spend */}
            <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
              <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                Committed Actual Spend
              </div>
              <div className="text-[10px] text-slate-500 mt-0.5">Annualised ledger expenditure</div>
              <div className="mt-2 font-mono text-xl font-bold text-slate-200" data-testid="value-committed-spend">
                {formatNaira(committedSpendNum)}
              </div>
            </div>

            {/* Remaining Budget Headroom */}
            <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
              <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                Remaining Budget Headroom
              </div>
              <div className="text-[10px] text-slate-500 mt-0.5">Budget − Committed Actual Spend</div>
              <div
                className={`mt-2 font-mono text-xl font-bold ${
                  remainingHeadroomNum !== null && remainingHeadroomNum < 0
                    ? "text-rose-400"
                    : "text-slate-100"
                }`}
                data-testid="value-remaining-headroom"
              >
                {formatNaira(remainingHeadroomNum)}
              </div>
            </div>

            {/* Prospective Budget Surplus / Deficit */}
            <div
              className={`rounded-lg border p-4 transition-all ${
                isDeficit
                  ? "border-rose-500/30 bg-rose-500/5"
                  : surplusDeficitNum !== null
                  ? "border-emerald-500/30 bg-emerald-500/5"
                  : "border-white/5 bg-surface-raised"
              }`}
            >
              <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                Prospective Budget {isDeficit ? "Deficit" : "Surplus"}
              </div>
              <div className="text-[10px] text-slate-500 mt-0.5">Headroom − Prospective Spend</div>
              <div
                className={`mt-2 font-mono text-xl font-bold ${
                  isDeficit
                    ? "text-rose-400"
                    : surplusDeficitNum !== null
                    ? "text-emerald-400"
                    : "text-amber-400 text-sm py-1"
                }`}
                data-testid="value-surplus-deficit"
              >
                {surplusDeficitNum !== null
                  ? formatNaira(surplusDeficitNum)
                  : "Cost Data Required"}
              </div>
            </div>
          </div>

          {/* Visual Headroom Bar */}
          <div className="space-y-2 pt-2">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Budget Allocation Progress</span>
              <span className="font-mono text-slate-300">
                {formatNaira(committedSpendNum + prospectiveCostNum)} of {formatNaira(budgetNum)}
              </span>
            </div>

            <div className="h-4 w-full overflow-hidden rounded-full bg-navy-light/80 p-0.5 flex" data-testid="headroom-progress-bar">
              {/* Committed Actual Spend (Gray/Blue) */}
              {committedPct > 0 && (
                <div
                  style={{ width: `${committedPct}%` }}
                  className="h-full bg-slate-500 rounded-l-full transition-all"
                  title={`Committed: ${formatNaira(committedSpendNum)} (${committedPct.toFixed(1)}%)`}
                />
              )}

              {/* Prospective Candidate Spend (Accent Blue) */}
              {prospectivePct > 0 && (
                <div
                  style={{ width: `${prospectivePct}%` }}
                  className={`h-full ${isDeficit ? "bg-rose-500" : "bg-accent"} transition-all`}
                  title={`Prospective: ${formatNaira(prospectiveCostNum)} (${prospectivePct.toFixed(1)}%)`}
                />
              )}

              {/* Remaining Surplus (Emerald) */}
              {surplusPct > 0 && (
                <div
                  style={{ width: `${surplusPct}%` }}
                  className="h-full bg-emerald-500/40 rounded-r-full transition-all"
                  title={`Remaining Surplus: ${formatNaira(surplusDeficitNum)} (${surplusPct.toFixed(1)}%)`}
                />
              )}
            </div>

            <div className="flex flex-wrap items-center gap-6 pt-1 text-xs text-slate-400">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-slate-500 inline-block" />
                <span>Committed Spend: <strong className="font-mono text-slate-200">{formatNaira(committedSpendNum)}</strong></span>
              </div>
              <div className="flex items-center gap-2">
                <span className={`h-2.5 w-2.5 rounded-full ${isDeficit ? "bg-rose-500" : "bg-accent"} inline-block`} />
                <span>Prospective Spend: <strong className="font-mono text-slate-200">{formatNaira(prospectiveCostNum)}</strong></span>
              </div>
              {surplusDeficitNum !== null && !isDeficit && (
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-emerald-500/40 inline-block" />
                  <span>Remaining Surplus: <strong className="font-mono text-emerald-400">{formatNaira(surplusDeficitNum)}</strong></span>
                </div>
              )}
            </div>
          </div>

          {/* Deficit Warning Banner */}
          {isDeficit && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300" data-testid="deficit-warning">
              <div className="flex items-start gap-2">
                <span className="font-bold text-rose-400 uppercase tracking-wider text-[10px] mt-0.5">
                  Budget Deficit Warning:
                </span>
                <p className="leading-relaxed">
                  Prospective investment exceeds available budget headroom by{" "}
                  <strong className="font-mono text-rose-200">{formatNaira(Math.abs(surplusDeficitNum))}</strong>.
                  Negative surplus/deficit is preserved and never clamped.
                </p>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Case B: Null Annual Cyber Budget */
        <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-4 text-xs text-slate-300" data-testid="null-budget-notice">
          <div className="flex items-start gap-2">
            <span className="font-semibold text-amber-400 uppercase tracking-wider text-[10px] mt-0.5">
              Notice:
            </span>
            <div className="space-y-1">
              <p className="font-medium text-slate-200">Annual Cyber Budget is not configured</p>
              <p className="text-slate-400 leading-relaxed">
                Budget headroom and prospective surplus/deficit metrics cannot be calculated without an authorised budget ceiling.
                Committed actual spend is tracked at <strong className="font-mono text-slate-200">{formatNaira(committedSpendNum)}</strong>.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Foreign Currency Isolation Callout (Rule 11) */}
      {hasForeignSpend && (
        <div className="rounded-lg border border-slate-700/50 bg-navy-light/60 p-4 text-xs text-slate-300" data-testid="foreign-currency-isolation">
          <div className="flex items-start gap-2">
            <span className="font-semibold text-slate-400 uppercase tracking-wider text-[10px] mt-0.5">
              Currency Isolation:
            </span>
            <div className="space-y-2">
              <p className="font-medium text-slate-200">
                Foreign spend excluded from NGN totals. FX conversion is not applied.
              </p>
              <div className="space-y-1 text-slate-400 text-[11px]">
                {Object.entries(actualForeign).map(([curr, amt]) => (
                  <div key={`actual-${curr}`}>
                    Committed Actual ({curr}): <span className="font-mono text-slate-200">{formatCurrency(amt, curr)}</span> / yr
                  </div>
                ))}
                {Object.entries(prospectiveForeign).map(([curr, amt]) => (
                  <div key={`prop-${curr}`}>
                    Prospective Candidate ({curr}): <span className="font-mono text-slate-200">{formatCurrency(amt, curr)}</span> / yr
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
