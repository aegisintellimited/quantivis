import { apiClient } from "./client";
import type { AssessmentDetailOut } from "./assessments";

/**
 * QUAN-68.1 / QUAN-68.2: Executive Export Contract and Client.
 * Directly mirrors authoritative backend export endpoint:
 * GET /api/assessments/{assessment_id}/export?format=json
 */

export interface ExportSimulationScenario {
  risk_model_code: string;
  risk_model_name: string;
  baseline_mean?: number | null;
  baseline_median?: number | null;
  baseline_p95?: number | null;
  baseline_p99?: number | null;
  residual_mean?: number | null;
  residual_median?: number | null;
  residual_p95?: number | null;
  residual_p99?: number | null;
  realised_reduction_mean?: number | null;
  contribution_pct?: number | null;
}

export interface ExportSimulationRun {
  id: string;
  assessment_id: string;
  status: string;
  trials: number;
  seed: number;
  correlated: boolean;
  started_at?: string | null;
  completed_at?: string | null;
  exposure: {
    baseline_eal_mean?: number | null;
    baseline_eal_median?: number | null;
    baseline_p95?: number | null;
    baseline_p99?: number | null;
    residual_eal_mean?: number | null;
    residual_eal_median?: number | null;
    residual_p95?: number | null;
    residual_p99?: number | null;
  };
  risk_reduction: {
    realised_reduction_eal_mean?: number | null;
    realised_reduction_p95?: number | null;
    realised_reduction_p99?: number | null;
  };
}

export interface ExportProgrammeValue {
  reporting_currency: string;
  exposure: {
    baseline_eal?: number | null;
    residual_eal?: number | null;
  };
  risk_reduction: {
    estimated_financial_risk_reduction?: number | null;
    delta_p95?: number | null;
    delta_p99?: number | null;
  };
  investments: {
    actual_investments_count: number;
    reference_investments_count: number;
    annualised_actual_spend: number;
    annualised_actual_opex: number;
    annualised_actual_capex: number;
    non_matching_annualised_actual_spend: Record<string, number>;
    annualised_reference_cost_by_currency: Record<string, number>;
  };
  programme_value: {
    modelled_net_programme_value?: number | null;
    cost_effectiveness?: number | null;
    cost_effectiveness_ratio?: number | null;
    qualifier: string;
  };
  budget_headroom: {
    annual_cyber_budget?: number | null;
    remaining_budget_headroom?: number | null;
  };
}

export interface ExportControlContributionDomain {
  name: string;
  raw_marginal_contribution?: number | null;
  eligible_marginal_contribution?: number | null;
  relative_contribution_share?: number | null;
  controls_count: number;
}

export interface ExportControlContributionItem {
  control_code: string;
  control_name: string;
  category: string;
  maturity_level: string;
  target_parameter: string;
  raw_marginal_contribution?: number | null;
  eligible_marginal_contribution?: number | null;
  relative_contribution_share?: number | null;
  marginal_status: "positive" | "zero" | "negative" | "unimplemented";
}

export interface ExportControlContribution {
  reporting_currency: string;
  programme_delta_eal?: number | null;
  sum_eligible_marginal_contributions?: number | null;
  sum_raw_marginal_contributions?: number | null;
  unallocated_programme_interaction_effect?: number | null;
  unallocated_programme_interaction_share?: number | null;
  attribution_status: string;
  attribution_reason?: string | null;
  domains: ExportControlContributionDomain[];
  controls: ExportControlContributionItem[];
}

export interface ExportProvenance {
  knowledge_base_version_id?: string | null;
  kb_version?: string | null;
  engine_version?: string | null;
  git_commit_sha?: string | null;
  contract_version?: string | null;
  input_state_fingerprint?: string | null;
}

export interface ExecutiveExportOut {
  export_version: string;
  exported_at: string;
  assessment: AssessmentDetailOut;
  simulation?: ExportSimulationRun | null;
  programme_value?: ExportProgrammeValue | null;
  scenarios: ExportSimulationScenario[];
  investments: Array<{
    id: string;
    name: string;
    category: string;
    cost_type: string;
    amount: number;
    currency: string;
    period_start?: string | null;
    period_end?: string | null;
    amortisation_years?: number | null;
    control_code?: string | null;
    is_reference_cost: boolean;
    notes?: string | null;
    created_at?: string | null;
  }>;
  control_contribution?: ExportControlContribution | null;
  provenance: ExportProvenance;
}

export async function fetchExecutiveExport(assessmentId: string): Promise<ExecutiveExportOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/export`, {
    params: { format: "json" },
  });
  return data as ExecutiveExportOut;
}
