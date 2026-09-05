import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { ProgrammeValueOut } from "../api/programmeValue";
import { ProgrammeValueDashboard } from "./ProgrammeValueDashboard";

function makeFixture(overrides: Partial<ProgrammeValueOut> = {}): ProgrammeValueOut {
  return {
    assessment_id: "test-assessment-123",
    reporting_currency: "NGN",
    has_simulation: true,
    has_actual_investments: true,
    has_matching_actual_investments: true,
    simulation_run_id: "sim-run-456",
    simulation_completed_at: "2026-09-05T08:00:00Z",
    baseline_exposure: {
      eal_mean: 100_000_000,
      eal_median: 90_000_000,
      p95: 250_000_000,
      p99: 400_000_000,
    },
    residual_exposure: {
      eal_mean: 40_000_000,
      eal_median: 36_000_000,
      p95: 110_000_000,
      p99: 180_000_000,
    },
    risk_reduction: {
      estimated_financial_risk_reduction: 60_000_000,
      estimated_financial_risk_reduction_eal_mean: 60_000_000,
      delta_p95: 140_000_000,
      delta_p99: 220_000_000,
    },
    investment_summary: {
      annualised_actual_opex: 15_000_000,
      annualised_actual_capex: 5_000_000,
      annualised_actual_investment: 20_000_000,
      actual_investments_count: 3,
      reference_investments_count: 1,
      annualised_reference_cost_by_currency: { NGN: 10_000_000 },
      non_matching_annualised_actual_spend: {},
    },
    programme_value: {
      modelled_net_programme_value: 40_000_000,
      cost_effectiveness: 3.0,
      cost_effectiveness_ratio: 3.0,
      qualifier: "All figures are gross of insurance and before insurance recovery.",
    },
    ...overrides,
  };
}

function renderDashboard(data: ProgrammeValueOut) {
  return render(
    <MemoryRouter>
      <ProgrammeValueDashboard assessmentId={data.assessment_id} data={data} />
    </MemoryRouter>
  );
}

