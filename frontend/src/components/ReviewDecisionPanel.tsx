import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { submitReview } from "../api/assessments";
import { classifyApiError } from "../api/errors";
import { ConfirmationDialog } from "./ConfirmationDialog";
import { ErrorState } from "./QueryState";

/**
 * QUAN-14 Phase 6: the review decision area, rendered only when
 * Assessment.status is "calibrated". Submits a real review decision
 * against POST /api/assessments/{id}/reviews and, on success, tells the
 * parent to refetch GET /calibration -- the persisted backend status is
 * always what drives the next UI state, never a value this component
 * sets locally.
 */
export function ReviewDecisionPanel({
  assessmentId,
  onDecisionMade,
}: {
  assessmentId: string;
  onDecisionMade: () => void;
}) {
  const [pendingAction, setPendingAction] = useState<"approve" | "reject" | null>(null);
  const [rejectionNote, setRejectionNote] = useState("");

  const mutation = useMutation({
    mutationFn: (decision: { status: "approved" | "rejected"; notes: string | null }) =>
      submitReview(assessmentId, decision),
    onSuccess: () => {
      setPendingAction(null);
      setRejectionNote("");
      onDecisionMade();
    },
  });

  function closeDialog() {
    if (mutation.isPending) return;
    setPendingAction(null);
    setRejectionNote("");
    mutation.reset();
  }

  return (
    <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <h3 className="text-lg font-semibold text-white">Review Decision</h3>
      <div className="mt-4 flex gap-3">
        <button
          type="button"
          onClick={() => setPendingAction("approve")}
          className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90"
        >
          Approve assessment
        </button>
        <button
          type="button"
          onClick={() => setPendingAction("reject")}
          className="rounded-md border border-white/10 px-4 py-2 text-sm font-medium text-slate-300 hover:bg-navy-light"
        >
          Reject assessment
        </button>
      </div>

      {mutation.isError && (
        <div className="mt-4">
          <ErrorState error={classifyApiError(mutation.error)} />
        </div>
      )}

      <ConfirmationDialog
        open={pendingAction === "approve"}
        title="Approve this assessment?"
        description="This will mark the assessment as approved. Once approved, no further review decision can be submitted from this page."
        confirmLabel="Approve"
        isSubmitting={mutation.isPending}
        onCancel={closeDialog}
        onConfirm={() => mutation.mutate({ status: "approved", notes: null })}
      />

      <ConfirmationDialog
        open={pendingAction === "reject"}
        title="Reject this assessment?"
        description="This will return the assessment to draft so it can be recalibrated."
        confirmLabel="Reject"
        isSubmitting={mutation.isPending}
        onCancel={closeDialog}
        onConfirm={() => mutation.mutate({ status: "rejected", notes: rejectionNote.trim() || null })}
      >
        <div className="mt-3">
          <label htmlFor="rejection-note" className="text-xs font-medium text-slate-300">
            Reviewer note (optional)
          </label>
          <p className="mt-1 text-xs text-slate-500">
            Optional, but recommended: briefly explain what needs to be reviewed or recalibrated.
          </p>
          <textarea
            id="rejection-note"
            value={rejectionNote}
            onChange={(event) => setRejectionNote(event.target.value)}
            disabled={mutation.isPending}
            rows={3}
            className="mt-2 w-full rounded-md border border-white/10 bg-surface-raised p-2 text-sm text-slate-100"
          />
        </div>
      </ConfirmationDialog>
    </div>
  );
}
