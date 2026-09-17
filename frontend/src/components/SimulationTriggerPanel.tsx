import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { classifyApiError } from "../api/errors";
import { triggerSimulation, type SimulationRunOut } from "../api/simulations";
import { useAuth } from "../context/AuthContext";
import { ConfirmationDialog } from "./ConfirmationDialog";
import { ErrorState } from "./QueryState";

/**
 * QUAN-44: the simulation-trigger area, matching ReviewDecisionPanel.tsx's
 * mutation/ConfirmationDialog shape exactly. Visibility is role-gated
 * UI-only, per QUAN-38's real policy (RISK_ANALYST/CISO/ADMINISTRATOR
 * can trigger, EXECUTIVE cannot) -- reusing Dashboard.tsx's/AppShell.tsx's
 * existing memberships[0] simplification, not inventing a new one. This
 * is never the actual security boundary; the server-side _require_role
 * check is, and QueryState.tsx's existing generic FORBIDDEN handling
 * already covers the case where this hide is ever wrong (stale data,
 * multi-org edge case).
 */
const ALLOWED_TRIGGER_ROLES = new Set(["risk_analyst", "ciso", "administrator"]);

export function SimulationTriggerPanel({
  assessmentId,
  onSimulated,
}: {
  assessmentId: string;
  onSimulated: (run: SimulationRunOut) => void;
}) {
  const { currentUser } = useAuth();
  const [confirmOpen, setConfirmOpen] = useState(false);

  const role = currentUser?.memberships?.[0]?.role;
  const canTrigger = role !== undefined && ALLOWED_TRIGGER_ROLES.has(role);

  const mutation = useMutation({
    mutationFn: () => triggerSimulation(assessmentId),
    onSuccess: (run) => {
      setConfirmOpen(false);
      onSimulated(run);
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
    <div className="mt-6 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <h3 className="text-lg font-semibold text-white">Run simulation</h3>
      <p className="mt-1 text-sm text-slate-400">
        Runs the Monte Carlo simulation against this assessment's approved calibration.
      </p>

      <button
        type="button"
        onClick={() => setConfirmOpen(true)}
        disabled={mutation.isPending}
        className="mt-4 inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {mutation.isPending ? (
          <>
            <svg
              className="h-4 w-4 animate-spin text-white"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              ></circle>
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              ></path>
            </svg>
            <span>Running Monte Carlo simulation...</span>
          </>
        ) : (
          <span>Run simulation</span>
        )}
      </button>

      {mutation.isPending && (
        <p className="mt-2 text-xs text-amber-300 animate-pulse">
          Monte Carlo trials are executing on the analytical engine. Please wait for completion...
        </p>
      )}

      {mutation.isError && (
        <div className="mt-4">
          <ErrorState error={classifyApiError(mutation.error)} />
        </div>
      )}

      <ConfirmationDialog
        open={confirmOpen}
        title="Run a new simulation?"
        description="This will run a new simulation and add it to this assessment's history. Previous results, if any, are kept, not replaced."
        confirmLabel="Confirm"
        isSubmitting={mutation.isPending}
        onCancel={closeDialog}
        onConfirm={() => mutation.mutate()}
      />
    </div>
  );
}