describe("QUAN-55: ProgrammeValueDashboard (presentation boundary)", () => {
  it("renders standard executive financial bridge with exact values from API", () => {
    const fixture = makeFixture();
    renderDashboard(fixture);

    // Headline & narrative
    expect(screen.getByText("Programme Value Summary")).toBeInTheDocument();
    expect(screen.getByTestId("executive-narrative")).toBeInTheDocument();
    expect(screen.getAllByText(/Estimated Financial Risk Reduction/i).length).toBeGreaterThan(0);

    // 6 Waterfall pillars
    expect(screen.getByText("Baseline Exposure")).toBeInTheDocument();
    expect(screen.getByText("Residual Exposure")).toBeInTheDocument();
    expect(screen.getByText("Actual Investment")).toBeInTheDocument();
    expect(screen.getByText("Net Programme Value")).toBeInTheDocument();
    expect(screen.getAllByText("Cost Effectiveness").length).toBe(2);

    // Mandatory gross-of-insurance labels
    expect(screen.getByText("Baseline Expected Annual Loss (before insurance recovery)")).toBeInTheDocument();
    expect(screen.getByText("Residual Expected Annual Loss (before insurance recovery)")).toBeInTheDocument();
    expect(screen.getByText("Estimated Financial Risk Reduction (before insurance recovery)")).toBeInTheDocument();

    // Cost-effectiveness formatted in narrative and card
    expect(screen.getAllByText("3.00x").length).toBe(2);

    // Ledger navigation link
    expect(screen.getByText(/Security Investments Ledger/)).toBeInTheDocument();

    // Banned phrasing check
    expect(screen.queryByText(/money saved/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/actual savings/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/avoided loss/i)).not.toBeInTheDocument();
  });

  it("handles unrecorded actual investment state with explicit communication, never zero-cost cybersecurity", () => {
    const fixture = makeFixture({
      has_actual_investments: false,
      has_matching_actual_investments: false,
      investment_summary: {
        annualised_actual_opex: 0,
        annualised_actual_capex: 0,
        annualised_actual_investment: 0,
        actual_investments_count: 0,
        reference_investments_count: 0,
        annualised_reference_cost_by_currency: {},
        non_matching_annualised_actual_spend: {},
      },
      programme_value: {
        modelled_net_programme_value: null,
        cost_effectiveness: null,
        cost_effectiveness_ratio: null,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getByText("Not recorded")).toBeInTheDocument();
    expect(screen.getAllByText("Requires recorded investment").length).toBe(2);
    expect(screen.getByText(/No matching actual security investment expenditure/i)).toBeInTheDocument();
  });

  it("handles foreign-only actual spend by isolating currencies without unverified conversion", () => {
    const fixture = makeFixture({
      has_actual_investments: true,
      has_matching_actual_investments: false,
      investment_summary: {
        annualised_actual_opex: 0,
        annualised_actual_capex: 0,
        annualised_actual_investment: 0,
        actual_investments_count: 1,
        reference_investments_count: 0,
        annualised_reference_cost_by_currency: {},
        non_matching_annualised_actual_spend: { USD: 45000 },
      },
      programme_value: {
        modelled_net_programme_value: null,
        cost_effectiveness: null,
        cost_effectiveness_ratio: null,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getByText("Foreign Spend Isolated")).toBeInTheDocument();
    expect(screen.getByText(/Additional actual spend recorded in other currencies/i)).toBeInTheDocument();
    expect(screen.getByText(/USD/)).toBeInTheDocument();
    // Denominator remains 0 for primary matching currency
    expect(screen.getByText("Not recorded")).toBeInTheDocument();
  });

  it("handles reference-only costs with badge and currency callout without combining into actual spend", () => {
    const fixture = makeFixture({
      has_actual_investments: false,
      has_matching_actual_investments: false,
      investment_summary: {
        annualised_actual_opex: 0,
        annualised_actual_capex: 0,
        annualised_actual_investment: 0,
        actual_investments_count: 0,
        reference_investments_count: 1,
        annualised_reference_cost_by_currency: { NGN: 25000000 },
        non_matching_annualised_actual_spend: {},
      },
      programme_value: {
        modelled_net_programme_value: null,
        cost_effectiveness: null,
        cost_effectiveness_ratio: null,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getByText("Estimated via Reference Costs")).toBeInTheDocument();
    expect(screen.getByText("Reference Benchmark Costs")).toBeInTheDocument();
    expect(screen.getByText(/Reference costs are excluded from actual investment calculations/i)).toBeInTheDocument();
  });

  it("preserves negative Modelled Net Programme Value without clamping", () => {
    const fixture = makeFixture({
      risk_reduction: {
        estimated_financial_risk_reduction: 10_000_000,
        estimated_financial_risk_reduction_eal_mean: 10_000_000,
        delta_p95: 20_000_000,
        delta_p99: 30_000_000,
      },
      investment_summary: {
        annualised_actual_opex: 30_000_000,
        annualised_actual_capex: 0,
        annualised_actual_investment: 30_000_000,
        actual_investments_count: 1,
        reference_investments_count: 0,
        annualised_reference_cost_by_currency: {},
        non_matching_annualised_actual_spend: {},
      },
      programme_value: {
        modelled_net_programme_value: -20_000_000,
        cost_effectiveness: 0.33,
        cost_effectiveness_ratio: 0.33,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getByText("Investment exceeds reduction")).toBeInTheDocument();
    expect(screen.getAllByText("0.33x").length).toBe(2);
  });

  it("preserves negative Estimated Financial Risk Reduction (unfavourable risk outcome)", () => {
    const fixture = makeFixture({
      baseline_exposure: {
        eal_mean: 40_000_000,
        eal_median: 35_000_000,
        p95: 100_000_000,
        p99: 150_000_000,
      },
      residual_exposure: {
        eal_mean: 60_000_000,
        eal_median: 55_000_000,
        p95: 140_000_000,
        p99: 200_000_000,
      },
      risk_reduction: {
        estimated_financial_risk_reduction: -20_000_000,
        estimated_financial_risk_reduction_eal_mean: -20_000_000,
        delta_p95: -40_000_000,
        delta_p99: -50_000_000,
      },
      programme_value: {
        modelled_net_programme_value: -40_000_000,
        cost_effectiveness: -1.0,
        cost_effectiveness_ratio: -1.0,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getAllByText("-1.00x").length).toBe(2);
  });

  it("renders simulation-required notice when has_simulation is false", () => {
    const fixture = makeFixture({
      has_simulation: false,
      baseline_exposure: null,
      residual_exposure: null,
      risk_reduction: null,
      programme_value: {
        modelled_net_programme_value: null,
        cost_effectiveness: null,
        cost_effectiveness_ratio: null,
        qualifier: "All figures are gross of insurance and before insurance recovery.",
      },
    });
    renderDashboard(fixture);

    expect(screen.getByTestId("programme-value-no-simulation")).toBeInTheDocument();
    expect(screen.getByText("Simulation required")).toBeInTheDocument();
  });
});
