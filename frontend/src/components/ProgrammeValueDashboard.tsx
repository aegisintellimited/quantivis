import { Link } from "react-router-dom";

import { ProgrammeValueOut } from "../api/programmeValue";
import { formatNaira } from "./LossFigure";

interface ProgrammeValueDashboardProps {
  assessmentId: string;
  data: ProgrammeValueOut;
}

function formatCurrency(amount: number, currency: string): string {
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

/**
 * QUAN-55: Executive Programme Value Dashboard.
 *
 * Connects QUAN-53 (Baseline & Residual Paired Simulation) with QUAN-54 (Security Investment Ledger)
 * to present the executive financial bridge:
 *   Baseline EAL − Residual EAL = Estimated Financial Risk Reduction
 *   Estimated Financial Risk Reduction − Annualised Actual Security Investment = Modelled Net Programme Value
 *   Estimated Financial Risk Reduction ÷ Annualised Actual Security Investment = Cost Effectiveness
 *
 * Epistemic Guardrails Enforced:
 * - All calculations are performed on the backend; the frontend performs zero financial math.
 * - Gross of insurance / before insurance recovery on all figures (ADR-010).
 * - No claims of "money saved", "actual savings", or control-level causal claims.
 * - Negative values are never clamped.
 * - Unrecorded actual investment produces explicit messaging, never zero-cost cybersecurity.
 * - Reference costs and foreign currency spend are isolated and never blended into the primary NGN denominator.
 */
export function ProgrammeValueDashboard({ assessmentId, data }: ProgrammeValueDashboardProps) {
  const {
    reporting_currency,
    has_simulation,
    has_matching_actual_investments,
    baseline_exposure,
    residual_exposure,
    risk_reduction,
    investment_summary,
    programme_value,
  } = data;

  if (!has_simulation || !baseline_exposure || !residual_exposure || !risk_reduction) {
    return (
      <div className="mb-6 rounded-xl border border-white/10 bg-surface-card p-6 shadow-card" data-testid="programme-value-no-simulation">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-white">Programme Value Summary</h2>
            <p className="mt-1 text-xs text-slate-400">
              Modelled financial risk comparison between inherent baseline exposure and calibrated residual exposure.
            </p>
          </div>
          <Link
            to={`/assessments/${assessmentId}/investments`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Security Investments Ledger
          </Link>
        </div>
        <div className="mt-4 rounded-lg border border-white/5 bg-surface-raised p-4 text-sm text-slate-300">
          <p className="font-medium text-slate-200">Simulation required</p>
          <p className="mt-1 text-xs text-slate-400">
            A simulation has not yet been executed for this assessment. Run a simulation to model baseline exposure,
            residual exposure, and determine the Estimated Financial Risk Reduction.
          </p>
        </div>
      </div>
    );
  }

  const deltaEal = risk_reduction.estimated_financial_risk_reduction;
  const netValue = programme_value.modelled_net_programme_value;
  const costEff = programme_value.cost_effectiveness;
  const annualisedSpend = investment_summary.annualised_actual_investment;

  // Foreign currencies present
  const foreignCurrencies = Object.keys(investment_summary.non_matching_annualised_actual_spend);
  // Reference cost currencies present
  const refCurrencies = Object.keys(investment_summary.annualised_reference_cost_by_currency);

  return (
    <div className="mb-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card" data-testid="programme-value-dashboard">
      {/* Header & Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-semibold text-white">Programme Value Summary</h2>
            <span className="rounded bg-navy-light px-2 py-0.5 font-mono text-xs text-slate-300">
              {reporting_currency} Basis
            </span>
            {investment_summary.reference_investments_count > 0 && !has_matching_actual_investments && (
              <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
                Estimated via Reference Costs
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Authoritative executive synthesis connecting paired Monte Carlo risk reduction with organisation-recorded security investments.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to={`/assessments/${assessmentId}/investment-analysis`}
            className="rounded-md border border-accent/40 bg-accent/10 px-3 py-1.5 text-xs font-medium text-accent hover:bg-accent/20"
          >
            What-If Investment Analysis
          </Link>
          <Link
            to={`/assessments/${assessmentId}/investments`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Security Investments Ledger ({investment_summary.actual_investments_count} actual / {investment_summary.reference_investments_count} reference)
          </Link>
        </div>
      </div>

      {/* Executive Narrative Card (CEO / Board View) */}
      <div className="mt-5 rounded-lg border border-accent/20 bg-accent/5 p-4 text-sm text-slate-200" data-testid="executive-narrative">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-accent-light">Executive Financial Narrative</h3>
        <p className="mt-2 leading-relaxed text-slate-300">
          Our modelled inherent baseline exposure was{" "}
          <strong className="font-mono text-white">
            {baseline_exposure.eal_mean !== null ? formatNaira(baseline_exposure.eal_mean) : "—"}
          </strong>
          . Our security programme leaves us with a residual exposure of{" "}
          <strong className="font-mono text-white">
            {residual_exposure.eal_mean !== null ? formatNaira(residual_exposure.eal_mean) : "—"}
          </strong>
          . The difference indicates a{" "}
          <span className="text-emerald-300 font-medium">modelled financial risk reduction</span> of{" "}
          <strong className="font-mono text-emerald-200">
            {deltaEal !== null ? formatNaira(deltaEal) : "—"}
          </strong>{" "}
          (before insurance recovery).
          {has_matching_actual_investments ? (
            <>
              {" "}Against our recorded annualised security investment of{" "}
              <strong className="font-mono text-white">{formatNaira(annualisedSpend)}</strong>, the{" "}
              <strong className="text-white">Modelled Net Programme Value</strong> is{" "}
              <strong
                className={`font-mono ${
                  netValue !== null && netValue < 0 ? "text-rose-300" : "text-emerald-300"
                }`}
              >
                {netValue !== null ? formatNaira(netValue) : "—"}
              </strong>
              , representing a{" "}
              <strong className="text-white">Cost Effectiveness</strong> ratio of{" "}
              <strong className="font-mono text-white">
                {costEff !== null ? costEff.toFixed(2) : "—"}x
              </strong>
              .
            </>
          ) : (
            <>
              {" "}
              <span className="text-amber-300">
                No matching actual security investment expenditure in {reporting_currency} has been recorded for this assessment.
                Modelled Net Programme Value and Cost Effectiveness cannot be evaluated without recorded expenditure data.
              </span>
            </>
          )}
        </p>
      </div>

      {/* Core Executive Financial Bridge (CFO / CRO Waterfall) */}
      <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6" data-testid="financial-bridge-grid">
        {/* 1. Baseline Exposure */}
        <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Baseline Exposure</div>
          <div className="mt-1 text-xs text-slate-500">Inherent Reference Model v1</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Baseline Expected Annual Loss (before insurance recovery)</div>
            <div className="mt-1 font-mono text-lg font-medium text-slate-100">
              {baseline_exposure.eal_mean !== null ? formatNaira(baseline_exposure.eal_mean) : "—"}
            </div>
          </div>
          {baseline_exposure.p95 !== null && (
            <div className="mt-2 border-t border-white/5 pt-1 text-[11px] text-slate-400">
              <span className="text-slate-500">Baseline P95 (before insurance recovery): </span>
              <span className="font-mono text-slate-300">{formatNaira(baseline_exposure.p95)}</span>
            </div>
          )}
          {baseline_exposure.p99 !== null && (
            <div className="text-[11px] text-slate-400">
              <span className="text-slate-500">Baseline P99 (before insurance recovery): </span>
              <span className="font-mono text-slate-300">{formatNaira(baseline_exposure.p99)}</span>
            </div>
          )}
        </div>

        {/* 2. Residual Exposure */}
        <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Residual Exposure</div>
          <div className="mt-1 text-xs text-slate-500">Calibrated Organisation State</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Residual Expected Annual Loss (before insurance recovery)</div>
            <div className="mt-1 font-mono text-lg font-medium text-slate-100">
              {residual_exposure.eal_mean !== null ? formatNaira(residual_exposure.eal_mean) : "—"}
            </div>
          </div>
          {residual_exposure.p95 !== null && (
            <div className="mt-2 border-t border-white/5 pt-1 text-[11px] text-slate-400">
              <span className="text-slate-500">Residual P95 (before insurance recovery): </span>
              <span className="font-mono text-slate-300">{formatNaira(residual_exposure.p95)}</span>
            </div>
          )}
          {residual_exposure.p99 !== null && (
            <div className="text-[11px] text-slate-400">
              <span className="text-slate-500">Residual P99 (before insurance recovery): </span>
              <span className="font-mono text-slate-300">{formatNaira(residual_exposure.p99)}</span>
            </div>
          )}
        </div>

        {/* 3. Estimated Financial Risk Reduction */}
        <div className="rounded-lg border border-emerald-500/20 bg-emerald-950/15 p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">Estimated Financial Risk Reduction</div>
          <div className="mt-1 text-xs text-emerald-400/70">ΔEAL (Baseline − Residual)</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-emerald-400/80">Estimated Financial Risk Reduction (before insurance recovery)</div>
            <div
              className={`mt-1 font-mono text-lg font-semibold ${
                deltaEal !== null && deltaEal < 0 ? "text-rose-300" : "text-emerald-300"
              }`}
            >
              {deltaEal !== null ? formatNaira(deltaEal) : "—"}
            </div>
          </div>
          {risk_reduction.delta_p95 !== null && (
            <div className="mt-2 border-t border-emerald-500/10 pt-1 text-[11px] text-emerald-400/80">
              <span className="text-emerald-500/70">ΔP95 (before insurance recovery): </span>
              <span className="font-mono text-emerald-200">{formatNaira(risk_reduction.delta_p95)}</span>
            </div>
          )}
          {risk_reduction.delta_p99 !== null && (
            <div className="text-[11px] text-emerald-400/80">
              <span className="text-emerald-500/70">ΔP99 (before insurance recovery): </span>
              <span className="font-mono text-emerald-200">{formatNaira(risk_reduction.delta_p99)}</span>
            </div>
          )}
          <p className="mt-2 text-[10px] text-slate-400">
            A modelled reduction in expected annual loss across simulated trials — not a prediction or commercial guarantee.
          </p>
        </div>

        {/* 4. Annualised Actual Security Investment */}
        <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Actual Investment</div>
          <div className="mt-1 text-xs text-slate-500">Annual Run-Rate & Amortisation</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Annualised Actual Investment</div>
            <div className="mt-1 font-mono text-lg font-medium text-slate-100">
              {has_matching_actual_investments ? formatNaira(annualisedSpend) : "Not recorded"}
            </div>
          </div>
          {has_matching_actual_investments ? (
            <div className="mt-2 border-t border-white/5 pt-1 text-[11px] text-slate-400">
              <div>OPEX: {formatNaira(investment_summary.annualised_actual_opex)}</div>
              <div>CAPEX: {formatNaira(investment_summary.annualised_actual_capex)}</div>
            </div>
          ) : (
            <div className="mt-2 border-t border-white/5 pt-1 text-[11px] text-amber-400/80">
              No matching spend recorded
            </div>
          )}
        </div>

        {/* 5. Modelled Net Programme Value */}
        <div
          className={`rounded-lg border p-4 ${
            netValue !== null && netValue < 0
              ? "border-rose-500/20 bg-rose-950/15"
              : "border-white/10 bg-surface-raised"
          }`}
        >
          <div
            className={`text-xs font-semibold uppercase tracking-wider ${
              netValue !== null && netValue < 0 ? "text-rose-400" : "text-slate-300"
            }`}
          >
            Net Programme Value
          </div>
          <div className="mt-1 text-xs text-slate-500">Reduction − Investment</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Modelled Net Value</div>
            <div
              className={`mt-1 font-mono text-lg font-semibold ${
                netValue === null
                  ? "text-slate-500"
                  : netValue < 0
                  ? "text-rose-300"
                  : "text-emerald-300"
              }`}
            >
              {netValue !== null ? formatNaira(netValue) : "—"}
            </div>
          </div>
          <p className="mt-2 border-t border-white/5 pt-1 text-[11px] text-slate-500">
            {netValue === null ? "Requires recorded investment" : netValue < 0 ? "Investment exceeds reduction" : "Net economic benefit"}
          </p>
        </div>

        {/* 6. Cost Effectiveness */}
        <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Cost Effectiveness</div>
          <div className="mt-1 text-xs text-slate-500">Reduction ÷ Investment</div>
          <div className="mt-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Cost-Effectiveness Ratio</div>
            <div
              className={`mt-1 font-mono text-lg font-semibold ${
                costEff === null
                  ? "text-slate-500"
                  : costEff < 0
                  ? "text-rose-300"
                  : "text-accent-light"
              }`}
            >
              {costEff !== null ? `${costEff.toFixed(2)}x` : "—"}
            </div>
          </div>
          <p className="mt-2 border-t border-white/5 pt-1 text-[11px] text-slate-500">
            {costEff === null ? "Requires recorded investment" : "₦ of risk reduction per ₦ spent"}
          </p>
        </div>
      </div>

      {/* Multi-Currency & Reference Cost Callouts */}
      {(foreignCurrencies.length > 0 || refCurrencies.length > 0) && (
        <div className="mt-4 flex flex-col gap-2 rounded-lg border border-white/5 bg-surface-raised p-3 text-xs text-slate-400">
          {foreignCurrencies.length > 0 && (
            <div className="flex items-center gap-2">
              <span className="rounded bg-navy-light px-2 py-0.5 font-medium text-slate-300">Foreign Spend Isolated</span>
              <span>
                Additional actual spend recorded in other currencies (not converted to {reporting_currency}):{" "}
                {foreignCurrencies.map((curr) => `${formatCurrency(investment_summary.non_matching_annualised_actual_spend[curr], curr)} (${curr})`).join(", ")}.
              </span>
            </div>
          )}
          {refCurrencies.length > 0 && (
            <div className="flex items-center gap-2">
              <span className="rounded bg-navy-light px-2 py-0.5 font-medium text-slate-300">Reference Benchmark Costs</span>
              <span>
                Reference/typical benchmark costs recorded separately:{" "}
                {refCurrencies.map((curr) => `${formatCurrency(investment_summary.annualised_reference_cost_by_currency[curr], curr)} (${curr})`).join(", ")}.
                Reference costs are excluded from actual investment calculations.
              </span>
            </div>
          )}
        </div>
      )}

      {/* Mandatory Regulatory & Provenance Qualifier */}
      <div className="mt-4 border-t border-white/5 pt-3 text-[11px] leading-relaxed text-slate-400">
        <p>
          <strong className="text-slate-300">Provenance & Methodology:</strong> {programme_value.qualifier}
          {" "}Estimated Financial Risk Reduction is a modelled statistical indicator derived from paired Monte Carlo simulation
          of inherent baseline exposure versus calibrated residual controls across 10,000 trials — not a historical loss record,
          accounting ledger balance, or guaranteed financial return. Security expenditure reflects organisation-recorded ledger items
          normalised to an annual run-rate (OPEX: 365.25 elapsed days run-rate; CAPEX: economic amortisation lifetime).
        </p>
      </div>
    </div>
  );
}
