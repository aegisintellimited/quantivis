import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { InvestmentAnalysisOut } from "../../api/investmentAnalysis";
import { BudgetHeadroomBar } from "./BudgetHeadroomBar";

function makeFixture(overrides: Partial<InvestmentAnalysisOut> = {}): InvestmentAnalysisOut {
  return {
    assessment_id: "test-assessment-id",
    knowledge_base_version_id: "test-kb-id",
    reporting_currency: "NGN",
    mode: "DECISION_STRICT",
    decision_ready: true,
    is_cached: false,
    delta_eal: 30000000.0,
    delta_p95: 50000000.0,
    delta_p99: 80000000.0,
    risk_evaluation: {
      assessment_id: "test-assessment-id",
      knowledge_base_version_id: "test-kb-id",
      reporting_currency: "NGN",
      trials: 10000,
      seed: 42,
      correlated: true,
      is_cached: false,
      current_residual: { eal_mean: 100000000, eal_median: 90000000, p95: 200000000, p99: 300000000 },
      prospective_future: { eal_mean: 70000000, eal_median: 65000000, p95: 150000000, p99: 220000000 },
      delta_eal: 30000000.0,
      delta_p95: 50000000.0,
      delta_p99: 80000000.0,
      scenarios: [],
      proposed_controls_evaluated: [{ control_code: "pam", proposed_maturity_level: "advanced" }],
    },
    prospective_annualised_cost: "20000000.00",
    cost_evaluation: {
      assessment_id: "test-assessment-id",
      knowledge_base_version_id: "test-kb-id",
      reporting_currency: "NGN",
      evaluation_mode: "DECISION_STRICT",
      is_decision_ready: true,
      total_annualised_cost: "20000000.00",
      total_annualised_capex: "15000000.00",
      total_annualised_opex: "5000000.00",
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
      modelled_net_benefit: "10000000.00",
      cost_effectiveness: "1.50",
      breakeven_expenditure: "30000000.00",
      status_reason: null,
    },
    modelled_net_benefit: "10000000.00",
    cost_effectiveness: "1.50",
    breakeven_expenditure: "30000000.00",
    budget_headroom: {
      annual_cyber_budget: "100000000.00",
      committed_actual_annualised_spend: "30000000.00",
      remaining_budget_headroom: "70000000.00",
      prospective_budget_surplus_deficit: "50000000.00",
      actual_investments_count: 2,
      reference_investments_count: 0,
      non_matching_annualised_actual_spend: {},
    },
    remaining_budget_headroom: "70000000.00",
    prospective_budget_surplus_deficit: "50000000.00",
    status_reason: null,
    missing_cost_controls: [],
    ...overrides,
  };
}

describe("QUAN-65 Slice 65.3: BudgetHeadroomBar", () => {
  it("renders budget, committed spend, headroom and surplus accurately", () => {
    const data = makeFixture();
    render(<BudgetHeadroomBar data={data} />);

    expect(screen.getByTestId("value-annual-budget")).toHaveTextContent("100,000,000");
    expect(screen.getByTestId("value-committed-spend")).toHaveTextContent("30,000,000");
    expect(screen.getByTestId("value-remaining-headroom")).toHaveTextContent("70,000,000");
    expect(screen.getByTestId("value-surplus-deficit")).toHaveTextContent("50,000,000");
    expect(screen.getByTestId("headroom-progress-bar")).toBeInTheDocument();
    expect(screen.queryByTestId("deficit-warning")).not.toBeInTheDocument();
  });

  it("renders prospective deficit without clamping negative values", () => {
    const data = makeFixture({
      prospective_annualised_cost: "85000000.00",
      budget_headroom: {
        annual_cyber_budget: "100000000.00",
        committed_actual_annualised_spend: "30000000.00",
        remaining_budget_headroom: "70000000.00",
        prospective_budget_surplus_deficit: "-15000000.00",
        actual_investments_count: 2,
        reference_investments_count: 0,
        non_matching_annualised_actual_spend: {},
      },
      prospective_budget_surplus_deficit: "-15000000.00",
    });

    render(<BudgetHeadroomBar data={data} />);

    const surplusEl = screen.getByTestId("value-surplus-deficit");
    expect(surplusEl).toHaveTextContent("-");
    expect(surplusEl).toHaveTextContent("15,000,000");
    expect(surplusEl).toHaveClass("text-rose-400");

    expect(screen.getByTestId("deficit-warning")).toBeInTheDocument();
    expect(screen.getByText(/exceeds available budget headroom by/i)).toBeInTheDocument();
  });

  it("handles null annual_cyber_budget gracefully", () => {
    const data = makeFixture({
      budget_headroom: {
        annual_cyber_budget: null,
        committed_actual_annualised_spend: "25000000.00",
        remaining_budget_headroom: null,
        prospective_budget_surplus_deficit: null,
        actual_investments_count: 1,
        reference_investments_count: 0,
        non_matching_annualised_actual_spend: {},
      },
      remaining_budget_headroom: null,
      prospective_budget_surplus_deficit: null,
    });

    render(<BudgetHeadroomBar data={data} />);

    expect(screen.getByTestId("null-budget-notice")).toBeInTheDocument();
    expect(screen.getByText(/Annual Cyber Budget is not configured/i)).toBeInTheDocument();
    expect(screen.getByText(/25,000,000/)).toBeInTheDocument();
  });

  it("isolates foreign currency spend and displays mandatory copy (Rule 11)", () => {
    const data = makeFixture({
      budget_headroom: {
        annual_cyber_budget: "100000000.00",
        committed_actual_annualised_spend: "0.00",
        remaining_budget_headroom: "100000000.00",
        prospective_budget_surplus_deficit: "100000000.00",
        actual_investments_count: 1,
        reference_investments_count: 0,
        non_matching_annualised_actual_spend: { USD: "15000.00" },
      },
      cost_evaluation: {
        assessment_id: "test-assessment-id",
        knowledge_base_version_id: "test-kb-id",
        reporting_currency: "NGN",
        evaluation_mode: "DECISION_STRICT",
        is_decision_ready: true,
        total_annualised_cost: "0.00",
        total_annualised_capex: "0.00",
        total_annualised_opex: "0.00",
        controls_evaluated_count: 1,
        controls_with_cost_count: 1,
        items: [],
        control_summaries: [],
        missing_cost_controls: [],
        isolated_foreign_costs: { EUR: "10000.00" },
        isolated_foreign_capex: { EUR: "10000.00" },
        isolated_foreign_opex: {},
      },
    });

    render(<BudgetHeadroomBar data={data} />);

    const foreignCallout = screen.getByTestId("foreign-currency-isolation");
    expect(foreignCallout).toBeInTheDocument();
    expect(foreignCallout).toHaveTextContent(
      "Foreign spend excluded from NGN totals. FX conversion is not applied."
    );
    expect(foreignCallout).toHaveTextContent("USD");
    expect(foreignCallout).toHaveTextContent("EUR");
  });

  it("displays Cost Data Required when candidate costs are incomplete", () => {
    const data = makeFixture({
      decision_ready: false,
      prospective_budget_surplus_deficit: null,
      budget_headroom: {
        annual_cyber_budget: "100000000.00",
        committed_actual_annualised_spend: "30000000.00",
        remaining_budget_headroom: "70000000.00",
        prospective_budget_surplus_deficit: null,
        actual_investments_count: 1,
        reference_investments_count: 0,
        non_matching_annualised_actual_spend: {},
      },
    });

    render(<BudgetHeadroomBar data={data} />);

    expect(screen.getByTestId("value-surplus-deficit")).toHaveTextContent("Cost Data Required");
  });
});
