import { apiClient } from "./client";

/**
 * QUAN-55: Programme Value types and API client.
 * Strictly consumes backend-calculated Programme Value figures.
 * Does not perform financial math or currency conversion on the frontend.
 */

export interface ExposureMetrics {
  eal_mean: number | null;
  eal_median: number | null;
  p95: number | null;
  p99: number | null;
}

export interface RiskReductionMetrics {
  estimated_financial_risk_reduction: number | null;
  estimated_financial_risk_reduction_eal_mean: number | null;
  delta_p95: number | null;
  delta_p99: number | null;
}

export interface InvestmentSummary {
  annualised_actual_opex: number;
  annualised_actual_capex: number;
  annualised_actual_investment: number;
  actual_investments_count: number;
  reference_investments_count: number;
  annualised_reference_cost_by_currency: Record<string, number>;
  non_matching_annualised_actual_spend: Record<string, number>;
}

export interface ProgrammeValueMetrics {
  modelled_net_programme_value: number | null;
  cost_effectiveness: number | null;
  cost_effectiveness_ratio: number | null;
  qualifier: string;
}

export interface ProgrammeValueOut {
  assessment_id: string;
  reporting_currency: string;
  has_simulation: boolean;
  has_actual_investments: boolean;
  has_matching_actual_investments: boolean;
  simulation_run_id: string | null;
  simulation_completed_at: string | null;
  baseline_exposure: ExposureMetrics | null;
  residual_exposure: ExposureMetrics | null;
  risk_reduction: RiskReductionMetrics | null;
  investment_summary: InvestmentSummary;
  programme_value: ProgrammeValueMetrics;
}

export async function fetchProgrammeValue(assessmentId: string): Promise<ProgrammeValueOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/programme-value`);
  return data as ProgrammeValueOut;
}
