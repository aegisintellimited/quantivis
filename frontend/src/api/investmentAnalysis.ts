import { apiClient } from "./client";

/**
 * QUAN-65: Investment Analysis Types & API Client.
 *
 * Sourced strictly from the authoritative QUAN-64 backend contracts:
 * POST /api/assessments/{assessment_id}/investment-analysis
 *
 * Epistemic & Architectural Guardrails:
 * - Frontend NEVER computes Monte Carlo, EAL, Net Benefit, Cost Effectiveness,
 *   Breakeven, or Budget Headroom arithmetic.
 * - Decimal fields returned from backend as strings are parsed safely with parseDecimal().
 * - Negative values are never clamped.
 * - Zero cost returns null / unavailable for Cost Effectiveness.
 * - Foreign currencies are isolated and not converted.
 */

export type ProspectiveCostSource =
  | "KB_BENCHMARK"
  | "CUSTOMER_OVERRIDE"
  | "VENDOR_QUOTE"
  | "HISTORICAL_REFERENCE";

export type ProspectiveCostType = "CAPEX" | "OPEX";

export type ProspectiveEvaluationMode = "DECISION_STRICT" | "DIAGNOSTIC";

export interface ProposedControlInvestmentIn {
  control_code: string;
  proposed_maturity_level: string;
  include_capex?: boolean;
  capex_amount?: number | string | null;
  capex_source_type?: ProspectiveCostSource | null;
  capex_source_reference?: string | null;
  capex_override_reason?: string | null;
  include_opex?: boolean;
  opex_amount?: number | string | null;
  opex_source_type?: ProspectiveCostSource | null;
  opex_source_reference?: string | null;
  opex_override_reason?: string | null;
  source_type?: ProspectiveCostSource | null;
  source_reference?: string | null;
  override_reason?: string | null;
  amortisation_years?: number | null;
  period_start?: string | null;
  period_end?: string | null;
  currency?: string;
}

export interface InvestmentAnalysisIn {
  proposed_controls: ProposedControlInvestmentIn[];
  reporting_currency?: string;
  mode?: ProspectiveEvaluationMode;
  trials?: number;
  seed?: number;
  correlated?: boolean;
}

export interface BenchmarkThreePoint {
  cost_min: string | number;
  cost_ml: string | number;
  cost_max: string | number;
  pert_estimate: string | number;
  description: string;
}

export interface CostProvenance {
  source_type: ProspectiveCostSource;
  source_reference: string | null;
  override_reason: string | null;
  is_override: boolean;
  original_benchmark: BenchmarkThreePoint | null;
  knowledge_base_version_id: string | null;
}

export interface ProspectiveCostItem {
  control_code: string;
  control_name: string | null;
  cost_type: ProspectiveCostType;
  amount: string | number;
  annualised_cost: string | number;
  currency: string;
  amortisation_years: number | null;
  period_start: string | null;
  period_end: string | null;
  provenance: CostProvenance;
}

export interface ProspectiveControlCostSummary {
  control_code: string;
  control_name: string | null;
  capex_item: ProspectiveCostItem | null;
  opex_item: ProspectiveCostItem | null;
  total_annualised_cost: string | number;
  currency: string;
  is_complete: boolean;
}

export interface MissingCostDiagnostic {
  control_code: string;
  control_name: string | null;
  missing_capex: boolean;
  missing_opex: boolean;
  diagnostic_reason: string;
}

export interface ProspectiveCostEvaluationResult {
  assessment_id: string;
  knowledge_base_version_id: string;
  reporting_currency: string;
  evaluation_mode: ProspectiveEvaluationMode;
  is_decision_ready: boolean;
  total_annualised_cost: string | number;
  total_annualised_capex: string | number;
  total_annualised_opex: string | number;
  controls_evaluated_count: number;
  controls_with_cost_count: number;
  items: ProspectiveCostItem[];
  control_summaries: ProspectiveControlCostSummary[];
  missing_cost_controls: MissingCostDiagnostic[];
  isolated_foreign_costs: Record<string, string | number>;
  isolated_foreign_capex: Record<string, string | number>;
  isolated_foreign_opex: Record<string, string | number>;
}

export interface ProspectiveDistributionMetrics {
  eal_mean: number;
  eal_median: number;
  p95: number;
  p99: number;
}

export interface ProspectiveScenarioDelta {
  scenario_code: string;
  scenario_name: string;
  current_mean: number;
  prospective_mean: number;
  delta_mean: number;
}

export interface ProposedControlMaturity {
  control_code: string;
  proposed_maturity_level: string;
}

export interface ProspectiveRiskEvaluationResult {
  assessment_id: string;
  knowledge_base_version_id: string;
  reporting_currency: string;
  trials: number;
  seed: number;
  correlated: boolean;
  is_cached: boolean;
  current_residual: ProspectiveDistributionMetrics;
  prospective_future: ProspectiveDistributionMetrics;
  delta_eal: number;
  delta_p95: number;
  delta_p99: number;
  scenarios: ProspectiveScenarioDelta[];
  proposed_controls_evaluated: ProposedControlMaturity[];
}

export interface DecisionSynthesisOut {
  decision_ready: boolean;
  modelled_net_benefit: string | number | null;
  cost_effectiveness: string | number | null;
  breakeven_expenditure: string | number | null;
  status_reason: string | null;
}

