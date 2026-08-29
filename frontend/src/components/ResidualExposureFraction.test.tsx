import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ResidualExposureFraction } from "./ResidualExposureFraction";

/**
 * QUAN-14 Phase 3/4: pure unit tests (synthetic props, no network)
 * pinning down the exact, non-negotiable terminology wording -- fast
 * and independent of whatever real data happens to exist, complementing
 * the real-HTTP integration tests in pages/AssessmentReview.test.tsx.
 *
 * Phase 4 removed the nonzero-case "{n} contributing controls" line --
 * superseded by ContributingRule's actual rule-by-rule evidence list,
 * rendered by ParameterComparison. The zero-case note is unchanged.
 */

describe("ResidualExposureFraction", () => {
  it("uses the literal term 'Residual Exposure Fraction'", () => {
    render(
      <ResidualExposureFraction targetParameter="vulnerability" residualExposureFraction={0.25} contributingRuleCount={2} />
    );
    expect(screen.getByText(/Residual Exposure Fraction/)).toBeInTheDocument();
  });

  it("never uses 'risk score', 'risk reduction score', or 'confidence score'", () => {
    const { container } = render(
      <ResidualExposureFraction targetParameter="tef" residualExposureFraction={0.25} contributingRuleCount={1} />
    );
    const text = container.textContent ?? "";
    expect(text).not.toMatch(/risk score/i);
    expect(text).not.toMatch(/risk reduction score/i);
    expect(text).not.toMatch(/confidence score/i);
  });

  it("renders the raw decimal value exactly as supplied", () => {
    render(
      <ResidualExposureFraction targetParameter="vulnerability" residualExposureFraction={0.25} contributingRuleCount={1} />
    );
    expect(screen.getByText("0.25")).toBeInTheDocument();
  });

  it("describes vulnerability's calibrated value as a real probability", () => {
    render(
      <ResidualExposureFraction targetParameter="vulnerability" residualExposureFraction={0.25} contributingRuleCount={1} />
    );
    expect(screen.getByText(/the calibrated value above is itself a real, post-adjustment probability/)).toBeInTheDocument();
  });

  it("explicitly states TEF is not a probability", () => {
    render(<ResidualExposureFraction targetParameter="tef" residualExposureFraction={0.25} contributingRuleCount={1} />);
    expect(screen.getByText(/Not a probability of anything/)).toBeInTheDocument();
    expect(screen.queryByText(/real, post-adjustment probability/)).not.toBeInTheDocument();
  });

  it("explicitly states Primary Loss is not a probability", () => {
    render(
      <ResidualExposureFraction targetParameter="primary_loss" residualExposureFraction={0.25} contributingRuleCount={1} />
    );
    expect(screen.getByText(/Not a probability of anything/)).toBeInTheDocument();
    expect(screen.queryByText(/real, post-adjustment probability/)).not.toBeInTheDocument();
  });

  it("QUAN-14 Phase 4: shows no contributing-rule count text when rules exist -- the actual rule list is rendered by ParameterComparison/ContributingRule instead", () => {
    render(<ResidualExposureFraction targetParameter="tef" residualExposureFraction={0.5} contributingRuleCount={5} />);
    expect(screen.queryByText(/contributing control/)).not.toBeInTheDocument();
  });

  it("explains the zero-contributing-rules state as a legitimate, expected outcome -- not an error", () => {
    render(<ResidualExposureFraction targetParameter="vulnerability" residualExposureFraction={1.0} contributingRuleCount={0} />);
    expect(
      screen.getByText("No applicable controls for this parameter — the calibrated value matches the reference baseline.")
    ).toBeInTheDocument();
  });

  it("does not apply error/warning role or styling to the zero-contributing-rules state", () => {
    const { container } = render(
      <ResidualExposureFraction targetParameter="vulnerability" residualExposureFraction={1.0} contributingRuleCount={0} />
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(container.querySelector(".text-red-200, .text-amber-200, .text-yellow-200")).toBeNull();
  });
});
