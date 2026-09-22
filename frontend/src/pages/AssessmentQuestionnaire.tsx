import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { fetchAssessment } from "../api/assessments";
import { classifyApiError, queryRetryPolicy } from "../api/errors";
import { fetchAssessmentControls, submitControlResponses, type MaturityLevel } from "../api/questionnaire";
import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { ErrorState, LoadingState } from "../components/QueryState";

/**
 * QUAN-12: the control maturity questionnaire. Object-keyed local state
 * (Record<control_code, maturity_level>) rather than one useState per
 * control -- a minimal evolution of Login.tsx/Register.tsx's own plain-
 * controlled-input pattern (no form library), scaled to a fixed 10-item
 * list. Partial submission is supported by design: only the controls
 * present in `answers` are sent, and only those specific control_codes
 * are touched server-side (per-control upsert, app/questionnaire.py) --
 * a previously-saved answer for a control not touched in this save is
 * never silently erased.
 *
 * Patch v1.0.2:
 * - P1: entire visible option card is a semantic <label> associated with the
 *   radio input (aria-label preserves the exact tier name for accessibility),
 *   allowing clicks anywhere on the card, guidance text, or label to register.
 * - P2: when assessment.status === "approved", questionnaire transitions to
 *   read-only: inputs are disabled, locked banner is shown, and save action
 *   is hidden to prevent misleading UI and backend 409 Conflict.
 */
const MATURITY_OPTIONS: { value: MaturityLevel; label: string }[] = [
  { value: "not_implemented", label: "Not Implemented" },
  { value: "basic", label: "Basic" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
];

export function AssessmentQuestionnairePage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();

  const assessmentQuery = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => fetchAssessment(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ["assessmentControls", id],
    queryFn: () => fetchAssessmentControls(id as string),
    enabled: Boolean(id),
    retry: queryRetryPolicy,
  });

  const [answers, setAnswers] = useState<Record<string, MaturityLevel>>({});

  useEffect(() => {
    if (!data) return;
    const initial: Record<string, MaturityLevel> = {};
    for (const control of data) {
      if (control.current_maturity_level) {
        initial[control.code] = control.current_maturity_level;
      }
    }
    setAnswers(initial);
  }, [data]);

  const mutation = useMutation({
    mutationFn: () =>
      submitControlResponses(
        id as string,
        Object.entries(answers).map(([control_code, maturity_level]) => ({ control_code, maturity_level }))
      ),
    onSuccess: (updated) => {
      queryClient.setQueryData(["assessmentControls", id], updated);
    },
  });

  if (isLoading || assessmentQuery.isLoading) {
    return <LoadingState />;
  }

  if (error) {
    return <ErrorState error={classifyApiError(error)} />;
  }

  if (assessmentQuery.error) {
    return <ErrorState error={classifyApiError(assessmentQuery.error)} />;
  }

  if (!data) {
    return null;
  }

  const isApproved = assessmentQuery.data?.status?.toLowerCase() === "approved";

  return (
    <div>
      <AssessmentSubNav />
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-white">Control Maturity Questionnaire</h1>
          <p className="mt-1 text-sm text-slate-400">
            Answer as many controls as you have information for now — you can save partial answers and come back
            later. Any control left unanswered is treated as Not Implemented during calibration.
          </p>
        </div>
        <Link
          to={`/assessments/${id}/review`}
          className="shrink-0 rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
        >
          Back to assessment
        </Link>
      </div>

      {isApproved && (
        <div
          role="status"
          className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-slate-200"
        >
          <div className="flex items-center gap-2">
            <span className="text-amber-400 font-semibold">Assessment Locked</span>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-400 uppercase tracking-wider">
              Approved
            </span>
          </div>
          <p className="mt-1 text-slate-300">
            This assessment is approved. Questionnaire answers are locked in read-only mode.
          </p>
        </div>
      )}

      <div className="mt-6 flex flex-col gap-3">
        {data.map((control) => (
          <div key={control.code} className="rounded-xl border border-white/5 bg-surface-card p-4 shadow-card">
            <div className="flex items-baseline gap-2">
              <h3 className="text-sm font-semibold text-white">{control.name}</h3>
              {control.category && (
                <span className="text-xs uppercase tracking-wide text-slate-500">{control.category}</span>
              )}
            </div>
            {control.description && <p className="mt-1 text-xs text-slate-400">{control.description}</p>}

            <div className="mt-3 flex flex-col gap-2">
              {MATURITY_OPTIONS.map((option) => {
                const tier = control.tiers.find((t) => t.level === option.value);
                const isSelected = (answers[control.code] ?? control.current_maturity_level) === option.value;
                return (
                  <label
                    key={option.value}
                    data-testid={`option-${control.code}-${option.value}`}
                    className={`flex items-baseline gap-3 rounded-md border px-3 py-2 text-xs transition-colors ${
                      isApproved ? "cursor-default" : "cursor-pointer"
                    } ${
                      isSelected
                        ? "border-accent bg-accent/20 text-white"
                        : isApproved
                        ? "border-white/5 text-slate-400 opacity-75"
                        : "border-white/10 text-slate-300 hover:bg-navy-light"
                    }`}
                  >
                    <input
                      type="radio"
                      name={`maturity-${control.code}`}
                      value={option.value}
                      checked={isSelected}
                      disabled={isApproved}
                      aria-label={option.label}
                      onChange={() => {
                        if (!isApproved) {
                          setAnswers((prev) => ({ ...prev, [control.code]: option.value }));
                        }
                      }}
                      className="sr-only"
                    />
                    <span className="shrink-0 font-medium">{option.label}</span>
                    {tier && <span className="text-slate-400">{tier.description}</span>}
                  </label>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {mutation.isError && (
        <div className="mt-4">
          <ErrorState error={classifyApiError(mutation.error)} />
        </div>
      )}

      {!isApproved && (
        <button
          type="button"
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending || Object.keys(answers).length === 0}
          className="mt-6 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
        >
          {mutation.isPending ? "Saving…" : "Save answers"}
        </button>
      )}
      {mutation.isSuccess && !mutation.isPending && <p className="mt-2 text-sm text-emerald-400">Answers saved.</p>}
    </div>
  );
}
