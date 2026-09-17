import { useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { fetchAssessment } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import {
  evaluateInvestmentAnalysis,
  InvestmentAnalysisIn,
  InvestmentAnalysisOut,
} from "../api/investmentAnalysis";
import { fetchAssessmentControls } from "../api/questionnaire";
import { BudgetHeadroomBar } from "../components/InvestmentAnalysis/BudgetHeadroomBar";
import { ComparativeRiskPillars } from "../components/InvestmentAnalysis/ComparativeRiskPillars";
import { DecisionSynthesisCards } from "../components/InvestmentAnalysis/DecisionSynthesisCards";
import { DiagnosticBanner } from "../components/InvestmentAnalysis/DiagnosticBanner";
import {
  ProposalBuilder,
  ProposalItemState,
} from "../components/InvestmentAnalysis/ProposalBuilder";
import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { ErrorState, LoadingState } from "../components/QueryState";

/**
 * QUAN-65: Executive Investment Analysis & Interactive What-If Page.
 *
 * Dedicated executive decision-support workspace articulates:
 * Current Residual Risk -> Proposed Security Change -> Projected Future Risk
 * -> Estimated Risk Reduction -> Investment Required -> Net Benefit -> Cost Effectiveness -> Budget Headroom.
 *
 * Epistemic & Policy Guardrails:
 * - Sourced strictly from authoritative backend endpoint POST /api/assessments/:id/investment-analysis (Rule 2).
 * - Zero financial/risk arithmetic in frontend (Rule 2).
 * - Transient client-side proposal state; no persistence or ledger mutations (Rule 5).
 * - Strict terminology: Estimated Financial Risk Reduction, Modelled Net Benefit, Cost Effectiveness,
 *   Maximum Justifiable Expenditure, Remaining Budget Headroom, Prospective Budget Surplus / Deficit (Rule 8).
 * - Negative values preserved without clamping (Rule 7).
 * - Review gate enforcement: unapproved assessments blocked with clear guidance (Rule 15).
 */
export function AssessmentInvestmentAnalysisPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();

  const [proposedControls, setProposedControls] = useState<ProposalItemState[]>([]);
  const [analysisResult, setAnalysisResult] = useState<InvestmentAnalysisOut | null>(null);
  const [isEvaluating, setIsEvaluating] = useState<boolean>(false);
  const [evaluationError, setEvaluationError] = useState<string | null>(null);

  // 1. Fetch assessment metadata for Review Gate status check
  const assessmentQuery = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => fetchAssessment(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  // 2. Fetch available controls from pinned Knowledge Base
  const controlsQuery = useQuery({
    queryKey: ["assessmentControls", id],
    queryFn: () => fetchAssessmentControls(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  if (assessmentQuery.isLoading || controlsQuery.isLoading) {
    return <LoadingState />;
  }

  if (assessmentQuery.error) {
    return <ErrorState error={classifyApiError(assessmentQuery.error)} />;
  }

  if (controlsQuery.error) {
    return <ErrorState error={classifyApiError(controlsQuery.error)} />;
  }

  const assessment = assessmentQuery.data;
  if (!assessment || !id) {
    return null;
  }

  // Review Gate Check (Rule 15): Must be approved
  if (assessment.status !== "approved") {
    return (
      <div className="space-y-6" data-testid="review-gate-barrier">
        {/* Navigation Breadcrumb */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs uppercase tracking-wider text-gold">Assessment</span>
              <span className="font-mono text-xs text-slate-400">{id}</span>
            </div>
            <h1 className="mt-1 text-2xl font-bold text-white">Investment Analysis & What-If</h1>
          </div>
          <div className="flex items-center gap-3">
            <Link
              to={`/assessments/${id}/review`}
              className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
            >
              Assessment Review
            </Link>
          </div>
        </div>

        {/* Review Gate Alert */}
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-6 shadow-card space-y-3">
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-xs font-semibold text-amber-300">
              Review Gate
            </span>
            <h2 className="text-lg font-semibold text-amber-200">
              Approved Assessment Required
            </h2>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed" data-testid="review-gate-message">
            Approved assessment required. Assessment status is &apos;{assessment.status}.&apos;
          </p>
          <p className="text-xs text-slate-400">
            Prospective investment analysis and What-If simulations can only be executed against approved, calibrated risk baselines. Complete the calibration and approval review before simulating candidate investments.
          </p>
          <div className="pt-2">
            <Link
              to={`/assessments/${id}/review`}
              className="inline-flex items-center rounded-md bg-accent px-4 py-2 text-xs font-semibold text-white shadow hover:bg-accent/90 transition-colors"
            >
              Go to Assessment Review Gate →
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // Handle explicit Evaluation Action
  const handleEvaluate = async () => {
    if (proposedControls.length === 0) return;

    setIsEvaluating(true);
    setEvaluationError(null);

    // Validate UI state: Candidate CAPEX strictly requires explicit amortisation_years (>= 1).
    // Frontend may NOT silently invent default economic assumptions (such as 1 year).
    for (const p of proposedControls) {
      const hasCapexAmount = p.include_capex && p.capex_amount.trim() !== "";
      if (hasCapexAmount) {
        const rawAmort = String(p.amortisation_years ?? "").trim();
        const parsedAmort = rawAmort !== "" ? parseInt(rawAmort, 10) : null;
        if (parsedAmort === null || isNaN(parsedAmort) || parsedAmort < 1) {
          setEvaluationError(
            `Explicit amortisation period (years >= 1) is strictly required when candidate CAPEX is specified for control '${p.control_name || p.control_code}'.`
          );
          setIsEvaluating(false);
          return;
        }
      }
    }

    const payload: InvestmentAnalysisIn = {
      proposed_controls: proposedControls.map((p) => {
        const capexNum =
          p.include_capex && p.capex_amount.trim() !== ""
            ? parseFloat(p.capex_amount)
            : null;
        const opexNum =
          p.include_opex && p.opex_amount.trim() !== ""
            ? parseFloat(p.opex_amount)
            : null;
        const rawAmort = String(p.amortisation_years ?? "").trim();
        const parsedAmort = rawAmort !== "" ? parseInt(rawAmort, 10) : null;
        const amortYears =
          p.include_capex && parsedAmort !== null && !isNaN(parsedAmort) && parsedAmort >= 1
            ? parsedAmort
            : null;

        return {
          control_code: p.control_code,
          proposed_maturity_level: p.proposed_maturity_level,
          include_capex: p.include_capex,
          capex_amount: capexNum,
          capex_source_type: capexNum !== null ? p.capex_source_type : null,
          capex_source_reference:
            capexNum !== null && p.capex_source_reference ? p.capex_source_reference : null,
          capex_override_reason:
            capexNum !== null && p.capex_override_reason ? p.capex_override_reason : null,
          include_opex: p.include_opex,
          opex_amount: opexNum,
          opex_source_type: opexNum !== null ? p.opex_source_type : null,
          opex_source_reference:
            opexNum !== null && p.opex_source_reference ? p.opex_source_reference : null,
          opex_override_reason:
            opexNum !== null && p.opex_override_reason ? p.opex_override_reason : null,
          amortisation_years: amortYears,
          currency: p.currency || "NGN",
          source_type: p.capex_source_type,
        };
      }),
      mode: "DIAGNOSTIC",
      trials: 10_000,
      seed: 42,
      correlated: true,
      reporting_currency: "NGN",
    };

    try {
      const result = await evaluateInvestmentAnalysis(id, payload);
      setAnalysisResult(result);
      queryClient.setQueryData(["investmentAnalysis", id], result);
    } catch (err: unknown) {
      if (axios.isAxiosError(err)) {
        if (err.response?.status === 400) {
          setEvaluationError(
            err.response.data?.detail ||
              `Approved assessment required. Assessment status is '${assessment.status}.'`
          );
        } else if (err.response?.status === 422) {
          const detail = err.response.data?.detail;
          if (Array.isArray(detail)) {
            setEvaluationError(detail.map((d) => d.msg || JSON.stringify(d)).join(", "));
          } else {
            setEvaluationError(typeof detail === "string" ? detail : "Validation error occurred.");
          }
        } else if (err.response?.status === 403) {
          setEvaluationError("Access denied: you do not have permission to evaluate this assessment.");
        } else {
          setEvaluationError(err.response?.data?.detail || "Simulation evaluation failed.");
        }
      } else {
        setEvaluationError("An unexpected error occurred during evaluation.");
      }
    } finally {
      setIsEvaluating(false);
    }
  };

  const availableControls = controlsQuery.data || [];

  return (
    <div className="space-y-8" data-testid="investment-analysis-page">
      <AssessmentSubNav />
      {/* Contextual Header & Cross-Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-wider text-gold">Assessment</span>
            <span className="font-mono text-xs text-slate-400">{id}</span>
            <span className="rounded bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-400 border border-emerald-500/20">
              Approved
            </span>
          </div>
          <h1 className="mt-1 text-2xl font-bold text-white">
            Future Investment Analysis &amp; What-If
          </h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Model prospective security control improvements and simulate portfolio return before committing capital.
          </p>
        </div>

        {/* Cross-Page Navigation */}
        <div className="flex flex-wrap items-center gap-2">
          <Link
            to={`/assessments/${id}/results`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Simulation Results
          </Link>
          <Link
            to={`/assessments/${id}/investments`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Investment Ledger
          </Link>
          <Link
            to={`/assessments/${id}/review`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Review Gate
          </Link>
        </div>
      </div>

      {/* 1. Interactive Proposal Builder */}
      <ProposalBuilder
        availableControls={availableControls}
        proposedControls={proposedControls}
        onProposedControlsChange={setProposedControls}
        onEvaluate={handleEvaluate}
        isEvaluating={isEvaluating}
        evaluationError={evaluationError}
      />

      {/* 2. Diagnostic Banner (if decision is incomplete) */}
      {analysisResult && !analysisResult.decision_ready && (
        <DiagnosticBanner
          missingControls={analysisResult.missing_cost_controls}
          statusReason={analysisResult.status_reason}
        />
      )}

      {/* 3. Authoritative Simulation Results (rendered when analysis is evaluated) */}
      {analysisResult && (
        <div className="space-y-8 pt-4 border-t border-white/5" data-testid="evaluation-results-section">
          {/* A. Risk Impact */}
          <div className="space-y-2">
            <h2 className="text-base font-semibold text-white tracking-wide">
              A. Risk Reduction &amp; Exposure Impact
            </h2>
            <ComparativeRiskPillars data={analysisResult} />
          </div>

          {/* B. Investment Decision */}
          <div className="space-y-2">
            <h2 className="text-base font-semibold text-white tracking-wide">
              B. Executive Investment Decision
            </h2>
            <DecisionSynthesisCards data={analysisResult} />
          </div>

          {/* C. Budget Impact */}
          <div className="space-y-2">
            <h2 className="text-base font-semibold text-white tracking-wide">
              C. Budget Impact &amp; Headroom
            </h2>
            <BudgetHeadroomBar data={analysisResult} />
          </div>
        </div>
      )}
    </div>
  );
}
