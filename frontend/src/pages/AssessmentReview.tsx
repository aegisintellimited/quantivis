import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { fetchAssessmentCalibration } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { CalibrationResult } from "../components/CalibrationResult";
import { ErrorState, LoadingState } from "../components/QueryState";
import { ReviewDecisionPanel } from "../components/ReviewDecisionPanel";

/**
 * QUAN-14 Phase 6: status-conditional rendering below the unchanged
 * CalibrationResult content. The persisted status from the (refetched)
 * GET /calibration response is always what decides what renders here --
 * never a value this page sets locally after a mutation.
 */
export function AssessmentReviewPage() {
  const { id } = useParams<{ id: string }>();

  const { data, isLoading, error, refetch } = useQuery({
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

  return (
    <div>
      {data.status === "draft" && (
        <div className="mb-6 rounded-xl border border-gold/40 bg-gold/10 p-4 text-sm text-slate-200">
          <p className="font-medium text-gold">Returned to draft</p>
          <p className="mt-1">
            This assessment was rejected and returned to draft. The values below reflect the calibration that was
            reviewed and are not yet updated. Recalibration is required before this assessment can be reviewed again.
          </p>
        </div>
      )}

      {data.status === "approved" && (
        <div className="mb-6 rounded-xl border border-white/10 bg-surface-raised p-4 text-sm text-slate-200">
          <p className="font-medium text-slate-100">Approved</p>
          <p className="mt-1">This assessment has already been approved. No further review decision can be submitted from this page.</p>
        </div>
      )}

      <CalibrationResult calibration={data} />

      {data.status === "calibrated" && (
        <ReviewDecisionPanel assessmentId={data.assessment_id} onDecisionMade={() => refetch()} />
      )}
    </div>
  );
}
