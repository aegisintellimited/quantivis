import { apiClient } from "./client";

/**
 * QUAN-14 Phase 2: types mirroring backend/app/calibration_reader.py's
 * AssessmentCalibrationOut field-by-field. This module only fetches and
 * types the already-persisted calibration result -- it decides nothing.
 */

export interface ContributingRuleOut {
  fair_mapping_rule_id: string;
  control_code: string;
  maturity_level: string;
  adjustment_value: number;
  basis: string;
  rationale: string;
  source_citation: string;
  answer_source: string;
}

export interface ScalarValueOut {
  value: number;
}

export interface MinMlMaxValueOut {
  min: number;
  ml: number;
  max: number;
}

export interface ParameterOut {
  target_parameter: string;
  baseline: ScalarValueOut | MinMlMaxValueOut;
  calibrated: ScalarValueOut | MinMlMaxValueOut;
  residual_exposure_fraction: number;
  contributing_rules: ContributingRuleOut[];
}

export interface CalibratedScenarioOut {
  id: string;
  sequence_number: number;
  code: string;
  name: string;
  parameters: ParameterOut[];
  fx_share: number | null;
  secondary_probability: number | null;
  secondary_loss_min: number | null;
  secondary_loss_ml: number | null;
  secondary_loss_max: number | null;
  confidence: string | null;
}

export interface CalibratedCascadeOut {
  trigger_risk_model_code: string;
  affected_risk_model_code: string;
  uplift: number;
  sequence_number: number;
}

export interface CalibratedCorrelationOut {
  scenario_a_code: string;
  scenario_b_code: string;
  coefficient: number;
}

export interface AssessmentCalibrationOut {
  assessment_id: string;
  status: string;
  scenarios: CalibratedScenarioOut[];
  cascades: CalibratedCascadeOut[];
  correlations: CalibratedCorrelationOut[];
}

export function isScalarValue(value: ScalarValueOut | MinMlMaxValueOut): value is ScalarValueOut {
  return "value" in value;
}

export async function fetchAssessmentCalibration(assessmentId: string): Promise<AssessmentCalibrationOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/calibration`);
  return data as AssessmentCalibrationOut;
}

/**
 * QUAN-14 Phase 6: mirrors backend/app/schemas.py's ReviewDecisionIn
 * (status: Literal["approved","rejected"], notes: str | None = None --
 * no length constraint of any kind, confirmed against the real schema)
 * and the review endpoint's AssessmentOut response (id + status only).
 */
export interface ReviewDecisionIn {
  status: "approved" | "rejected";
  notes: string | null;
}

export interface AssessmentOut {
  id: string;
  status: string;
}

export async function submitReview(assessmentId: string, decision: ReviewDecisionIn): Promise<AssessmentOut> {
  const { data } = await apiClient.post(`/api/assessments/${assessmentId}/reviews`, decision);
  return data as AssessmentOut;
}

export async function fetchAssessment(assessmentId: string): Promise<AssessmentOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}`);
  return data as AssessmentOut;
}

export async function calibrateAssessment(assessmentId: string): Promise<AssessmentOut> {
  const { data } = await apiClient.post(`/api/assessments/${assessmentId}/calibrate`);
  return data as AssessmentOut;
}

/**
 * QUAN-48: mirrors backend/app/schemas.py's AssessmentSummaryOut
 * (id, status, created_at -- deliberately minimal, same discipline as
 * AssessmentOut, doesn't reach into the Organisation-Profile/Business-
 * Impact columns nothing populates yet).
 */
export interface AssessmentSummaryOut {
  id: string;
  status: string;
  created_at: string;
  annual_cyber_budget?: number | string | null;
}

export async function fetchAssessments(organisationId: string): Promise<AssessmentSummaryOut[]> {
  const { data } = await apiClient.get("/api/assessments", { params: { organisation_id: organisationId } });
  return data as AssessmentSummaryOut[];
}

export async function createAssessment(organisationId: string): Promise<AssessmentOut> {
  const { data } = await apiClient.post("/api/assessments", { organisation_id: organisationId });
  return data as AssessmentOut;
}

/**
 * QUAN-67.1 / QUAN-67.2: Assessment Detail contract.
 * Exposes full profile context, operational scale, budget ceiling, timestamps,
 * and review signoff metadata. Deliberately excludes internal deliberation notes.
 */
export interface AssessmentDetailOut {
  id: string;
  organisation_id: string;
  organisation_name?: string | null;
  knowledge_base_version_id: string;
  status: string;
  industry?: string | null;
  country?: string | null;
  business_units?: string | null;
  cloud_providers?: string | null;
  critical_applications?: string | null;
  critical_third_parties?: string | null;
  regulatory_frameworks?: string | null;
  annual_revenue?: number | string | null;
  employees?: number | null;
  customer_count?: number | null;
  avg_revenue_per_day?: number | string | null;
  max_tolerable_outage_hours?: number | string | null;
  annual_cyber_budget?: number | string | null;
  created_at: string;
  updated_at: string;
  reviewed_by_name?: string | null;
  reviewed_at?: string | null;
}

export interface AssessmentUpdateIn {
  industry?: string | null;
  country?: string | null;
  annual_revenue?: number | string | null;
  employees?: number | null;
  customer_count?: number | null;
  business_units?: string | null;
  cloud_providers?: string | null;
  critical_applications?: string | null;
  critical_third_parties?: string | null;
  regulatory_frameworks?: string | null;
  avg_revenue_per_day?: number | string | null;
  max_tolerable_outage_hours?: number | string | null;
  annual_cyber_budget?: number | string | null;
}

export async function fetchAssessmentDetail(assessmentId: string): Promise<AssessmentDetailOut> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}`, { params: { detail: true } });
  return data as AssessmentDetailOut;
}

export async function updateAssessment(
  assessmentId: string,
  payload: AssessmentUpdateIn
): Promise<AssessmentDetailOut> {
  const { data } = await apiClient.patch(`/api/assessments/${assessmentId}`, payload);
  return data as AssessmentDetailOut;
}

