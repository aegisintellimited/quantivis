import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { createAssessment, fetchAssessments } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { formatCurrency } from "../api/investmentAnalysis";
import { ErrorState, LoadingState } from "../components/QueryState";
import { useAuth } from "../context/AuthContext";

function getStatusBadgeClass(status: string) {
  switch (status.toLowerCase()) {
    case "approved":
      return "rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-400";
    case "calibrated":
      return "rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-xs font-medium text-sky-400";
    case "draft":
    default:
      return "rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-400";
  }
}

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

  const latestAssessment = assessments && assessments.length > 0 ? assessments[0] : null;

  return (
    <div>
      <h1 className="text-2xl font-semibold text-white">
        Welcome{currentUser?.user.full_name ? `, ${currentUser.user.full_name}` : ""}
      </h1>
      <p className="mt-1 text-sm text-slate-400">
        {membership?.organisation.name} &middot; signed in as {membership?.role.replace("_", " ")}
      </p>

      {/* ACTIVE WORKSPACE POSTURE */}
      <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
        <div className="font-mono text-xs tracking-widest text-gold">ACTIVE WORKSPACE POSTURE</div>
        <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div className="rounded-lg border border-white/5 bg-surface-raised p-3">
            <div className="text-xs text-slate-400">Organisation</div>
            <div className="mt-1 text-sm font-medium text-white truncate">
              {membership?.organisation.name ?? "—"}
            </div>
            <div className="text-xs text-slate-500 truncate">
              {membership?.organisation.industry || "General / Unspecified"}
            </div>
          </div>
          <div className="rounded-lg border border-white/5 bg-surface-raised p-3">
            <div className="text-xs text-slate-400">Assessments</div>
            <div className="mt-1 font-mono text-base font-semibold text-white">
              {assessments ? assessments.length : "—"}
            </div>
            <div className="text-xs text-slate-500">
              {latestAssessment ? `Latest: ${latestAssessment.status}` : "None created"}
            </div>
          </div>
          <div className="rounded-lg border border-white/5 bg-surface-raised p-3">
            <div className="text-xs text-slate-400">Budget Ceiling</div>
            <div className="mt-1 font-mono text-base font-semibold text-white truncate">
              {latestAssessment?.annual_cyber_budget
                ? formatCurrency(latestAssessment.annual_cyber_budget, "NGN")
                : "Not set"}
            </div>
            <div className="text-xs text-slate-500">
              {latestAssessment?.annual_cyber_budget ? "Active annual limit" : "No budget recorded"}
            </div>
          </div>
          <div className="rounded-lg border border-white/5 bg-surface-raised p-3">
            <div className="text-xs text-slate-400">Posture Status</div>
            <div className="mt-1 text-sm font-semibold text-white">
              {latestAssessment ? (
                <span className={getStatusBadgeClass(latestAssessment.status)}>
                  {latestAssessment.status.toUpperCase()}
                </span>
              ) : (
                <span className="text-slate-500">DRAFT</span>
              )}
            </div>
            <div className="text-xs text-slate-500">
              {latestAssessment
                ? `As of ${new Date(latestAssessment.created_at).toLocaleDateString()}`
                : "Ready to initialize"}
            </div>
          </div>
        </div>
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
                    className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-white/5 bg-surface-raised px-4 py-3 text-sm hover:bg-navy-light transition-colors"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-4">
                      <span className="font-medium text-slate-200">
                        Assessment &middot; {new Date(assessment.created_at).toLocaleDateString()}
                      </span>
                      <span className="text-xs text-slate-400">
                        {assessment.annual_cyber_budget
                          ? `Budget: ${formatCurrency(assessment.annual_cyber_budget, "NGN")}`
                          : "Budget: Not set"}
                      </span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className={getStatusBadgeClass(assessment.status)}>
                        {assessment.status}
                      </span>
                      <span className="text-xs font-medium text-accent hover:underline">
                        Open &rarr;
                      </span>
                    </div>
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
