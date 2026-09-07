import { apiClient } from "./client";

/**
 * QUAN-56: Control Contribution and Relative Contribution types and API client.
 * Strictly consumes backend-calculated Leave-One-Out (LOO) marginal control attribution.
 * Does not perform mathematical allocation or relative share calculations on the frontend.
 * Conforms to ADR-019.
 */

export interface ControlContributionItemOut {
  control_code: string;
  control_name: string;
  category: string;
  maturity_level: string;
  target_parameter: string;
  raw_marginal_contribution: number | null;
  eligible_marginal_contribution: number | null;
  relative_contribution_share: number | null;
  marginal_status: "positive" | "zero" | "negative" | "unimplemented";
}

export interface ControlContributionDomainOut {
  name: string;
  raw_marginal_contribution: number | null;
  eligible_marginal_contribution: number | null;
  relative_contribution_share: number | null;
  controls_count: number;
}

export interface AssessmentControlContributionOut {
  assessment_id: string;
  has_simulation: boolean;
  simulation_run_id: string | null;
  reporting_currency: string;
  attribution_status:
    | "available"
    | "no_active_controls"
    | "zero_marginal_sum"
    | "no_positive_marginals"
    | "zero_programme_reduction"
    | "negative_programme_reduction"
    | "no_simulation";
  attribution_reason: string | null;
  programme_delta_eal: number | null;
  sum_eligible_marginal_contributions: number | null;
  sum_raw_marginal_contributions: number | null;
  unallocated_programme_interaction_effect: number | null;
  unallocated_programme_interaction_share: number | null;
  domains: ControlContributionDomainOut[];
  controls: ControlContributionItemOut[];
}

export async function fetchControlContribution(
  assessmentId: string
): Promise<AssessmentControlContributionOut> {
  const { data } = await apiClient.get<AssessmentControlContributionOut>(
    `/api/assessments/${assessmentId}/control-contribution`
  );
  return data;
}
