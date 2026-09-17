import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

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
                  <div
                    key={option.value}
                    className={`flex items-baseline gap-3 rounded-md border px-3 py-2 text-xs ${
                      isSelected
                        ? "border-accent bg-accent/20 text-white"
                        : "border-white/10 text-slate-300 hover:bg-navy-light"
                    }`}
                  >
                    {/* Only the option label lives inside the <label>, so the
                        radio's accessible name stays exactly "Basic"/"Advanced"/
                        etc. -- the guidance text below is always-visible
                        (per the QUAN-12-guidance decision against tooltips),
                        not part of the control's accessible name. */}
                    <label className="flex shrink-0 cursor-pointer items-baseline gap-2 font-medium">
                      <input
                        type="radio"
                        name={`maturity-${control.code}`}
                        value={option.value}
                        checked={isSelected}
                        onChange={() => setAnswers((prev) => ({ ...prev, [control.code]: option.value }))}
                        className="sr-only"
                      />
                      {option.label}
                    </label>
                    {tier && <span className="text-slate-400">{tier.description}</span>}
                  </div>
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

      <button
        type="button"
        onClick={() => mutation.mutate()}
        disabled={mutation.isPending || Object.keys(answers).length === 0}
        className="mt-6 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
      >
        {mutation.isPending ? "Saving…" : "Save answers"}
      </button>
      {mutation.isSuccess && !mutation.isPending && <p className="mt-2 text-sm text-emerald-400">Answers saved.</p>}
    </div>
  );
}
