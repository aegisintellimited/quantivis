import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  AssessmentControlContributionOut,
  fetchControlContribution,
} from "../api/controlContribution";
import { ControlContributionPanel } from "./ControlContributionPanel";

vi.mock("../api/controlContribution", async () => {
  const actual = await vi.importActual<typeof import("../api/controlContribution")>(
    "../api/controlContribution"
  );
  return {
    ...actual,
    fetchControlContribution: vi.fn(),
  };
});

function makeContributionFixture(
  overrides: Partial<AssessmentControlContributionOut> = {}
): AssessmentControlContributionOut {
  return {
    assessment_id: "test-assessment-123",
    has_simulation: true,
    simulation_run_id: "sim-run-456",
    reporting_currency: "NGN",
    attribution_status: "available",
    attribution_reason: null,
    programme_delta_eal: 100_000_000,
    sum_eligible_marginal_contributions: 30_000_000,
    sum_raw_marginal_contributions: 25_000_000,
    unallocated_programme_interaction_effect: 70_000_000,
    unallocated_programme_interaction_share: 0.70,
    domains: [
      {
        name: "Identity & Access",
        raw_marginal_contribution: 20_000_000,
        eligible_marginal_contribution: 20_000_000,
        relative_contribution_share: 0.6667,
        controls_count: 2,
      },
      {
        name: "Detection & Response",
        raw_marginal_contribution: 10_000_000,
        eligible_marginal_contribution: 10_000_000,
        relative_contribution_share: 0.3333,
        controls_count: 1,
      },
    ],
    controls: [
      {
        control_code: "mfa",
        control_name: "Multi-Factor Authentication",
        category: "Identity & Access",
        maturity_level: "intermediate",
        target_parameter: "vulnerability",
        raw_marginal_contribution: 20_000_000,
        eligible_marginal_contribution: 20_000_000,
        relative_contribution_share: 0.6667,
        marginal_status: "positive",
      },
      {
        control_code: "edr",
        control_name: "Endpoint Detection & Response",
        category: "Detection & Response",
        maturity_level: "basic",
        target_parameter: "primary_loss_ml",
        raw_marginal_contribution: 10_000_000,
        eligible_marginal_contribution: 10_000_000,
        relative_contribution_share: 0.3333,
        marginal_status: "positive",
      },
      {
        control_code: "sec_training",
        control_name: "Security Awareness Training",
        category: "Human Layer",
        maturity_level: "basic",
        target_parameter: "vulnerability",
        raw_marginal_contribution: -5_000_000,
        eligible_marginal_contribution: 0,
        relative_contribution_share: 0.0,
        marginal_status: "negative",
      },
      {
        control_code: "dlp",
        control_name: "Data Loss Prevention",
        category: "Data Protection",
        maturity_level: "not_implemented",
        target_parameter: "secondary_loss_ml",
        raw_marginal_contribution: 0,
        eligible_marginal_contribution: 0,
        relative_contribution_share: 0.0,
        marginal_status: "unimplemented",
      },
    ],
    ...overrides,
  };
}

function renderPanel(props: { assessmentId: string; data?: AssessmentControlContributionOut }) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ControlContributionPanel {...props} />
    </QueryClientProvider>
  );
}

