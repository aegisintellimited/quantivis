import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MissingCostDiagnostic } from "../../api/investmentAnalysis";
import { DiagnosticBanner } from "./DiagnosticBanner";

const mockMissing: MissingCostDiagnostic[] = [
  {
    control_code: "pam",
    control_name: "Privileged Access Management",
    missing_capex: true,
    missing_opex: false,
    diagnostic_reason: "Benchmark unavailable and no candidate CAPEX override provided",
  },
  {
    control_code: "mfa",
    control_name: "Multi-Factor Authentication",
    missing_capex: true,
    missing_opex: true,
    diagnostic_reason: "No benchmark or candidate cost provided",
  },
];

describe("QUAN-65 Slice 65.5: DiagnosticBanner", () => {
  it("returns null when missing controls list is empty", () => {
    const { container } = render(<DiagnosticBanner missingControls={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders diagnostic information for all controls with missing cost data", () => {
    render(
      <DiagnosticBanner
        missingControls={mockMissing}
        statusReason="Decision not ready: 2 proposed control(s) lack complete prospective cost benchmarks or overrides."
      />
    );

    expect(screen.getByTestId("diagnostic-banner")).toBeInTheDocument();
    expect(screen.getByText(/Decision Incomplete — Cost Data Required/i)).toBeInTheDocument();
    expect(screen.getByText(/2 Control\(s\) Pending Cost/i)).toBeInTheDocument();

    expect(screen.getByTestId("missing-cost-pam")).toBeInTheDocument();
    expect(screen.getByText("Privileged Access Management")).toBeInTheDocument();
    expect(screen.getAllByText(/Missing CAPEX/).length).toBe(2);

    expect(screen.getByTestId("missing-cost-mfa")).toBeInTheDocument();
    expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
  });

  it("calls onFocusControl when remedy button is clicked", async () => {
    const user = userEvent.setup();
    const onFocus = vi.fn();

    render(
      <DiagnosticBanner missingControls={mockMissing} onFocusControl={onFocus} />
    );

    const remedyBtn = screen.getByTestId("btn-remedy-pam");
    await user.click(remedyBtn);

    expect(onFocus).toHaveBeenCalledWith("pam");
  });
});
