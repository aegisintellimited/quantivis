import { apiClient } from "./client";

/**
 * QUAN-12: types mirroring backend/app/questionnaire.py's ControlOut and
 * backend/app/schemas.py's ControlResponseIn/ControlResponsesIn
 * field-by-field, same discipline as api/assessments.ts.
 */

export type MaturityLevel = "not_implemented" | "basic" | "intermediate" | "advanced";

export interface MaturityTierOut {
  level: MaturityLevel;
  description: string;
}

export interface ControlOut {
  code: string;
  name: string;
  description: string | null;
  category: string | null;
  current_maturity_level: MaturityLevel | null;
  tiers: MaturityTierOut[];
}

export interface ControlResponseIn {
  control_code: string;
  maturity_level: MaturityLevel;
}

export async function fetchAssessmentControls(assessmentId: string): Promise<ControlOut[]> {
  const { data } = await apiClient.get(`/api/assessments/${assessmentId}/controls`);
  return data as ControlOut[];
}

export async function submitControlResponses(
  assessmentId: string,
  responses: ControlResponseIn[]
): Promise<ControlOut[]> {
  const { data } = await apiClient.put(`/api/assessments/${assessmentId}/control-responses`, { responses });
  return data as ControlOut[];
}
