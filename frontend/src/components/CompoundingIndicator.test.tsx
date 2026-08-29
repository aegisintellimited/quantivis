import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CompoundingIndicator } from "./CompoundingIndicator";

/**
 * QUAN-14 Phase 5: pure unit tests (synthetic props, no network) for
 * the three-tier compounding indicator. Critical (residual_exposure_
 * fraction <= 0.10) is not reachable by the real-HTTP integration
 * fixture today -- explicit control answers require QUAN-42, not yet
 * built -- so this file is the only place Critical's exact wording and
 * treatment are proven, per the accepted gap.
 */

describe("CompoundingIndicator -- tier selection", () => {
  it("renders nothing below the 2-rule floor", () => {
    const { container } = render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={1} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing at zero rules", () => {
    const { container } = render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={0} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("Informational: 2 rules, fraction above thresholds", () => {
    render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={2} />);
    expect(screen.getByText("Combined effect of 2 contributing controls.")).toBeInTheDocument();
    expect(screen.queryByText("Compounding note")).not.toBeInTheDocument();
    expect(screen.queryByText("Compounding note (high impact)")).not.toBeInTheDocument();
  });

  it("Informational: 3 rules, fraction above thresholds", () => {
    render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={3} />);
    expect(screen.getByText("Combined effect of 3 contributing controls.")).toBeInTheDocument();
  });

  it("Warning: 4+ rules even at fraction 1.0 (the real ransomware/primary_loss-style case)", () => {
    render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={5} />);
    expect(screen.getByText("Compounding note")).toBeInTheDocument();
    expect(
      screen.getByText(
        "This calibration reflects the combined multiplicative effect of 5 controls. Multiplicative compounding is a modelling assumption and may overstate combined benefit where controls have overlapping effects."
      )
    ).toBeInTheDocument();
  });

  it("Warning: fraction <= 0.25 with only 2 rules also triggers Warning, not Informational", () => {
    render(<CompoundingIndicator residualExposureFraction={0.25} contributingRuleCount={2} />);
    expect(screen.getByText("Compounding note")).toBeInTheDocument();
    expect(screen.queryByText(/^Combined effect of/)).not.toBeInTheDocument();
  });

  it("Critical: fraction <= 0.10 -- the tier real data cannot produce today", () => {
    render(<CompoundingIndicator residualExposureFraction={0.1} contributingRuleCount={4} />);
    expect(screen.getByText("Compounding note (high impact)")).toBeInTheDocument();
    expect(
      screen.getByText(
        "This calibration reflects the combined multiplicative effect of 4 controls. Multiplicative compounding is a modelling assumption and may overstate combined benefit where controls have overlapping effects."
      )
    ).toBeInTheDocument();
  });

  it("Critical takes precedence over Warning when both conditions are met (highest tier wins)", () => {
    render(<CompoundingIndicator residualExposureFraction={0.05} contributingRuleCount={5} />);
    expect(screen.getByText("Compounding note (high impact)")).toBeInTheDocument();
    expect(screen.queryByText("Compounding note")).not.toBeInTheDocument();
  });

  it("never says the calibration is wrong", () => {
    const { container: warningContainer } = render(
      <CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={4} />
    );
    expect(warningContainer.textContent ?? "").not.toMatch(/is wrong/i);
    const { container: criticalContainer } = render(
      <CompoundingIndicator residualExposureFraction={0.05} contributingRuleCount={4} />
    );
    expect(criticalContainer.textContent ?? "").not.toMatch(/is wrong/i);
  });

  it("Warning and Critical are textually distinguishable from each other, not just visually", () => {
    const warningRender = render(<CompoundingIndicator residualExposureFraction={1.0} contributingRuleCount={4} />);
    const warningLabel = screen.getByText("Compounding note").textContent;
    warningRender.unmount();

    render(<CompoundingIndicator residualExposureFraction={0.05} contributingRuleCount={4} />);
    const criticalLabel = screen.getByText("Compounding note (high impact)").textContent;

    expect(warningLabel).not.toBe(criticalLabel);
  });
});
