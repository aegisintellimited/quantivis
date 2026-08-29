import { ReactNode, useEffect, useRef } from "react";

/**
 * QUAN-14 Phase 6: a single reusable confirmation dialog for both
 * approve and reject -- the shape (title, body, optional extra content,
 * Cancel/Confirm) is genuinely identical between the two.
 *
 * Uses the native <dialog> element + showModal(), per the approved
 * plan: real dialog semantics, native focus-on-open and focus-trapping,
 * and (in modern browsers) native return-of-focus to the triggering
 * element on close -- verified empirically in the real-browser check
 * rather than assumed from spec compliance alone.
 *
 * Escape fires the dialog's native "cancel" event, which is
 * prevented while a submission is in flight (blocking Escape mid-
 * request) and otherwise calls onCancel. The Cancel button routes
 * through the same onCancel, and both Cancel and Confirm are disabled
 * during submission -- a deliberate choice: there is no way to actually
 * cancel an in-flight request, so the dialog stays put until it
 * resolves.
 */
export function ConfirmationDialog({
  open,
  title,
  description,
  confirmLabel,
  onConfirm,
  onCancel,
  isSubmitting,
  children,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  isSubmitting: boolean;
  children?: ReactNode;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      className="rounded-xl border border-white/10 bg-surface-card p-6 text-slate-100 shadow-card backdrop:bg-black/60"
      onCancel={(event) => {
        if (isSubmitting) {
          event.preventDefault();
          return;
        }
        onCancel();
      }}
    >
      <h2 className="text-lg font-semibold text-white">{title}</h2>
      <p className="mt-2 text-sm text-slate-300">{description}</p>

      {children}

      <div role="status" aria-live="polite" className="mt-3 text-xs text-slate-400">
        {isSubmitting ? "Submitting…" : ""}
      </div>

      <div className="mt-4 flex justify-end gap-3">
        <button
          type="button"
          onClick={onCancel}
          disabled={isSubmitting}
          className="rounded-md border border-white/10 px-3 py-1.5 text-sm font-medium text-slate-300 hover:bg-navy-light disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={isSubmitting}
          className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
        >
          {confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