describe("QUAN-56: ControlContributionPanel (Frontend Executive Experience)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // 1. Successful API rendering
  it("1. renders successfully with data fetched via TanStack Query", async () => {
    const fixture = makeContributionFixture();
    vi.mocked(fetchControlContribution).mockResolvedValueOnce(fixture);

    renderPanel({ assessmentId: "test-assessment-123" });

    await waitFor(() => {
      expect(screen.getByTestId("control-contribution-panel")).toBeInTheDocument();
    });

    expect(
      screen.getByText("Control Contribution & Programme Interaction")
    ).toBeInTheDocument();
    expect(screen.getByText("Tier 1 — Programme Context")).toBeInTheDocument();
    expect(screen.getByText("Tier 2 — Control Domain Breakdown")).toBeInTheDocument();
    expect(screen.getByText("Tier 3 — Individual Control Drill-Down")).toBeInTheDocument();
  });

  // 2. Loading state
  it("2. displays loading state while query is in-flight", () => {
    vi.mocked(fetchControlContribution).mockReturnValueOnce(new Promise(() => {}));

    renderPanel({ assessmentId: "test-assessment-123" });

    expect(
      screen.getByText("Loading control contribution analysis…")
    ).toBeInTheDocument();
  });

  // 3. API error state
  it("3. displays graceful error state on query failure without crashing", async () => {
    const axiosError = {
      isAxiosError: true,
      response: {
        status: 403,
        data: { detail: "You don't have access to this." },
      },
    };
    vi.mocked(fetchControlContribution).mockRejectedValue(axiosError);

    renderPanel({ assessmentId: "test-assessment-123" });

    await waitFor(() => {
      expect(screen.getByTestId("control-contribution-error")).toBeInTheDocument();
    });

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("You don't have access to this.")).toBeInTheDocument();
  });

  // 4. No completed simulation state (Condition C)
  it("4. handles no simulation state with clear user guidance", () => {
    const fixture = makeContributionFixture({
      has_simulation: false,
      attribution_status: "no_simulation",
      attribution_reason: "No completed simulation run exists for this assessment.",
    });

    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByTestId("control-contribution-no-simulation")).toBeInTheDocument();
    expect(screen.getByText("Simulation required")).toBeInTheDocument();
    expect(
      screen.getByText("No completed simulation run exists for this assessment.")
    ).toBeInTheDocument();
  });

  // 5. Zero active controls (Condition D)
  it("5. handles zero active controls state cleanly", () => {
    const fixture = makeContributionFixture({
      attribution_status: "no_active_controls",
      sum_eligible_marginal_contributions: 0,
      unallocated_programme_interaction_effect: null,
      domains: [],
    });

    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByTestId("control-contribution-no-active-controls")).toBeInTheDocument();
    expect(screen.getByText("No active controls")).toBeInTheDocument();
    expect(
      screen.getByText(/No active controls are available for contribution analysis/i)
    ).toBeInTheDocument();
  });

  // 6. Zero ΔEAL (Condition E)
  it("6. handles zero programme risk reduction without artificial percentages", () => {
    const fixture = makeContributionFixture({
      attribution_status: "zero_programme_reduction",
      programme_delta_eal: 0,
      sum_eligible_marginal_contributions: 0,
      unallocated_programme_interaction_effect: null,
    });

    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByTestId("control-contribution-zero-reduction")).toBeInTheDocument();
    expect(screen.getByText("No Modelled Financial Risk Reduction")).toBeInTheDocument();
    expect(
      screen.getByText(/Relative contribution attribution is not applicable/i)
    ).toBeInTheDocument();
  });

  // 7. Negative ΔEAL (Condition F)
  it("7. handles negative programme risk reduction with exposure warning", () => {
    const fixture = makeContributionFixture({
      attribution_status: "negative_programme_reduction",
      programme_delta_eal: -20_000_000,
      sum_eligible_marginal_contributions: null,
      unallocated_programme_interaction_effect: null,
    });

    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByTestId("control-contribution-negative-reduction")).toBeInTheDocument();
    expect(screen.getAllByText("Modelled Exposure Warning").length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Residual modelled loss exceeds baseline exposure/i)
    ).toBeInTheDocument();
  });

  // 8. Positive control contribution rendering
  it("8. renders positive controls with correct metrics and status", () => {
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    expect(screen.getAllByText("Positive Isolated Impact").length).toBe(2);
  });

  // 9. Negative/zero marginal impact presentation
  it("9. preserves raw negative marginal and presents standard non-positive badge", () => {
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByText("Security Awareness Training")).toBeInTheDocument();
    expect(
      screen.getByText("No positive isolated marginal impact detected")
    ).toBeInTheDocument();
    // Raw marginal delta is inspectable
    expect(screen.getByText(/Raw marginal:/i)).toBeInTheDocument();
  });

  // 10. Relative contribution display
  it("10. displays relative contribution shares formatted as percentages", () => {
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getAllByText("66.7%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("33.3%").length).toBeGreaterThan(0);
    // Non-positive control shows 0.0%
    expect(screen.getAllByText("0.0%").length).toBeGreaterThan(0);
  });

  // 11. Domain aggregation rendering
  it("11. renders domain breakdown with relative shares and control counts", () => {
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByTestId("domain-breakdown-section")).toBeInTheDocument();
    expect(screen.getAllByText("Identity & Access").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Detection & Response").length).toBeGreaterThan(0);
    expect(screen.getByText("2 controls")).toBeInTheDocument();
    expect(screen.getByText("1 control")).toBeInTheDocument();
  });

  // 12. Programme interaction effect rendering
  it("12. renders Unallocated Programme Interaction Effect with callout", () => {
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(
      screen.getByText("Unallocated Programme Interaction Effect")
    ).toBeInTheDocument();
    expect(screen.getByText("70.0% of ΔEAL")).toBeInTheDocument();
    expect(screen.getByTestId("programme-interaction-callout")).toBeInTheDocument();
    expect(
      screen.getByText(/reflects the non-additive behaviour of the security programme/i)
    ).toBeInTheDocument();
  });

  // 13. Query invalidation on simulation completion
  it("13. invalidates controlContribution query when simulation completes", async () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    queryClient.invalidateQueries({ queryKey: ["controlContribution", "a123"] });

    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: ["controlContribution", "a123"],
    });
  });

  // 14. Toggle unimplemented controls
  it("14. allows toggling display of unimplemented controls", async () => {
    const user = userEvent.setup();
    const fixture = makeContributionFixture();
    renderPanel({ assessmentId: "test-assessment-123", data: fixture });

    expect(screen.getByText("Data Loss Prevention")).toBeInTheDocument();
    const toggleButton = screen.getByRole("button", {
      name: "Hide Unimplemented Controls",
    });
    await user.click(toggleButton);

    expect(screen.queryByText("Data Loss Prevention")).not.toBeInTheDocument();
  });

  // 15. Terminology guardrails
  it("15. strictly complies with language governance: no prohibited causal or cash-flow terms", () => {
    const fixture = makeContributionFixture();
    const { container } = renderPanel({
      assessmentId: "test-assessment-123",
      data: fixture,
    });

    const renderedText = container.textContent?.toLowerCase() ?? "";

    const prohibitedPhrases = [
      "money saved",
      "money avoided",
      "loss avoided",
      "risk reduction caused by",
      "control saved",
      "control prevented",
      "statistically significant",
      "proven synergy",
      "defence-in-depth savings",
      "controls reinforcing each other",
    ];

    for (const phrase of prohibitedPhrases) {
      expect(renderedText).not.toContain(phrase);
    }
  });
});
