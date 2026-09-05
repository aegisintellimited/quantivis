import { apiClient } from "./client";

/**
 * QUAN-54: Security Investment types and API client methods.
 * Mirrors backend/app/schemas.py's SecurityInvestmentOut field-by-field.
 */

export type InvestmentCategory =
  | "product_licence"
  | "internal_headcount"
  | "mssp"
  | "professional_services"
  | "infrastructure";

export type CostType = "OPEX" | "CAPEX";

export interface SecurityInvestmentOut {
  id: string;
  assessment_id: string;
  name: string;
  category: InvestmentCategory;
  cost_type: CostType;
  amount: number;
  currency: string;
  period_start: string;
  period_end: string | null;
  amortisation_years: number | null;
  control_code: string | null;
  is_reference_cost: boolean;
  notes: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface SecurityInvestmentCreateIn {
  name: string;
  category: InvestmentCategory;
  cost_type: CostType;
  amount: number;
  currency: string;
  period_start: string;
  period_end?: string | null;
  amortisation_years?: number | null;
  control_code?: string | null;
  is_reference_cost?: boolean;
  notes?: string | null;
}

export interface SecurityInvestmentUpdateIn {
  name?: string;
  category?: InvestmentCategory;
  cost_type?: CostType;
  amount?: number;
  currency?: string;
  period_start?: string;
  period_end?: string | null;
  amortisation_years?: number | null;
  control_code?: string | null;
  is_reference_cost?: boolean;
  notes?: string | null;
}

export async function fetchInvestments(assessmentId: string): Promise<SecurityInvestmentOut[]> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/investments`);
  return data as SecurityInvestmentOut[];
}

export async function createInvestment(
  assessmentId: string,
  payload: SecurityInvestmentCreateIn
): Promise<SecurityInvestmentOut> {
  const { data } = await apiClient.post(`/api/assessments/${assessmentId}/investments`, payload);
  return data as SecurityInvestmentOut;
}

export async function updateInvestment(
  assessmentId: string,
  investmentId: string,
  payload: SecurityInvestmentUpdateIn
): Promise<SecurityInvestmentOut> {
  const { data } = await apiClient.put(
    `/api/assessments/${assessmentId}/investments/${investmentId}`,
    payload
  );
  return data as SecurityInvestmentOut;
}

export async function deleteInvestment(
  assessmentId: string,
  investmentId: string
): Promise<void> {
  await apiClient.delete(`/api/assessments/${assessmentId}/investments/${investmentId}`);
}
