import type { ClassifiedError } from "../api/errors";

/**
 * QUAN-14 Phase 1 foundation: small, domain-independent presentation
 * components for authenticated data-fetching states. These know nothing
 * about Assessment, Calibration, RiskModel, or any Review Gate concept --
 * a future page passes a ClassifiedError (see api/errors.ts) and gets
 * back an appropriate, accessible rendering.
 */

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center py-8 text-sm text-slate-400">
      {label}
    </div>
  );
}

const ERROR_MESSAGES: Record<ClassifiedError["kind"], (error: ClassifiedError) => string> = {
  FORBIDDEN: () => "You don't have access to this.",
  NOT_FOUND: (error) => error.detail ?? "Not found.",
  CONFLICT: (error) => error.detail ?? "This action can't be completed right now.",
  VALIDATION_ERROR: () => "The request was invalid.",
  // SERVER_ERROR and UNKNOWN_ERROR deliberately never use error.detail --
  // even though the backend's own 500 messages are already scrubbed
  // (see calibration_engine.py's/calibration_reader.py's exception
  // mapping), this is defense in depth against a future endpoint that
  // isn't as careful.
  SERVER_ERROR: () => "Something went wrong. Please try again.",
  NETWORK_ERROR: () => "Unable to reach the server. Check your connection.",
  UNKNOWN_ERROR: () => "Something went wrong. Please try again.",
};

export function ErrorState({ error }: { error: ClassifiedError }) {
  const message = ERROR_MESSAGES[error.kind](error);

  return (
    <div
      role="alert"
      className="rounded-lg border border-red-900/40 bg-red-950/20 px-4 py-3 text-sm text-red-200"
    >
      {message}
    </div>
  );
}
