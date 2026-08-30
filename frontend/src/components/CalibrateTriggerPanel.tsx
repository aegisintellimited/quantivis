import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { calibrateAssessment, type AssessmentOut } from "../api/assessments";
import { classifyApiError } from "../api/errors";
import { useAuth } from "../context/AuthContext";
import { ConfirmationDialog } from "./ConfirmationDialog";
import { ErrorState } from "./QueryState";

/**
 * QUAN-48: the calibrate-trigger area, matching SimulationTriggerPanel.tsx's
 * mutation/ConfirmationDialog/role-gating shape exactly. Shown in BOTH of
 * AssessmentReviewPage's draft states -- never-calibrated (QUAN-12's
 * neutral state) and rejected-back-to-draft (the "Returned to draft"
 * banner) -- calibrate_assessment() already fully supports recalibrating
 * a draft assessment either way. Visibility is unconditional whenever
 * status is "draft", not gated on "at least one control answered":
 * calibrate_assessment() already treats zero answers as fully valid
 * (defaults every control to Not Implemented), so there's no technical
 * reason to hide the button first.
 */
const ALLOWED_TRIGGER_ROLES = new Set(["risk_analyst", "ciso", "administrator"]);

export function CalibrateTriggerPanel({
  assessmentId,
  onCalibrated,
}: {
  assessmentId: string;
  onCalibrated: (assessment: AssessmentOut) => void;
}) {
  const { currentUser } = useAuth();
  const [confirmOpen, setConfirmOpen] = useState(false);

  const role = currentUser?.memberships?.[0]?.role;
  const canTrigger = role !== undefined && ALLOWED_TRIGGER_ROLES.has(role);

  const mutation = useMutation({
    mutationFn: () => calibrateAssessment(assessmentId),
    onSuccess: (assessment) => {
      setConfirmOpen(false);
      onCalibrated(assessment);
    },
  });

  if (!canTrigger) {
    return null;
  }

  function closeDialog() {
    if (mutation.isPending) return;
    setConfirmOpen(false);
    mutation.reset();
  }

  return (
    <div className="mt-4 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <h3 className="text-lg font-semibold text-white">Calibrate</h3>
      <p className="mt-1 text-sm text-slate-400">
        Calculates this assessment's calibrated FAIR values from the answered questionnaire. Any control not
        answered defaults to Not Implemented.
      </p>

      <button
        type="button"
        onClick={() => setConfirmOpen(true)}
        className="mt-4 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90"
      >
        Calibrate
      </button>

      {mutation.isError && (
        <div className="mt-4">
          <ErrorState error={classifyApiError(mutation.error)} />
        </div>
      )}

      <ConfirmationDialog
        open={confirmOpen}
        title="Run calibration?"
        description="This calculates the assessment's calibrated FAIR values from the answered questionnaire. Any control not answered defaults to Not Implemented."
        confirmLabel="Confirm"
        isSubmitting={mutation.isPending}
        onCancel={closeDialog}
        onConfirm={() => mutation.mutate()}
      />
    </div>
  );
}
