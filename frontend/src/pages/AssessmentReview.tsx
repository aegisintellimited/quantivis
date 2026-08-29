import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { fetchAssessmentCalibration } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { CalibrationResult } from "../components/CalibrationResult";
import { ErrorState, LoadingState } from "../components/QueryState";

export function AssessmentReviewPage() {
  const { id } = useParams<{ id: string }>();

  const { data, isLoading, error } = useQuery({
    queryKey: ["assessmentCalibration", id],
    queryFn: () => fetchAssessmentCalibration(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  if (isLoading) {
    return <LoadingState />;
  }

  if (error) {
    return <ErrorState error={classifyApiError(error)} />;
  }

  if (!data) {
    return null;
  }

  return <CalibrationResult calibration={data} />;
}
