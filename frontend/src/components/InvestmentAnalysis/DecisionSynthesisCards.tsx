import {
  formatNaira,
  formatRatio,
  InvestmentAnalysisOut,
  parseDecimal,
} from "../../api/investmentAnalysis";

interface DecisionSynthesisCardsProps {
  data: InvestmentAnalysisOut;
}

/**
 * QUAN-65 Slice 65.2: Executive Decision Synthesis Cards.
 *
 * Renders the authoritative QUAN-64 executive decision synthesis metrics:
 * 1. Estimated Financial Risk Reduction (before insurance recovery)
 * 2. Prospective Annualised Investment
 * 3. Modelled Net Benefit
 * 4. Cost Effectiveness
 * 5. Maximum Justifiable Expenditure
 *
 * Epistemic & Policy Guardrails:
 * - Uses exact approved financial terminology (Rule 8).
 * - "Modelled Net Programme Value" is strictly forbidden here (reserved for retrospective).
 * - Banned terms: "money saved", "cash savings", "avoided losses", "guaranteed return".
 * - Mandatory qualifier: "(before insurance recovery)" on loss and delta metrics.
 * - Negative values are never clamped (Rule 7).
 * - Clear visual distinction between actual accounting and prospective What-If estimates (Rule 9).
 */
export function DecisionSynthesisCards({ data }: DecisionSynthesisCardsProps) {
  const deltaEal = data.delta_eal;
  const isDecisionReady = data.decision_ready;

  const netBenefitNum = parseDecimal(data.modelled_net_benefit);
  const costEffectivenessNum = parseDecimal(data.cost_effectiveness);
  const prospectiveCostNum = parseDecimal(data.prospective_annualised_cost);
  const breakevenNum = parseDecimal(data.breakeven_expenditure);

  const isDeltaNegative = deltaEal < 0;
  const isNetBenefitNegative = netBenefitNum !== null && netBenefitNum < 0;

  return (
    <div className="space-y-4" data-testid="decision-synthesis-cards">
      {/* Executive Narrative Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/5 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-lg font-semibold text-white">Executive Decision Synthesis</h3>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold tracking-wide ${
                isDecisionReady
                  ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                  : "bg-amber-500/10 text-amber-400 border border-amber-500/20"
              }`}
              data-testid="decision-readiness-badge"
            >
              {isDecisionReady ? "Decision Ready" : "Decision Incomplete — Cost Data Required"}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Modelled future posture compared against current residual baseline. Prospective figures are transient simulations and do not mutate actual investment records.
          </p>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {/* Card 1: Estimated Financial Risk Reduction */}
        <div
          className={`rounded-xl border p-5 shadow-card transition-all ${
            isDeltaNegative
              ? "border-rose-500/30 bg-surface-card"
              : "border-white/10 bg-surface-card"
          }`}
          data-testid="card-risk-reduction"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs uppercase tracking-wider text-slate-400 font-medium">
              Estimated Financial Risk Reduction
            </span>
            <span className="rounded bg-navy-light px-2 py-0.5 text-[10px] font-mono text-slate-400">
              ΔEAL
            </span>
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            (before insurance recovery)
          </div>

          <div
            className={`mt-3 font-mono text-2xl font-bold ${
              isDeltaNegative
                ? "text-rose-400"
                : deltaEal > 0
                ? "text-emerald-400"
                : "text-slate-100"
            }`}
            data-testid="value-delta-eal"
          >
            {formatNaira(deltaEal)}
          </div>

          <p className="mt-2 text-xs text-slate-400 leading-relaxed">
            {isDeltaNegative ? (
              <span className="text-rose-300 font-medium">
                Modelled risk increase: prospective security changes exhibit higher expected loss. Negative delta is preserved.
              </span>
            ) : deltaEal > 0 ? (
              "Modelled reduction in Expected Annual Loss between current and prospective states."
            ) : (
              "No change in modelled annual expected loss."
            )}
          </p>
        </div>

        {/* Card 2: Prospective Annualised Investment */}
        <div
          className="rounded-xl border border-white/10 bg-surface-card p-5 shadow-card"
          data-testid="card-prospective-cost"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs uppercase tracking-wider text-slate-400 font-medium">
              Prospective Annualised Investment
            </span>
            <span className="rounded bg-navy-light px-2 py-0.5 text-[10px] font-medium text-accent">
              What-If
            </span>
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            (candidate expenditure)
          </div>

          <div
            className="mt-3 font-mono text-2xl font-bold text-slate-100"
            data-testid="value-prospective-cost"
          >
            {formatNaira(data.prospective_annualised_cost)}
          </div>

          <div className="mt-2 flex items-center gap-4 text-xs text-slate-400">
            <div>
              CAPEX:{" "}
              <span className="font-mono text-slate-300 font-medium">
                {formatNaira(data.cost_evaluation.total_annualised_capex)}
              </span>
            </div>
            <div>
              OPEX:{" "}
              <span className="font-mono text-slate-300 font-medium">
                {formatNaira(data.cost_evaluation.total_annualised_opex)}
              </span>
            </div>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Combined candidate expenditure amortised across asset lifetimes and operating periods.
          </p>
        </div>

        {/* Card 3: Modelled Net Benefit */}
        <div
          className={`rounded-xl border p-5 shadow-card transition-all ${
            !isDecisionReady
              ? "border-dashed border-amber-500/30 bg-surface-card"
              : isNetBenefitNegative
              ? "border-rose-500/30 bg-surface-card"
              : "border-white/10 bg-surface-card"
          }`}
          data-testid="card-net-benefit"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs uppercase tracking-wider text-slate-400 font-medium">
              Modelled Net Benefit
            </span>
            <span className="rounded bg-navy-light px-2 py-0.5 text-[10px] font-mono text-slate-400">
              ΔEAL − C_prop
            </span>
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            (before insurance recovery)
          </div>

          <div
            className={`mt-3 font-mono text-2xl font-bold ${
              !isDecisionReady
                ? "text-amber-400 text-lg py-1"
                : isNetBenefitNegative
                ? "text-rose-400"
                : "text-emerald-400"
            }`}
            data-testid="value-net-benefit"
          >
            {isDecisionReady ? formatNaira(data.modelled_net_benefit) : "Cost Data Required"}
          </div>

          <p className="mt-2 text-xs text-slate-400 leading-relaxed">
            {!isDecisionReady ? (
              <span className="text-amber-300/90">
                Unavailable until candidate costs are provided for all proposed controls.
              </span>
            ) : isNetBenefitNegative ? (
              <span className="text-rose-300 font-medium">
                Prospective investment exceeds estimated risk reduction by{" "}
                {formatNaira(Math.abs(netBenefitNum!))}.
              </span>
            ) : (
              "Net probabilistic return over annualised investment costs."
            )}
          </p>
        </div>

        {/* Card 4: Cost Effectiveness */}
        <div
          className={`rounded-xl border p-5 shadow-card transition-all ${
            !isDecisionReady
              ? "border-dashed border-amber-500/30 bg-surface-card"
              : "border-white/10 bg-surface-card"
          }`}
          data-testid="card-cost-effectiveness"
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs uppercase tracking-wider text-slate-400 font-medium">
              Cost Effectiveness
            </span>
            <span className="rounded bg-navy-light px-2 py-0.5 text-[10px] font-mono text-slate-400">
              ΔEAL ÷ C_prop
            </span>
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            (benefit-to-cost ratio)
          </div>

          <div
            className={`mt-3 font-mono text-2xl font-bold ${
              !isDecisionReady
                ? "text-amber-400 text-lg py-1"
                : costEffectivenessNum !== null && costEffectivenessNum < 1
                ? "text-rose-400"
                : costEffectivenessNum !== null
                ? "text-emerald-400"
                : "text-slate-400 text-lg py-1"
            }`}
            data-testid="value-cost-effectiveness"
          >
            {!isDecisionReady
              ? "Cost Data Required"
              : prospectiveCostNum === 0
              ? "—"
              : formatRatio(data.cost_effectiveness)}
          </div>

          <p className="mt-2 text-xs text-slate-400 leading-relaxed">
            {!isDecisionReady ? (
              <span className="text-amber-300/90">
                Requires complete candidate costs to compute ratio.
              </span>
            ) : prospectiveCostNum === 0 ? (
              <span className="text-slate-400 italic">
                Indeterminate (zero prospective investment).
              </span>
            ) : costEffectivenessNum !== null && costEffectivenessNum >= 1 ? (
              `Every ₦1 invested delivers ${formatNaira(costEffectivenessNum)} in modelled risk reduction.`
            ) : (
              "Less than 1x return: investment exceeds modelled risk reduction."
            )}
          </p>
        </div>

        {/* Card 5: Maximum Justifiable Expenditure */}
        <div
          className="rounded-xl border border-white/10 bg-surface-card p-5 shadow-card sm:col-span-2 lg:col-span-2"
          data-testid="card-breakeven"
        >
          <div className="flex items-start justify-between gap-2">
            <div>
              <span className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                Maximum Justifiable Expenditure
              </span>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Breakeven expenditure ceiling (before insurance recovery)
              </div>
            </div>
            <span className="rounded bg-navy-light px-2 py-0.5 text-[10px] font-mono text-gold">
              Breakeven
            </span>
          </div>

          <div className="mt-3 flex flex-wrap items-baseline gap-3">
            <div
              className="font-mono text-2xl font-bold text-gold"
              data-testid="value-breakeven"
            >
              {breakevenNum !== null ? formatNaira(breakevenNum) : formatNaira(deltaEal)}
            </div>
            <span className="text-xs text-slate-400">
              annual expenditure limit
            </span>
          </div>

          <p className="mt-2 text-xs text-slate-400 leading-relaxed">
            The maximum annualised amount this organisation could spend on this control package while still achieving a non-negative Net Benefit. Equal to Estimated Financial Risk Reduction (ΔEAL).
          </p>
        </div>
      </div>
    </div>
  );
}
