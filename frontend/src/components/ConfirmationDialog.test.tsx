import "../test/dialogPolyfill";

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ConfirmationDialog } from "./ConfirmationDialog";

/**
 * QUAN-14 Phase 6: pure unit tests (synthetic props, no network).
 *
 * jsdom does not implement HTMLDialogElement.showModal()/close() at all
 * (confirmed empirically -- calling it throws "is not a function"
 * without the polyfill imported above). The polyfill only makes the
 * `open` attribute toggle and content render correctly; it does NOT
 * implement real focus-trapping or Escape-triggers-"cancel" semantics.
 * Those are proven only by the mandatory real-browser check, per the
 * explicitly accepted gap -- not claimed here.
 */

function renderDialog(overrides: Partial<Parameters<typeof ConfirmationDialog>[0]> = {}) {
  const onConfirm = vi.fn();
  const onCancel = vi.fn();
  const utils = render(
    <ConfirmationDialog
      open
      title="Approve this assessment?"
      description="This will mark the assessment as approved."
      confirmLabel="Approve"
      isSubmitting={false}
      onConfirm={onConfirm}
      onCancel={onCancel}
      {...overrides}
    />
  );
  return { ...utils, onConfirm, onCancel };
}

describe("ConfirmationDialog", () => {
  it("has the open attribute set when open=true", () => {
    renderDialog({ open: true });
    expect(document.querySelector("dialog")).toHaveAttribute("open");
  });

  it("does not have the open attribute when open=false", () => {
    renderDialog({ open: false });
    expect(document.querySelector("dialog")).not.toHaveAttribute("open");
  });

  it("renders the exact provided title and description", () => {
    renderDialog({ title: "Reject this assessment?", description: "This will return the assessment to draft so it can be recalibrated." });
    expect(screen.getByText("Reject this assessment?")).toBeInTheDocument();
    expect(screen.getByText("This will return the assessment to draft so it can be recalibrated.")).toBeInTheDocument();
  });

  it("calls onConfirm when the confirm button is clicked", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderDialog({ confirmLabel: "Approve" });
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("calls onCancel when the cancel button is clicked", async () => {
    const user = userEvent.setup();
    const { onCancel } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("disables both Cancel and Confirm while submitting", () => {
    renderDialog({ isSubmitting: true, confirmLabel: "Approve" });
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  });

  it("announces a submitting status via a live region", () => {
    renderDialog({ isSubmitting: true });
    expect(screen.getByRole("status")).toHaveTextContent("Submitting…");
  });

  it("shows no submitting text when not submitting", () => {
    renderDialog({ isSubmitting: false });
    expect(screen.getByRole("status")).toHaveTextContent("");
  });

  it("renders children (e.g. the rejection note field) inside the dialog", () => {
    renderDialog({ children: <textarea aria-label="Reviewer note (optional)" /> });
    expect(screen.getByLabelText("Reviewer note (optional)")).toBeInTheDocument();
  });
});
