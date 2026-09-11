import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { InvestmentAnalysisOut } from "../../api/investmentAnalysis";
import { ComparativeRiskPillars } from "./ComparativeRiskPillars";

function makeFixture(overrides: Partial<InvestmentAnalysisOut> = {}): InvestmentAnalysisOut {
  return {
    assessment_id: "test-assessment-id",
    knowledge_base_version_id: "test-kb-id",
    reporting_currency: "NGN",
    mode: "DECISION_STRICT",
    decision_ready: true,
    is_cached: false,
    delta_eal: 25000000.0,
    delta_p95: 40000000.0,
    delta_p99: 60000000.0,
    risk_evaluation: {
      assessment_id: "test-assessment-id",
      knowledge_base_version_id: "test-kb-id",
      reporting_currency: "NGN",
      trials: 10000,
      seed: 42,
      correlated: true,
      is_cached: false,
      current_residual: { eal_mean: 80000000, eal_median: 75000000, p95: 180000000, p99: 250000000 },
      prospective_future: { eal_mean: 55000000, eal_median: 50000000, p95: 140000000, p99: 190000000 },
      delta_eal: 25000000.0,
      delta_p95: 40000000.0,
      delta_p99: 60000000.0,
      scenarios: [
        {
          scenario_code: "ransomware",
          scenario_name: "Ransomware Extortion",
          current_mean: 45000000.0,
          prospective_mean: 30000000.0,
          delta_mean: 15000000.0,
        },
      ],
      proposed_controls_evaluated: [{ control_code: "pam", proposed_maturity_level: "advanced" }],
    },
    prospective_annualised_cost: "10000000.00",
    cost_evaluation: {
      assessment_id: "test-assessment-id",
      knowledge_base_version_id: "test-kb-id",
      reporting_currency: "NGN",
      evaluation_mode: "DECISION_STRICT",
      is_decision_ready: true,
      total_annualised_cost: "10000000.00",
      total_annualised_capex: "10000000.00",
      total_annualised_opex: "0.00",
      controls_evaluated_count: 1,
      controls_with_cost_count: 1,
      items: [],
      control_summaries: [],
      missing_cost_controls: [],
      isolated_foreign_costs: {},
      isolated_foreign_capex: {},
      isolated_foreign_opex: {},
    },
    decision_synthesis: {
      decision_ready: true,
      modelled_net_benefit: "15000000.00",
      cost_effectiveness: "2.50",
      breakeven_expenditure: "25000000.00",
      status_reason: null,
    },
    modelled_net_benefit: "15000000.00",
    cost_effectiveness: "2.50",
    breakeven_expenditure: "25000000.00",
    budget_headroom: {
      annual_cyber_budget: "100000000.00",
      committed_actual_annualised_spend: "20000000.00",
      remaining_budget_headroom: "80000000.00",
      prospective_budget_surplus_deficit: "70000000.00",
      actual_investments_count: 1,
      reference_investments_count: 0,
      non_matching_annualised_actual_spend: {},
    },
    remaining_budget_headroom: "80000000.00",
    prospective_budget_surplus_deficit: "70000000.00",
    status_reason: null,
    missing_cost_controls: [],
    ...overrides,
  };
}

describe("QUAN-65 Slice 65.2: ComparativeRiskPillars", () => {
  it("renders current and projected risk metrics alongside deltas", () => {
    const data = makeFixture();
    render(<ComparativeRiskPillars data={data} />);

    expect(screen.getByTestId("pillar-current-residual")).toBeInTheDocument();
    expect(screen.getByTestId("pillar-risk-reduction")).toBeInTheDocument();
    expect(screen.getByTestId("pillar-projected-future")).toBeInTheDocument();

    expect(screen.getByTestId("comparative-delta-eal")).toHaveTextContent("25,000,000");
  });

  it("renders the exact portfolio non-additivity callout when multiple controls evaluated", () => {
    const multiControlData = makeFixture();
    multiControlData.risk_evaluation.proposed_controls_evaluated = [
      { control_code: "pam", proposed_maturity_level: "advanced" },
      { control_code: "mfa", proposed_maturity_level: "intermediate" },
    ];

    render(<ComparativeRiskPillars data={multiControlData} />);

    const callout = screen.getByTestId("portfolio-non-additivity-callout");
    expect(callout).toBeInTheDocument();
    expect(callout).toHaveTextContent(
      "This package is evaluated as one combined future security state and one Monte Carlo simulation. Individual control benefits are not summed."
    );
  });

  it("does NOT display portfolio non-additivity callout for single control", () => {
    const singleControlData = makeFixture();
    render(<ComparativeRiskPillars data={singleControlData} />);

    expect(screen.queryByTestId("portfolio-non-additivity-callout")).not.toBeInTheDocument();
  });

  it("preserves negative delta EAL visually with rose styling", () => {
    const data = makeFixture({
      delta_eal: -10000000.0,
      delta_p95: -15000000.0,
      delta_p99: -20000000.0,
    });

    render(<ComparativeRiskPillars data={data} />);

    const deltaEl = screen.getByTestId("comparative-delta-eal");
    expect(deltaEl).toHaveTextContent("-");
    expect(deltaEl).toHaveTextContent("10,000,000");
    expect(deltaEl).toHaveClass("text-rose-400");
  });

  it("renders scenario breakdown table with deltas", () => {
    const data = makeFixture();
    render(<ComparativeRiskPillars data={data} />);

    const scenariosTable = screen.getByTestId("scenarios-breakdown");
    expect(scenariosTable).toBeInTheDocument();
    expect(screen.getByText("Ransomware Extortion")).toBeInTheDocument();
    expect(screen.getByText("(ransomware)")).toBeInTheDocument();
  });

  it("includes (before insurance recovery) qualifiers across all pillars", () => {
    const data = makeFixture();
    render(<ComparativeRiskPillars data={data} />);

    const qualifiers = screen.getAllByText(/\(before insurance recovery\)/i);
    expect(qualifiers.length).toBeGreaterThanOrEqual(3);
  });
});
