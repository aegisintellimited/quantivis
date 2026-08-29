/**
 * QUAN-14 Phase 6 TEST-ONLY. jsdom 29 (as used by this project's Vitest
 * setup) does not implement HTMLDialogElement.showModal()/close() at
 * all -- calling showModal() throws "is not a function", which would
 * crash any jsdom test that opens ConfirmationDialog. This is a real,
 * confirmed gap (verified empirically, not assumed), not something to
 * silently work around by claiming full coverage: this minimal shim
 * only makes `.open` toggle and content render/un-render correctly. It
 * does NOT implement real focus-trapping or Escape-triggers-the-
 * "cancel"-event semantics -- those are accepted as covered only by the
 * mandatory real-browser check, per the explicitly accepted gap.
 *
 * Import this explicitly in test files that render ConfirmationDialog.
 * Not added to the shared src/test/setup.ts, so it has zero effect on
 * any test that doesn't need it.
 */
if (typeof HTMLDialogElement !== "undefined" && !HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
}
