import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { createAssessment, fetchAssessments } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { ErrorState, LoadingState } from "../components/QueryState";
import { useAuth } from "../context/AuthContext";

/**
 * QUAN-48: the reachability piece the investigation found missing --
 * before this, no UI anywhere could create or list an assessment, so
 * even a working calibrate button was unreachable without a URL
 * obtained out-of-band. Additive: the existing "MILESTONE 1" card below
 * still accurately describes genuinely future work (EAL/heat-map/
 * control-ROI cards), so it stays untouched, not replaced.
 *
 * Every existing assessment links to /assessments/:id/review regardless
 * of status -- that page already branches correctly on whatever status
 * it finds (never-calibrated, rejected-to-draft, calibrated, approved),
 * so it's the one correct universal entry point, not something this
 * page needs to duplicate.
 */
export function DashboardPage() {
  const { currentUser } = useAuth();
  const membership = currentUser?.memberships?.[0];
  const organisationId = membership?.organisation.id;
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const {
    data: assessments,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["assessments", organisationId],
    queryFn: () => fetchAssessments(organisationId as string),
    enabled: Boolean(organisationId),
    retry: queryRetryPolicy,
  });

  const createMutation = useMutation({
    mutationFn: () => createAssessment(organisationId as string),
    onSuccess: (assessment) => {
      queryClient.invalidateQueries({ queryKey: ["assessments", organisationId] });
      navigate(`/assessments/${assessment.id}/questionnaire`);
    },
  });

  return (
    <div>
      <h1 className="text-2xl font-semibold text-white">
        Welcome{currentUser?.user.full_name ? `, ${currentUser.user.full_name}` : ""}
      </h1>
      <p className="mt-1 text-sm text-slate-400">
        {membership?.organisation.name} &middot; signed in as {membership?.role.replace("_", " ")}
      </p>

      <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
        <div className="font-mono text-xs tracking-widest text-gold">MILESTONE 1</div>
        <p className="mt-2 text-sm text-slate-300">
          Project scaffolding and authentication are live. Expected Annual Loss, P95,
          risk heat map and control ROI cards land here once the assessment flow
          (Milestone 3) and engine integration (Milestone 4) are built.
        </p>
      </div>

      <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-white">Your Assessments</h2>
          <button
            type="button"
            onClick={() => createMutation.mutate()}
            disabled={createMutation.isPending || !organisationId}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {createMutation.isPending ? "Creating…" : "Create Assessment"}
          </button>
        </div>

        {createMutation.isError && (
          <div className="mt-4">
            <ErrorState error={classifyApiError(createMutation.error)} />
          </div>
        )}

        <div className="mt-4">
          {isLoading && <LoadingState />}
          {Boolean(error) && <ErrorState error={classifyApiError(error)} />}
          {assessments && assessments.length === 0 && (
            <p className="text-sm text-slate-400">
              No assessments yet. Create one to start the control maturity questionnaire.
            </p>
          )}
          {assessments && assessments.length > 0 && (
            <ul className="flex flex-col gap-2">
              {assessments.map((assessment) => (
                <li key={assessment.id}>
                  <Link
                    to={`/assessments/${assessment.id}/review`}
                    className="flex items-center justify-between rounded-lg border border-white/5 bg-surface-raised px-4 py-3 text-sm hover:bg-navy-light"
                  >
                    <span className="text-slate-200">
                      Created {new Date(assessment.created_at).toLocaleDateString()}
                    </span>
                    <span className="rounded-full border border-white/10 px-2 py-0.5 text-xs uppercase tracking-wide text-slate-400">
                      {assessment.status}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
