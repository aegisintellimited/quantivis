import { apiClient } from "./client";

/**
 * QUAN-44: types mirroring backend/app/simulation_reader.py's
 * SimulationRunOut/SimulationScenarioResultOut field-by-field, same
 * discipline as api/assessments.ts. This module only fetches/triggers
 * and types the already-persisted (or just-created) simulation result --
 * it decides nothing and computes nothing.
 */

export interface SimulationScenarioResultOut {
  risk_model_code: string;
  risk_model_name: string;
  mean: number;
  median: number;
  p95: number;
  p99: number;
  contribution_pct: number | null;
  baseline_mean: number | null;
  baseline_median: number | null;
  baseline_p95: number | null;
  baseline_p99: number | null;
  realised_reduction_mean: number | null;
}

export interface SimulationRunOut {
  id: string;
  assessment_id: string;
  status: string;
  trials: number;
  seed: number;
  correlated: boolean;
  knowledge_base_version_id: string;
  started_at: string | null;
  completed_at: string | null;
  eal_mean: number | null;
  eal_median: number | null;
  p95: number | null;
  p99: number | null;
  baseline_eal_mean: number | null;
  baseline_eal_median: number | null;
  baseline_p95: number | null;
  baseline_p99: number | null;
  realised_reduction_eal_mean: number | null;
  realised_reduction_p95: number | null;
  realised_reduction_p99: number | null;
  scenario_results: SimulationScenarioResultOut[];
}

export async function fetchLatestSimulation(assessmentId: string): Promise<SimulationRunOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/simulations/latest`);
  return data as SimulationRunOut;
}

export async function triggerSimulation(assessmentId: string): Promise<SimulationRunOut> {
  const { data } = await apiClient.post(`/api/assessments/${assessmentId}/simulate`, {});
  return data as SimulationRunOut;
}
