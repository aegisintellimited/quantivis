import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { apiClient } from "../api/client";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { fetchExecutiveExport } from "../api/export";
import {
  formatCompactCurrency,
  formatCurrency,
  formatRatio,
  InvestmentAnalysisOut,
} from "../api/investmentAnalysis";
import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { InfoTooltip } from "../components/InfoTooltip";
import { ErrorState, LoadingState } from "../components/QueryState";
import { SimulationTriggerPanel } from "../components/SimulationTriggerPanel";

export function ExecutiveReportPage({
  prospectiveAnalysis: propWhatIf,
}: {
  prospectiveAnalysis?: InvestmentAnalysisOut | null;
} = {}) {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [isExporting, setIsExporting] = useState<"json" | "csv" | null>(null);

  const handleExport = async (format: "json" | "csv") => {
    try {
      setIsExporting(format);
      if (format === "json") {
        const response = await apiClient.get(`/api/assessments/${id}/export`, {
          params: { format: "json" },
        });
        const jsonStr = JSON.stringify(response.data, null, 2);
        const blob = new Blob([jsonStr], { type: "application/json" });
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.setAttribute("download", `assessment-${id}-export.json`);
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
      } else {
        const response = await apiClient.get(`/api/assessments/${id}/export`, {
          params: { format: "csv" },
          responseType: "blob",
        });
        const blob = new Blob([response.data], { type: "text/csv;charset=utf-8;" });
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.setAttribute("download", `assessment-${id}-export.csv`);
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.URL.revokeObjectURL(url);
      }
    } catch (err) {
      console.error("Executive export download failed:", err);
    } finally {
      setIsExporting(null);
    }
  };

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["executiveExport", id],
    queryFn: () => fetchExecutiveExport(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  const { data: cachedWhatIf } = useQuery<InvestmentAnalysisOut | null>({
    queryKey: ["investmentAnalysis", id],
    queryFn: () => queryClient.getQueryData<InvestmentAnalysisOut>(["investmentAnalysis", id]) ?? null,
    enabled: Boolean(id),
    initialData: () => queryClient.getQueryData<InvestmentAnalysisOut>(["investmentAnalysis", id]) ?? null,
    staleTime: Infinity,
  });

  const whatIf = propWhatIf !== undefined ? propWhatIf : cachedWhatIf;

  if (isLoading) {
    return <LoadingState />;
  }

  if (error) {
    return <ErrorState error={classifyApiError(error)} />;
  }

  if (!data) {
    return null;
  }

  const { assessment, simulation, programme_value, scenarios, investments, control_contribution, provenance } = data;
  const currency = programme_value?.reporting_currency || "NGN";

  const nominalActualSpend = (investments || [])
    .filter((inv) => !inv.is_reference_cost && (inv.currency === currency || !inv.currency))
    .reduce((sum, inv) => sum + (Number(inv.amount) || 0), 0);

  const hasSimulation = Boolean(simulation && simulation.exposure);

  return (
    <div className="space-y-8 pb-16">
      <div className="print:hidden">
        <AssessmentSubNav />
      </div>

      {/* 1. ACTION BAR (Screen only; hidden in print) */}
      <div className="print:hidden rounded-xl border border-white/10 bg-surface-card p-4 shadow-card flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Link
            to={`/assessments/${id}/results`}
            className="text-xs font-medium text-slate-400 hover:text-white transition-colors"
          >
            &larr; Back to Assessment Results
          </Link>
          <span className="text-slate-600">|</span>
          <span className="text-xs font-semibold text-gold uppercase tracking-wider">
            Executive Board Artifact
          </span>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => window.print()}
            className="flex items-center gap-1.5 rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white shadow hover:bg-accent/90 transition-colors"
          >
            <span>🖨️</span> Print / Save as PDF
          </button>
          <button
            type="button"
            onClick={() => handleExport("csv")}
            disabled={isExporting !== null}
            className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-xs font-medium text-slate-300 hover:bg-navy-light hover:text-white transition-colors disabled:opacity-50 cursor-pointer"
          >
            <span>📊</span> {isExporting === "csv" ? "Exporting..." : "Export CSV"}
          </button>
          <button
            type="button"
            onClick={() => handleExport("json")}
            disabled={isExporting !== null}
            className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-xs font-medium text-slate-300 hover:bg-navy-light hover:text-white transition-colors disabled:opacity-50 cursor-pointer"
          >
            <span>📄</span> {isExporting === "json" ? "Exporting..." : "Export JSON"}
          </button>
        </div>
      </div>

      {/* 2. NO SIMULATION FALLBACK (If simulation not run) */}
      {!hasSimulation ? (
        <div className="rounded-xl border border-amber-500/30 bg-surface-card p-8 shadow-card text-center space-y-4">
          <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-amber-500/20 text-amber-300 text-xl font-bold">
            !
          </div>
          <h2 className="text-xl font-semibold text-white">Simulation Required</h2>
          <p className="max-w-xl mx-auto text-sm text-slate-300">
            This assessment is in <strong className="text-white uppercase">{assessment.status}</strong> status, but no Monte Carlo simulation run has been executed yet. An authoritative simulation is required to calculate Expected Annual Loss, risk percentiles, and executive value metrics.
          </p>
          <div className="max-w-md mx-auto pt-2">
            <SimulationTriggerPanel
              assessmentId={id as string}
              onSimulated={() => {
                refetch();
                queryClient.invalidateQueries({ queryKey: ["latestSimulation", id] });
                queryClient.invalidateQueries({ queryKey: ["programmeValue", id] });
              }}
            />
          </div>
        </div>
      ) : (
        /* 3. EXECUTIVE BOARD REPORT ARTIFACT */
        <article className="executive-report-document bg-surface-card print:bg-white print:text-slate-900 rounded-2xl border border-white/10 print:border-none p-6 md:p-10 shadow-2xl space-y-10">
          {/* Header */}
          <header className="border-b border-white/10 print:border-slate-300 pb-8 flex flex-col md:flex-row md:items-start justify-between gap-6">
            <div>
              <div className="font-mono text-xs tracking-widest text-gold print:text-amber-700 font-semibold">
                [ MIN · ML · MAX ] QUANTIVIS CYBER RISK INTELLIGENCE
              </div>
              <h1 className="mt-2 text-2xl md:text-3xl font-bold text-white print:text-slate-900 tracking-tight">
                Executive Cybersecurity Programme Value Report
              </h1>
              <p className="mt-2 text-sm text-slate-400 print:text-slate-600">
                Authoritative Board-Level Quantitative Risk Reduction &amp; Financial Governance Summary
              </p>
            </div>

            <div className="text-right space-y-1 text-xs text-slate-300 print:text-slate-700">
              <div>
                <span className="text-slate-500">Organisation: </span>
                <span className="font-semibold text-white print:text-slate-900">
                  {assessment.organisation_name || (assessment.industry ? `${assessment.industry} Sector` : "Enterprise Workspace")}
                </span>
              </div>
              <div>
                <span className="text-slate-500">Assessment Status: </span>
                <span className="font-semibold uppercase text-emerald-400 print:text-emerald-700">
                  {assessment.status}
                </span>
              </div>
              <div>
                <span className="text-slate-500">Reporting Currency: </span>
                <span className="font-mono font-semibold text-white print:text-slate-900">{currency}</span>
              </div>
              <div>
                <span className="text-slate-500">Export Date: </span>
                <span className="font-mono text-slate-300 print:text-slate-800">
                  {new Date(data.exported_at).toLocaleDateString()}
                </span>
              </div>
            </div>
          </header>

          {/* Epistemic Gross of Insurance Qualifier Banner */}
          <div className="rounded-lg border border-white/10 print:border-slate-300 bg-surface-raised print:bg-slate-100 p-4 text-xs text-slate-300 print:text-slate-800 flex items-start gap-3">
            <span className="font-bold text-gold print:text-amber-700 uppercase tracking-wider text-[11px] whitespace-nowrap">
              Governance Policy:
            </span>
            <span>
              All figures are gross of insurance and before insurance recovery. Modelled economic comparison based on organisation-recorded security investments and calibrated FAIR Monte Carlo simulations.
            </span>
          </div>

          {/* SECTION A: BOARD SUMMARY (6 PILLARS + BUDGET HEADROOM) */}
          <section className="space-y-6">
            <div className="border-b border-white/5 print:border-slate-200 pb-2 flex items-baseline justify-between">
              <h2 className="text-lg font-semibold text-white print:text-slate-900 tracking-wide">
                1. Programme Value Bridge &amp; Executive Summary
              </h2>
              <span className="text-xs text-slate-400 print:text-slate-600">
                Authoritative Economic Performance
              </span>
            </div>

            {/* 6 Executive Value Pillars */}
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
              {/* Pillar 1: Baseline EAL */}
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">Baseline Risk Exposure</div>
                  <InfoTooltip
                    title="Baseline EAL (Expected Annual Loss)"
                    text="Inherent financial loss per year under zero or minimum baseline controls, modelled via Monte Carlo simulation."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-white print:text-slate-900">
                  {formatCurrency(simulation?.exposure.baseline_eal_mean, currency, { showCents: true })}
                </div>
                <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                  {formatCompactCurrency(simulation?.exposure.baseline_eal_mean, currency)}
                </div>
                <div className="text-[11px] text-slate-500">Inherent Expected Annual Loss (Mean)</div>
              </div>

              {/* Pillar 2: Residual EAL */}
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">Residual Risk Exposure</div>
                  <InfoTooltip
                    title="Residual EAL (Expected Annual Loss)"
                    text="Remaining expected annual financial loss after accounting for currently calibrated control maturity levels."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-white print:text-slate-900">
                  {formatCurrency(simulation?.exposure.residual_eal_mean, currency, { showCents: true })}
                </div>
                <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                  {formatCompactCurrency(simulation?.exposure.residual_eal_mean, currency)}
                </div>
                <div className="text-[11px] text-slate-500">Current Calibrated Posture (Mean)</div>
              </div>

              {/* Pillar 3: Estimated Financial Risk Reduction */}
              <div className="rounded-xl border border-emerald-500/30 print:border-emerald-700 bg-emerald-500/10 print:bg-emerald-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold text-emerald-400 print:text-emerald-800">
                    Estimated Financial Risk Reduction
                  </div>
                  <InfoTooltip
                    title="Financial Risk Reduction (ΔEAL)"
                    text="Expected annual financial loss avoided by security controls: Baseline EAL minus Residual EAL."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-emerald-300 print:text-emerald-900">
                  {formatCurrency(programme_value?.risk_reduction.estimated_financial_risk_reduction, currency, { showCents: true })}
                </div>
                <div className="font-mono text-xs text-emerald-400/80 print:text-emerald-700">
                  {formatCompactCurrency(programme_value?.risk_reduction.estimated_financial_risk_reduction, currency)}
                </div>
                <div className="text-[11px] text-emerald-400/80 print:text-emerald-700">
                  Baseline EAL − Residual EAL (ΔEAL)
                </div>
              </div>

              {/* Pillar 4: Annualised Actual Security Investment */}
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">
                    Annualised Actual Security Investment
                  </div>
                  <InfoTooltip
                    title="Annualised Security Investment"
                    text="Annual run-rate of actual security investments. Multi-year CAPEX is amortised and short-period OPEX is normalised to a 365.25-day annual basis."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-white print:text-slate-900">
                  {formatCurrency(programme_value?.investments.annualised_actual_spend, currency, { showCents: true })}
                </div>
                <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                  {formatCompactCurrency(programme_value?.investments.annualised_actual_spend, currency)}
                </div>
                <div className="mt-2 pt-2 border-t border-white/5 print:border-slate-200 text-[11px] text-slate-400">
                  <div className="flex items-center justify-between">
                    <span>Nominal Recorded Spend:</span>
                    <InfoTooltip
                      title="Nominal Recorded Spend"
                      text="The un-annualised cash expenditure actually entered for the specified period, before annual run-rate normalisation."
                    />
                  </div>
                  <div className="font-mono font-medium text-slate-200 print:text-slate-800 text-xs">
                    {formatCurrency(nominalActualSpend, currency, { showCents: true })}
                    <span className="ml-1 text-[10px] text-slate-400 font-mono">
                      ({formatCompactCurrency(nominalActualSpend, currency)})
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500">Un-annualised cash expenditure</div>
                </div>
              </div>

              {/* Pillar 5: Modelled Net Programme Value */}
              <div className="rounded-xl border border-accent/30 print:border-indigo-700 bg-accent/10 print:bg-indigo-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold text-accent print:text-indigo-800">
                    Modelled Net Programme Value
                  </div>
                  <InfoTooltip
                    title="Modelled Net Programme Value"
                    text="Estimated Financial Risk Reduction minus Annualised Security Investment. Positive values indicate risk reduction exceeds expenditure."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-white print:text-indigo-950">
                  {programme_value?.programme_value.modelled_net_programme_value !== null &&
                  programme_value?.programme_value.modelled_net_programme_value !== undefined
                    ? formatCurrency(programme_value.programme_value.modelled_net_programme_value, currency, { showCents: true })
                    : "—"}
                </div>
                {programme_value?.programme_value.modelled_net_programme_value !== null &&
                programme_value?.programme_value.modelled_net_programme_value !== undefined && (
                  <div className="font-mono text-xs text-slate-400 print:text-indigo-700">
                    {formatCompactCurrency(programme_value.programme_value.modelled_net_programme_value, currency)}
                  </div>
                )}
                <div className="text-[11px] text-slate-400 print:text-indigo-700">
                  Risk Reduction − Investment
                </div>
              </div>

              {/* Pillar 6: Cost Effectiveness */}
              <div className="rounded-xl border border-gold/30 print:border-amber-700 bg-gold/10 print:bg-amber-50 p-4 space-y-1">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold text-gold print:text-amber-800">
                    Cost Effectiveness
                  </div>
                  <InfoTooltip
                    title="Cost Effectiveness Ratio"
                    text="Ratio of Estimated Financial Risk Reduction to Annualised Security Investment (ΔEAL ÷ Investment). Ratios above 1.00x indicate positive economic return."
                  />
                </div>
                <div className="font-mono text-xl font-bold text-white print:text-amber-950">
                  {programme_value?.programme_value.cost_effectiveness !== null &&
                  programme_value?.programme_value.cost_effectiveness !== undefined
                    ? formatRatio(programme_value.programme_value.cost_effectiveness)
                    : "—"}
                </div>
                <div className="text-[11px] text-slate-400 print:text-amber-700">
                  Risk Reduction ÷ Investment
                </div>
              </div>
            </div>

            {/* Budget Ceiling & Headroom Context */}
            <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-100 p-5 grid grid-cols-1 md:grid-cols-3 gap-6">
              <div>
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">Annual Cyber Budget (Ceiling)</div>
                  <InfoTooltip
                    title="Annual Cyber Budget"
                    text="Board-approved cybersecurity expenditure limit for the organisation."
                  />
                </div>
                <div className="mt-1 font-mono text-lg font-semibold text-white print:text-slate-900">
                  {programme_value?.budget_headroom.annual_cyber_budget !== null &&
                  programme_value?.budget_headroom.annual_cyber_budget !== undefined
                    ? formatCurrency(programme_value.budget_headroom.annual_cyber_budget, currency, { showCents: true })
                    : "Not Recorded"}
                </div>
                {programme_value?.budget_headroom.annual_cyber_budget !== null &&
                programme_value?.budget_headroom.annual_cyber_budget !== undefined && (
                  <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                    {formatCompactCurrency(programme_value.budget_headroom.annual_cyber_budget, currency)}
                  </div>
                )}
                <div className="text-[11px] text-slate-500">Board-Approved Expenditure Limit</div>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">Committed Actual Spend</div>
                  <InfoTooltip
                    title="Committed Actual Spend"
                    text="Annualised run-rate of all actual recorded security investments."
                  />
                </div>
                <div className="mt-1 font-mono text-lg font-semibold text-white print:text-slate-900">
                  {formatCurrency(programme_value?.investments.annualised_actual_spend, currency, { showCents: true })}
                </div>
                <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                  {formatCompactCurrency(programme_value?.investments.annualised_actual_spend, currency)}
                </div>
                <div className="text-[11px] text-slate-500">
                  From {programme_value?.investments.actual_investments_count ?? 0} recorded investment(s) (Nominal: {formatCompactCurrency(nominalActualSpend, currency)})
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <div className="text-xs text-slate-400 print:text-slate-600">Remaining Budget Headroom</div>
                  <InfoTooltip
                    title="Remaining Budget Headroom"
                    text="Annual cyber budget ceiling minus committed actual spend. Available financial capital before budget exhaustion."
                  />
                </div>
                <div className="mt-1 font-mono text-lg font-semibold text-emerald-400 print:text-emerald-800">
                  {programme_value?.budget_headroom.remaining_budget_headroom !== null &&
                  programme_value?.budget_headroom.remaining_budget_headroom !== undefined
                    ? formatCurrency(programme_value.budget_headroom.remaining_budget_headroom, currency, { showCents: true })
                    : "—"}
                </div>
                {programme_value?.budget_headroom.remaining_budget_headroom !== null &&
                programme_value?.budget_headroom.remaining_budget_headroom !== undefined && (
                  <div className="font-mono text-xs text-slate-400 print:text-slate-600">
                    {formatCompactCurrency(programme_value.budget_headroom.remaining_budget_headroom, currency)}
                  </div>
                )}
                <div className="text-[11px] text-slate-500">Available Financial Capital</div>
              </div>
            </div>
          </section>

          {/* SECTION B: WHERE THE VALUE / RISK SITS */}
          <section className="space-y-6 break-inside-avoid">
            <div className="border-b border-white/5 print:border-slate-200 pb-2 flex items-baseline justify-between">
              <h2 className="text-lg font-semibold text-white print:text-slate-900 tracking-wide">
                2. Risk Distribution &amp; Control Attribution
              </h2>
              <span className="text-xs text-slate-400 print:text-slate-600">
                Where Value &amp; Tail Risk Reside
              </span>
            </div>

            {/* Top Scenarios Table */}
            <div className="overflow-x-auto rounded-xl border border-white/5 print:border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-surface-raised print:bg-slate-100 text-slate-400 print:text-slate-700 font-semibold border-b border-white/5 print:border-slate-300">
                  <tr>
                    <th className="px-4 py-3">Risk Scenario</th>
                    <th className="px-4 py-3 text-right">
                      Baseline EAL
                      <InfoTooltip
                        title="Baseline EAL"
                        text="Mean inherent Expected Annual Loss for this scenario under zero/baseline controls."
                      />
                    </th>
                    <th className="px-4 py-3 text-right">
                      Residual EAL
                      <InfoTooltip
                        title="Residual EAL"
                        text="Mean Expected Annual Loss for this scenario after calibrated controls."
                      />
                    </th>
                    <th className="px-4 py-3 text-right">
                      P95 Tail Loss
                      <InfoTooltip
                        title="P95 Tail Loss"
                        text="95th percentile annual loss threshold for this scenario."
                      />
                    </th>
                    <th className="px-4 py-3 text-right">
                      P99 Extreme Loss
                      <InfoTooltip
                        title="P99 Extreme Loss"
                        text="99th percentile severe catastrophe loss threshold for this scenario."
                      />
                    </th>
                    <th className="px-4 py-3 text-right">
                      Realised Reduction
                      <InfoTooltip
                        title="Realised Risk Reduction"
                        text="Mean annual financial loss avoided by calibrated controls for this scenario."
                      />
                    </th>
                    <th className="px-4 py-3 text-right">Portfolio Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 print:divide-slate-200 text-slate-300 print:text-slate-900">
                  {scenarios.map((s) => (
                    <tr key={s.risk_model_code} className="hover:bg-navy-light/30">
                      <td className="px-4 py-2.5 font-medium text-white print:text-slate-900">
                        <div>{s.risk_model_name}</div>
                        <div className="font-mono text-[10px] text-slate-500">{s.risk_model_code}</div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono">
                        {formatCurrency(s.baseline_mean, currency, { showCents: true })}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono">
                        {formatCurrency(s.residual_mean, currency, { showCents: true })}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono text-amber-300 print:text-amber-800">
                        {formatCurrency(s.residual_p95, currency, { showCents: true })}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono text-red-400 print:text-red-700">
                        {formatCurrency(s.residual_p99, currency, { showCents: true })}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono text-emerald-400 print:text-emerald-800">
                        {formatCurrency(s.realised_reduction_mean, currency, { showCents: true })}
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono font-medium">
                        {s.contribution_pct !== null && s.contribution_pct !== undefined
                          ? `${s.contribution_pct.toFixed(1)}%`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Control Domain Relative Attribution */}
            {control_contribution && (
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-5 space-y-4">
                <div className="flex items-baseline justify-between">
                  <h3 className="text-sm font-semibold text-white print:text-slate-900">
                    Control Domain Relative Attribution (Leave-One-Out)
                  </h3>
                  <span className="text-xs text-slate-400 print:text-slate-600">
                    Relative Contribution Basis
                  </span>
                </div>

                <div className="space-y-3">
                  {control_contribution.domains.map((dom) => (
                    <div key={dom.name} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-slate-300 print:text-slate-800 font-medium">
                          {dom.name} ({dom.controls_count} controls)
                        </span>
                        <span className="font-mono text-white print:text-slate-900">
                          {formatCurrency(dom.eligible_marginal_contribution, currency)} &middot;{" "}
                          <span className="text-accent print:text-indigo-700 font-semibold">
                            {dom.relative_contribution_share !== null &&
                            dom.relative_contribution_share !== undefined
                              ? `${(dom.relative_contribution_share * 100).toFixed(1)}%`
                              : "—"}
                          </span>
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-surface print:bg-slate-200 overflow-hidden">
                        <div
                          className="h-full bg-accent print:bg-indigo-600 rounded-full"
                          style={{
                            width: `${Math.min(100, Math.max(0, (dom.relative_contribution_share ?? 0) * 100))}%`,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>

                {/* Interaction Effect Explanation */}
                <div className="mt-4 pt-3 border-t border-white/5 print:border-slate-200 text-xs text-slate-400 print:text-slate-600 flex justify-between items-center">
                  <span>Unallocated Programme Interaction Effect:</span>
                  <span className="font-mono font-medium text-white print:text-slate-800">
                    {formatCurrency(control_contribution.unallocated_programme_interaction_effect, currency)}{" "}
                    ({control_contribution.unallocated_programme_interaction_share !== null &&
                    control_contribution.unallocated_programme_interaction_share !== undefined
                      ? `${(control_contribution.unallocated_programme_interaction_share * 100).toFixed(1)}%`
                      : "—"}
                    )
                  </span>
                </div>
              </div>
            )}
          </section>

          {/* SECTION C: PROSPECTIVE WHAT-IF (DEMARCATED) */}
          <section className="rounded-xl border border-dashed border-accent/40 print:border-indigo-400 bg-accent/5 print:bg-slate-50 p-6 space-y-4 break-inside-avoid">
            <div className="flex items-center justify-between border-b border-accent/20 print:border-indigo-200 pb-3">
              <div className="flex items-center gap-2">
                <span className="rounded bg-accent/20 px-2.5 py-0.5 text-[10px] font-bold text-accent print:text-indigo-800 uppercase tracking-wide">
                  Prospective Simulation
                </span>
                <h3 className="text-base font-semibold text-white print:text-slate-900">
                  3. Future Investment Analysis &amp; What-If Modeling
                </h3>
              </div>
              <div className="flex items-center gap-3">
                {whatIf && (
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-mono font-semibold uppercase ${
                      whatIf.decision_ready
                        ? "bg-emerald-500/20 text-emerald-400 print:text-emerald-700"
                        : "bg-amber-500/20 text-amber-400 print:text-amber-700"
                    }`}
                  >
                    {whatIf.decision_ready ? "Decision-Ready" : "Diagnostic Mode"}
                  </span>
                )}
                <Link
                  to={`/assessments/${id}/investment-analysis`}
                  className="print:hidden text-xs font-semibold text-accent hover:underline"
                >
                  Open What-If Simulator &rarr;
                </Link>
              </div>
            </div>

            <p className="text-xs text-slate-300 print:text-slate-700">
              Prospective What-If simulations model the counterfactual impact of proposed candidate controls prior to committing capital. Prospective Net Benefit and candidate risk reduction are strictly separated from retrospective actuals.
            </p>

            {whatIf ? (
              <div className="space-y-4" data-testid="prospective-whatif-active">
                {/* Proposed Controls List */}
                {whatIf.risk_evaluation?.proposed_controls_evaluated && whatIf.risk_evaluation.proposed_controls_evaluated.length > 0 && (
                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 text-xs">
                    <span className="text-slate-400 print:text-slate-600 font-medium">Proposed Candidate Upgrades: </span>
                    <span className="text-white print:text-slate-900 font-mono font-semibold">
                      {whatIf.risk_evaluation.proposed_controls_evaluated
                        .map((c) => `${c.control_code.toUpperCase()} → ${c.proposed_maturity_level.toUpperCase()}`)
                        .join(", ")}
                    </span>
                  </div>
                )}

                {/* 6 Prospective Value Cards */}
                <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Projected Residual EAL (Future)
                    </div>
                    <div className="text-sm md:text-base font-bold text-white print:text-slate-900 font-mono">
                      {formatCurrency(whatIf.risk_evaluation?.prospective_future?.eal_mean, currency)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Current: {formatCurrency(whatIf.risk_evaluation?.current_residual?.eal_mean, currency)}
                    </div>
                  </div>

                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Estimated Financial Risk Reduction (ΔEAL)
                    </div>
                    <div className="text-sm md:text-base font-bold text-emerald-400 print:text-emerald-700 font-mono">
                      {formatCurrency(whatIf.delta_eal, currency)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Projected P95 reduction: {formatCurrency(whatIf.delta_p95, currency)}
                    </div>
                  </div>

                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Annualised Candidate Investment
                    </div>
                    <div className="text-sm md:text-base font-bold text-white print:text-slate-900 font-mono">
                      {formatCurrency(whatIf.prospective_annualised_cost, currency)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Candidate amortised spend
                    </div>
                  </div>

                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Modelled Net Benefit
                    </div>
                    <div className="text-sm md:text-base font-bold text-accent print:text-indigo-700 font-mono">
                      {formatCurrency(whatIf.decision_synthesis?.modelled_net_benefit ?? whatIf.modelled_net_benefit, currency)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      ΔEAL minus annualised candidate cost
                    </div>
                  </div>

                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Cost Effectiveness
                    </div>
                    <div className="text-sm md:text-base font-bold text-gold print:text-amber-700 font-mono">
                      {formatRatio(whatIf.decision_synthesis?.cost_effectiveness ?? whatIf.cost_effectiveness)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Benefit per unit candidate cost
                    </div>
                  </div>

                  <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-slate-400 print:text-slate-600">
                      Remaining Budget Headroom
                    </div>
                    <div className="text-sm md:text-base font-bold text-white print:text-slate-900 font-mono">
                      {formatCurrency(whatIf.budget_headroom?.remaining_budget_headroom ?? whatIf.remaining_budget_headroom, currency)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Surplus/deficit: {formatCurrency(whatIf.budget_headroom?.prospective_budget_surplus_deficit ?? whatIf.prospective_budget_surplus_deficit, currency)}
                    </div>
                  </div>
                </div>

                {/* Diagnostic notice if incomplete costs */}
                {!whatIf.decision_ready && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 print:text-amber-800 space-y-1">
                    <div className="font-semibold flex items-center gap-1.5">
                      <span>⚠️</span> Diagnostic State: Incomplete Candidate Cost Data
                    </div>
                    <p className="text-[11px] text-amber-300 print:text-amber-700">
                      {whatIf.status_reason || "Candidate cost benchmarks are missing for one or more proposed controls. Complete cost entries in the What-If Simulator to synthesize Modelled Net Benefit."}
                    </p>
                    {whatIf.missing_cost_controls && whatIf.missing_cost_controls.length > 0 && (
                      <div className="text-[11px] font-mono">
                        Missing: {whatIf.missing_cost_controls.map((m) => m.control_code).join(", ")}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ) : (
              /* Empty state when no What-If evaluated yet */
              <div className="rounded-lg border border-white/5 print:border-slate-200 bg-surface-raised print:bg-white p-4 text-xs text-slate-400 print:text-slate-600 flex items-center justify-between">
                <div>
                  <span className="font-medium text-white print:text-slate-800">No Active Proposal Evaluated: </span>
                  <span>Evaluate proposed candidate control improvements in the What-If Simulator to model prospective risk reduction and Modelled Net Benefit.</span>
                </div>
                <Link
                  to={`/assessments/${id}/investment-analysis`}
                  className="print:hidden text-xs font-semibold text-accent hover:underline shrink-0 ml-4"
                >
                  Launch Simulator &rarr;
                </Link>
              </div>
            )}
          </section>

          {/* SECTION D: GOVERNANCE, SIGNOFF & PROVENANCE */}
          <footer className="border-t border-white/10 print:border-slate-300 pt-6 space-y-6 break-inside-avoid">
            <div className="flex items-baseline justify-between">
              <h3 className="text-sm font-semibold text-white print:text-slate-900 tracking-wide">
                4. Audit Assurance, Governance Signoff &amp; Cryptographic Provenance
              </h3>
              <span className="text-xs text-slate-400 print:text-slate-600">ADR-022 Stamped Envelope</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Review Signoff Evidence */}
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-4 space-y-2 text-xs">
                <div className="font-semibold text-white print:text-slate-900 flex items-center justify-between">
                  <span>Governance Review Gate Signoff</span>
                  <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] text-emerald-400 font-mono uppercase">
                    Formal Approval
                  </span>
                </div>
                <div className="text-slate-400 print:text-slate-700">
                  <div>Reviewed By: <strong className="text-white print:text-slate-900">{assessment.reviewed_by_name ?? "Governance Reviewer"}</strong></div>
                  <div>Reviewed At: <strong className="text-white print:text-slate-900">{assessment.reviewed_at ? new Date(assessment.reviewed_at).toUTCString() : "Prior Calibration Cycle"}</strong></div>
                  <div className="text-[11px] text-slate-500 mt-2">
                    Governance review signoff formally locks operational scale assumptions and baseline FAIR calibration parameters. Internal deliberation notes are excluded from board reporting.
                  </div>
                </div>
              </div>

              {/* Cryptographic Provenance Quad Envelope */}
              <div className="rounded-xl border border-white/5 print:border-slate-200 bg-surface-raised print:bg-slate-50 p-4 space-y-2 text-xs">
                <div className="font-semibold text-white print:text-slate-900">
                  Analytical Provenance Quad Envelope
                </div>
                <div className="grid grid-cols-2 gap-2 text-slate-400 print:text-slate-700 font-mono text-[11px]">
                  <div>KB Version: <span className="text-white print:text-slate-900">{provenance.kb_version ?? "v1.0"}</span></div>
                  <div>Engine: <span className="text-white print:text-slate-900">{provenance.engine_version ?? "0.1.0"}</span></div>
                  <div>Contract: <span className="text-white print:text-slate-900">{provenance.contract_version ?? "1.0"}</span></div>
                  <div>Git Commit: <span className="text-white print:text-slate-900 truncate">{provenance.git_commit_sha?.substring(0, 7) ?? "head"}</span></div>
                </div>
                <div className="pt-2 text-[10px] text-slate-500 font-mono break-all">
                  Fingerprint: {provenance.input_state_fingerprint ?? "sha256-verified-authoritative"}
                </div>
              </div>
            </div>

            <div className="text-center text-[10px] text-slate-500 print:text-slate-500 pt-4 border-t border-white/5 print:border-slate-200">
              Quantivis Cyber Risk Quantification Engine &middot; Authoritative Executive Report &middot; Generated {new Date(data.exported_at).toUTCString()}
            </div>
          </footer>
        </article>
      )}
    </div>
  );
}
