import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { InvestmentAnalysisOut } from "../../api/investmentAnalysis";
import { DecisionSynthesisCards } from "./DecisionSynthesisCards";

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
    prospective_annualised_cost: "10000000.00",
    cost_evaluation: {
      assessment_id: "test-assessment-id",
      knowledge_base_version_id: "test-kb-id",
      reporting_currency: "NGN",
      evaluation_mode: "DECISION_STRICT",
      is_decision_ready: true,
      total_annualised_cost: "10000000.00",
      total_annualised_capex: "8000000.00",
      total_annualised_opex: "2000000.00",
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
      modelled_net_benefit: "20000000.00",
      cost_effectiveness: "3.00",
      breakeven_expenditure: "30000000.00",
      status_reason: null,
    },
    modelled_net_benefit: "20000000.00",
    cost_effectiveness: "3.00",
    breakeven_expenditure: "30000000.00",
    budget_headroom: {
      annual_cyber_budget: "100000000.00",
      committed_actual_annualised_spend: "40000000.00",
      remaining_budget_headroom: "60000000.00",
      prospective_budget_surplus_deficit: "50000000.00",
      actual_investments_count: 1,
      reference_investments_count: 0,
      non_matching_annualised_actual_spend: {},
    },
    remaining_budget_headroom: "60000000.00",
    prospective_budget_surplus_deficit: "50000000.00",
    status_reason: null,
    missing_cost_controls: [],
    ...overrides,
  };
}

describe("QUAN-65 Slice 65.2: DecisionSynthesisCards", () => {
  it("renders decision ready metrics accurately", () => {
    const data = makeFixture();
    render(<DecisionSynthesisCards data={data} />);

    expect(screen.getByTestId("decision-readiness-badge")).toHaveTextContent("Decision Ready");
    expect(screen.getByTestId("value-delta-eal")).toHaveTextContent("30,000,000");
    expect(screen.getByTestId("value-prospective-cost")).toHaveTextContent("10,000,000");
    expect(screen.getByTestId("value-net-benefit")).toHaveTextContent("20,000,000");
    expect(screen.getByTestId("value-cost-effectiveness")).toHaveTextContent("3.00x");
    expect(screen.getByTestId("value-breakeven")).toHaveTextContent("30,000,000");
  });

  it("renders incomplete cost state without fabricating numbers", () => {
    const data = makeFixture({
      decision_ready: false,
      modelled_net_benefit: null,
      cost_effectiveness: null,
      prospective_annualised_cost: "0.00",
      decision_synthesis: {
        decision_ready: false,
        modelled_net_benefit: null,
        cost_effectiveness: null,
        breakeven_expenditure: null,
        status_reason: "Cost data required",
      },
    });

    render(<DecisionSynthesisCards data={data} />);

    expect(screen.getByTestId("decision-readiness-badge")).toHaveTextContent("Decision Incomplete — Cost Data Required");
    expect(screen.getByTestId("value-net-benefit")).toHaveTextContent("Cost Data Required");
    expect(screen.getByTestId("value-cost-effectiveness")).toHaveTextContent("Cost Data Required");
    // ΔEAL is still available and rendered
    expect(screen.getByTestId("value-delta-eal")).toHaveTextContent("30,000,000");
  });

  it("renders negative Net Benefit and negative ΔEAL without clamping", () => {
    const data = makeFixture({
      delta_eal: -5000000.0,
      modelled_net_benefit: "-15000000.00",
      cost_effectiveness: "-0.50",
      decision_synthesis: {
        decision_ready: true,
        modelled_net_benefit: "-15000000.00",
        cost_effectiveness: "-0.50",
        breakeven_expenditure: "-5000000.00",
        status_reason: null,
      },
    });

    render(<DecisionSynthesisCards data={data} />);

    // Negative delta EAL
    const deltaEl = screen.getByTestId("value-delta-eal");
    expect(deltaEl).toHaveTextContent("-");
    expect(deltaEl).toHaveTextContent("5,000,000");
    expect(deltaEl).toHaveClass("text-rose-400");

    // Negative Net Benefit
    const netBenefitEl = screen.getByTestId("value-net-benefit");
    expect(netBenefitEl).toHaveTextContent("-");
    expect(netBenefitEl).toHaveTextContent("15,000,000");
    expect(netBenefitEl).toHaveClass("text-rose-400");
  });

  it("handles zero prospective cost without dividing by zero", () => {
    const data = makeFixture({
      prospective_annualised_cost: "0.00",
      cost_effectiveness: null,
      decision_synthesis: {
        decision_ready: true,
        modelled_net_benefit: "30000000.00",
        cost_effectiveness: null,
        breakeven_expenditure: "30000000.00",
        status_reason: null,
      },
    });

    render(<DecisionSynthesisCards data={data} />);
    expect(screen.getByTestId("value-cost-effectiveness")).toHaveTextContent("—");
  });

  it("enforces exact financial terminology and ADR-010 qualifiers", () => {
    const data = makeFixture();
    const { container } = render(<DecisionSynthesisCards data={data} />);

    // Mandatory terms (Rule 8)
    expect(screen.getAllByText(/Estimated Financial Risk Reduction/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Modelled Net Benefit/i)).toBeInTheDocument();
    expect(screen.getByText(/Cost Effectiveness/i)).toBeInTheDocument();
    expect(screen.getByText(/Maximum Justifiable Expenditure/i)).toBeInTheDocument();

    // Qualifier: (before insurance recovery)
    const qualifiers = screen.getAllByText(/\(before insurance recovery\)/i);
    expect(qualifiers.length).toBeGreaterThanOrEqual(2);

    // Banned terms must NOT appear in rendered text
    const textContent = container.textContent || "";
    expect(textContent).not.toMatch(/money saved/i);
    expect(textContent).not.toMatch(/cash savings/i);
    expect(textContent).not.toMatch(/avoided losses/i);
    expect(textContent).not.toMatch(/guaranteed return/i);
    expect(textContent).not.toMatch(/Modelled Net Programme Value/i); // Reserved for retrospective
  });
});
