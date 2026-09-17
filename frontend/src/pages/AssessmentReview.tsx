import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { fetchAssessment, fetchAssessmentCalibration } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { CalibrateTriggerPanel } from "../components/CalibrateTriggerPanel";
import { CalibrationResult } from "../components/CalibrationResult";
import { ErrorState, LoadingState } from "../components/QueryState";
import { ReviewDecisionPanel } from "../components/ReviewDecisionPanel";

/**
 * QUAN-14 Phase 6: status-conditional rendering below the unchanged
 * CalibrationResult content. The persisted status from the (refetched)
 * GET /calibration response is always what decides what renders here --
 * never a value this page sets locally after a mutation.
 *
 * QUAN-12 addition: fetches the bare assessment (GET /assessments/{id})
 * independently of the calibration detail, specifically so a "no
 * calibration exists yet" 404 (a never-calibrated draft) can be told
 * apart from every other 404/403 WITHOUT string-matching on the error's
 * detail text -- api/errors.ts's own docstring explicitly rules that out
 * ("that requires a backend/API contract change providing a machine-
 * readable error code, not a frontend string match"). Both endpoints
 * share the exact same _load_assessment_for_user existence/membership
 * check, so if the bare assessment fetch SUCCEEDS while the calibration
 * fetch 404s, that 404 can only be NoCalibrationExistsError -- a
 * structural inference from which request failed, not text parsing.
 * A rejected-then-back-to-draft assessment is NOT this case: rejection
 * never deletes calibration data, so its calibration fetch still
 * succeeds (200, status: "draft" in the body) -- unchanged from before.
 */
export function AssessmentReviewPage() {
  const { id } = useParams<{ id: string }>();

  const assessmentQuery = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => fetchAssessment(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["assessmentCalibration", id],
    queryFn: () => fetchAssessmentCalibration(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  if (assessmentQuery.isLoading || isLoading) {
    return <LoadingState />;
  }

  if (assessmentQuery.error) {
    return <ErrorState error={classifyApiError(assessmentQuery.error)} />;
  }

  if (error) {
    const classified = classifyApiError(error);
    if (assessmentQuery.data && classified.kind === "NOT_FOUND") {
      return (
        <div>
          <AssessmentSubNav />
          <div className="rounded-xl border border-white/10 bg-surface-raised p-4 text-sm text-slate-200">
          <p className="font-medium text-slate-100">Not yet calibrated</p>
          <p className="mt-1">
            This assessment hasn't been calibrated yet. Answer the control maturity questionnaire, then calibrate,
            to see the FAIR calibration detail here.
          </p>
          <Link
            to={`/assessments/${assessmentQuery.data.id}/questionnaire`}
            className="mt-3 inline-block rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90"
          >
            Go to questionnaire
          </Link>
          <CalibrateTriggerPanel
            assessmentId={assessmentQuery.data.id}
            onCalibrated={() => {
              assessmentQuery.refetch();
              refetch();
            }}
          />
        </div>
      </div>
    );
    }
    return <ErrorState error={classified} />;
  }

  if (!data) {
    return null;
  }

  return (
    <div>
      <AssessmentSubNav />
      {data.status === "draft" && (
        <div className="mb-6 rounded-xl border border-gold/40 bg-gold/10 p-4 text-sm text-slate-200">
          <p className="font-medium text-gold">Returned to draft</p>
          <p className="mt-1">
            This assessment was rejected and returned to draft. The values below reflect the calibration that was
            reviewed and are not yet updated. Recalibration is required before this assessment can be reviewed again.
          </p>
          <CalibrateTriggerPanel
            assessmentId={data.assessment_id}
            onCalibrated={() => {
              assessmentQuery.refetch();
              refetch();
            }}
          />
        </div>
      )}

      {data.status === "approved" && (
        <div className="mb-6 rounded-xl border border-white/10 bg-surface-raised p-4 text-sm text-slate-200">
          <p className="font-medium text-slate-100">Approved</p>
          <p className="mt-1">This assessment has already been approved. No further review decision can be submitted from this page.</p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Link
              to={`/assessments/${data.assessment_id}/results`}
              className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90"
            >
              View simulation results
            </Link>
            <Link
              to={`/assessments/${data.assessment_id}/investments`}
              className="rounded-md border border-white/10 px-4 py-2 text-sm font-medium text-slate-200 hover:bg-navy-light"
            >
              Security investments
            </Link>
          </div>
        </div>
      )}

      <CalibrationResult calibration={data} />

      {data.status === "calibrated" && (
        <ReviewDecisionPanel assessmentId={data.assessment_id} onDecisionMade={() => refetch()} />
      )}
    </div>
  );
}