export interface BudgetHeadroomOut {
  annual_cyber_budget: string | number | null;
  committed_actual_annualised_spend: string | number;
  remaining_budget_headroom: string | number | null;
  prospective_budget_surplus_deficit: string | number | null;
  actual_investments_count: number;
  reference_investments_count: number;
  non_matching_annualised_actual_spend: Record<string, string | number>;
}

export interface InvestmentAnalysisOut {
  assessment_id: string;
  knowledge_base_version_id: string;
  reporting_currency: string;
  mode: ProspectiveEvaluationMode;
  decision_ready: boolean;
  is_cached: boolean;

  // Risk Reduction (QUAN-62)
  delta_eal: number;
  delta_p95: number;
  delta_p99: number;
  risk_evaluation: ProspectiveRiskEvaluationResult;

  // Prospective Cost (QUAN-63)
  prospective_annualised_cost: string | number;
  cost_evaluation: ProspectiveCostEvaluationResult;

  // Decision Synthesis (QUAN-64)
  decision_synthesis: DecisionSynthesisOut;
  modelled_net_benefit: string | number | null;
  cost_effectiveness: string | number | null;
  breakeven_expenditure: string | number | null;

  // Budget Headroom (QUAN-64)
  budget_headroom: BudgetHeadroomOut;
  remaining_budget_headroom: string | number | null;
  prospective_budget_surplus_deficit: string | number | null;

  // Diagnostics
  status_reason: string | null;
  missing_cost_controls: MissingCostDiagnostic[];
}

/**
 * Safely parse a backend Decimal string or number into a JavaScript number.
 * Returns null for null, undefined, empty string, or non-finite values.
 */
export function parseDecimal(val: string | number | null | undefined): number | null {
  if (val === null || val === undefined || val === "") {
    return null;
  }
  if (typeof val === "number") {
    return Number.isFinite(val) ? val : null;
  }
  const parsed = Number(val);
  return Number.isFinite(parsed) ? parsed : null;
}

/**
 * Formats a value as Nigerian Naira currency (NGN), preserving negative values.
 * Never clamps negative values.
 */
export function formatNaira(
  val: number | string | null | undefined,
  options: { showCents?: boolean } = {}
): string {
  const num = parseDecimal(val);
  if (num === null) {
    return "—";
  }
  const maxDigits = options.showCents ? 2 : 0;
  const minDigits = options.showCents ? 2 : 0;
  return new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency: "NGN",
    maximumFractionDigits: maxDigits,
    minimumFractionDigits: minDigits,
  }).format(num);
}

/**
 * Formats a value as a specified currency.
 * NGN uses formatNaira. Other currencies use standard Intl.NumberFormat.
 * Returns '—' for null or non-finite values.
 */
export function formatCurrency(
  val: number | string | null | undefined,
  currency: string = "NGN",
  options: { showCents?: boolean } = {}
): string {
  if (currency === "NGN") {
    return formatNaira(val, options);
  }
  const num = parseDecimal(val);
  if (num === null) {
    return "—";
  }
  const maxDigits = options.showCents ? 2 : 0;
  const minDigits = options.showCents ? 2 : 0;
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: maxDigits,
      minimumFractionDigits: minDigits,
    }).format(num);
  } catch {
    return `${currency} ${num.toLocaleString(undefined, {
      maximumFractionDigits: maxDigits,
      minimumFractionDigits: minDigits,
    })}`;
  }
}

/**
 * Formats a monetary value into a compact executive representation (e.g. ₦135.61B, ₦400.00M, ₦12.50K)
 * while preserving negative notation. Never replaces exact values when used adjacent to them.
 */
export function formatCompactCurrency(
  val: number | string | null | undefined,
  currency: string = "NGN"
): string {
  const num = parseDecimal(val);
  if (num === null) {
    return "—";
  }
  const symbol = currency === "NGN" ? "₦" : `${currency} `;
  const abs = Math.abs(num);
  const sign = num < 0 ? "-" : "";
  if (abs >= 1e12) return `${sign}${symbol}${(abs / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${sign}${symbol}${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}${symbol}${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}${symbol}${(abs / 1e3).toFixed(2)}K`;
  return `${sign}${symbol}${abs.toFixed(2)}`;
}


/**
 * Formats a ratio figure, e.g. Cost Effectiveness ratio (2.5 -> "2.50x").
 * Returns '—' for null or non-finite values.
 */
export function formatRatio(
  val: number | string | null | undefined,
  decimalPlaces: number = 2
): string {
  const num = parseDecimal(val);
  if (num === null) {
    return "—";
  }
  return `${num.toFixed(decimalPlaces)}x`;
}

/**
 * Authoritative API client function for Investment Analysis & What-If.
 * Calls the canonical QUAN-64 endpoint:
 * POST /api/assessments/{assessment_id}/investment-analysis
 */
export async function evaluateInvestmentAnalysis(
  assessmentId: string,
  payload: InvestmentAnalysisIn
): Promise<InvestmentAnalysisOut> {
  const { data } = await apiClient.post(
    `/api/assessments/${assessmentId}/investment-analysis`,
    payload
  );
  return data as InvestmentAnalysisOut;
}
