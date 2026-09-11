import { describe, expect, it, vi } from "vitest";
import { apiClient } from "./client";
import {
  evaluateInvestmentAnalysis,
  formatCurrency,
  formatNaira,
  formatRatio,
  InvestmentAnalysisIn,
  InvestmentAnalysisOut,
  parseDecimal,
} from "./investmentAnalysis";

describe("QUAN-65 Slice 65.1: Decimal parsing & formatting utilities", () => {
  describe("parseDecimal", () => {
    it("parses valid numeric strings", () => {
      expect(parseDecimal("1000")).toBe(1000);
      expect(parseDecimal("12345.67")).toBe(12345.67);
      expect(parseDecimal("0")).toBe(0);
      expect(parseDecimal("0.00")).toBe(0);
    });

    it("preserves negative values without clamping", () => {
      expect(parseDecimal("-5000")).toBe(-5000);
      expect(parseDecimal("-15000000.75")).toBe(-15000000.75);
    });

    it("preserves raw JavaScript numbers", () => {
      expect(parseDecimal(42)).toBe(42);
      expect(parseDecimal(-99.5)).toBe(-99.5);
      expect(parseDecimal(0)).toBe(0);
    });

    it("returns null for null, undefined, empty strings, or non-finite values", () => {
      expect(parseDecimal(null)).toBeNull();
      expect(parseDecimal(undefined)).toBeNull();
      expect(parseDecimal("")).toBeNull();
      expect(parseDecimal("invalid-number")).toBeNull();
      expect(parseDecimal(NaN)).toBeNull();
      expect(parseDecimal(Infinity)).toBeNull();
      expect(parseDecimal(-Infinity)).toBeNull();
    });
  });

  describe("formatNaira", () => {
    it("formats positive numbers as NGN", () => {
      const formatted = formatNaira(15000000);
      expect(formatted).toContain("15,000,000");
      expect(formatted).toContain("₦");
    });

    it("formats string decimals safely", () => {
      const formatted = formatNaira("25000000");
      expect(formatted).toContain("25,000,000");
      expect(formatted).toContain("₦");
    });

    it("preserves negative numbers with minus sign and never clamps", () => {
      const formatted = formatNaira(-12500000);
      expect(formatted).toContain("-");
      expect(formatted).toContain("12,500,000");
    });

    it("formats zero as ₦0", () => {
      const formatted = formatNaira(0);
      expect(formatted).toContain("0");
      expect(formatted).toContain("₦");
    });

    it("returns dash for null or undefined", () => {
      expect(formatNaira(null)).toBe("—");
      expect(formatNaira(undefined)).toBe("—");
      expect(formatNaira("")).toBe("—");
    });

    it("supports showCents option", () => {
      const formatted = formatNaira("1500.50", { showCents: true });
      expect(formatted).toContain("1,500.50");
    });
  });

  describe("formatCurrency", () => {
    it("uses formatNaira for NGN currency", () => {
      expect(formatCurrency(10000, "NGN")).toBe(formatNaira(10000));
    });

    it("formats foreign currency e.g. USD", () => {
      const formatted = formatCurrency(50000, "USD");
      expect(formatted).toContain("50,000");
      expect(formatted).toMatch(/\$|USD/);
    });

    it("handles null or undefined safely", () => {
      expect(formatCurrency(null, "USD")).toBe("—");
      expect(formatCurrency(undefined, "EUR")).toBe("—");
    });
  });

  describe("formatRatio", () => {
    it("formats positive multiplier ratios", () => {
      expect(formatRatio(2.5)).toBe("2.50x");
      expect(formatRatio("3.14159")).toBe("3.14x");
      expect(formatRatio("1.0", 1)).toBe("1.0x");
    });

    it("preserves negative ratios without clamping", () => {
      expect(formatRatio(-1.5)).toBe("-1.50x");
      expect(formatRatio("-0.75")).toBe("-0.75x");
    });

    it("returns dash for null or invalid values", () => {
      expect(formatRatio(null)).toBe("—");
      expect(formatRatio(undefined)).toBe("—");
      expect(formatRatio("invalid")).toBe("—");
    });
  });
});

describe("QUAN-65 Slice 65.1: API Client & Contract Deserialization", () => {
  it("calls POST /api/assessments/:id/investment-analysis with correct payload", async () => {
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: {
        assessment_id: "a3bb1111-2222-3333-4444-555566667777",
        knowledge_base_version_id: "b4cc1111-2222-3333-4444-555566667777",
        reporting_currency: "NGN",
        mode: "DECISION_STRICT",
        decision_ready: true,
        is_cached: false,
        delta_eal: 35000000.0,
        delta_p95: 50000000.0,
        delta_p99: 75000000.0,
        risk_evaluation: {
          assessment_id: "a3bb1111-2222-3333-4444-555566667777",
          knowledge_base_version_id: "b4cc1111-2222-3333-4444-555566667777",
          reporting_currency: "NGN",
          trials: 10000,
          seed: 42,
          correlated: true,
          is_cached: false,
          current_residual: {
            eal_mean: 100000000.0,
            eal_median: 95000000.0,
            p95: 250000000.0,
            p99: 400000000.0,
          },
          prospective_future: {
            eal_mean: 65000000.0,
            eal_median: 60000000.0,
            p95: 200000000.0,
            p99: 325000000.0,
          },
          delta_eal: 35000000.0,
          delta_p95: 50000000.0,
          delta_p99: 75000000.0,
          scenarios: [
            {
              scenario_code: "ransomware",
              scenario_name: "Ransomware Extortion",
              current_mean: 60000000.0,
              prospective_mean: 40000000.0,
              delta_mean: 20000000.0,
            },
          ],
          proposed_controls_evaluated: [
            { control_code: "pam", proposed_maturity_level: "advanced" },
          ],
        },
        prospective_annualised_cost: "10000000.00",
        cost_evaluation: {
          assessment_id: "a3bb1111-2222-3333-4444-555566667777",
          knowledge_base_version_id: "b4cc1111-2222-3333-4444-555566667777",
          reporting_currency: "NGN",
          evaluation_mode: "DECISION_STRICT",
          is_decision_ready: true,
          total_annualised_cost: "10000000.00",
          total_annualised_capex: "10000000.00",
          total_annualised_opex: "0.00",
          controls_evaluated_count: 1,
          controls_with_cost_count: 1,
          items: [
            {
              control_code: "pam",
              control_name: "Privileged Access Management",
              cost_type: "CAPEX",
              amount: "10000000.00",
              annualised_cost: "10000000.00",
              currency: "NGN",
              amortisation_years: 1,
              period_start: null,
              period_end: null,
              provenance: {
                source_type: "CUSTOMER_OVERRIDE",
                source_reference: "Vendor Quote #101",
                override_reason: "Initial Quote",
                is_override: true,
                original_benchmark: null,
                knowledge_base_version_id: null,
              },
            },
          ],
          control_summaries: [
            {
              control_code: "pam",
              control_name: "Privileged Access Management",
              capex_item: null,
              opex_item: null,
              total_annualised_cost: "10000000.00",
              currency: "NGN",
              is_complete: true,
            },
          ],
          missing_cost_controls: [],
          isolated_foreign_costs: {},
          isolated_foreign_capex: {},
          isolated_foreign_opex: {},
        },
        decision_synthesis: {
          decision_ready: true,
          modelled_net_benefit: "25000000.00",
          cost_effectiveness: "3.50",
          breakeven_expenditure: "35000000.00",
          status_reason: null,
        },
        modelled_net_benefit: "25000000.00",
        cost_effectiveness: "3.50",
        breakeven_expenditure: "35000000.00",
        budget_headroom: {
          annual_cyber_budget: "100000000.00",
          committed_actual_annualised_spend: "30000000.00",
          remaining_budget_headroom: "70000000.00",
          prospective_budget_surplus_deficit: "60000000.00",
          actual_investments_count: 2,
          reference_investments_count: 0,
          non_matching_annualised_actual_spend: {},
        },
        remaining_budget_headroom: "70000000.00",
        prospective_budget_surplus_deficit: "60000000.00",
        status_reason: null,
        missing_cost_controls: [],
      } as InvestmentAnalysisOut,
    });

    const requestPayload: InvestmentAnalysisIn = {
      proposed_controls: [
        {
          control_code: "pam",
          proposed_maturity_level: "advanced",
          include_capex: true,
          capex_amount: 10000000,
          amortisation_years: 1,
          source_type: "CUSTOMER_OVERRIDE",
          source_reference: "Vendor Quote #101",
          override_reason: "Initial Quote",
        },
      ],
      mode: "DECISION_STRICT",
      trials: 10000,
      seed: 42,
    };

    const result = await evaluateInvestmentAnalysis("a3bb1111-2222-3333-4444-555566667777", requestPayload);

    expect(postSpy).toHaveBeenCalledWith(
      "/api/assessments/a3bb1111-2222-3333-4444-555566667777/investment-analysis",
      requestPayload
    );

    expect(result.decision_ready).toBe(true);
    expect(result.delta_eal).toBe(35000000.0);
    expect(parseDecimal(result.modelled_net_benefit)).toBe(25000000.0);
    expect(parseDecimal(result.cost_effectiveness)).toBe(3.5);
    expect(parseDecimal(result.budget_headroom.remaining_budget_headroom)).toBe(70000000.0);
    expect(parseDecimal(result.budget_headroom.prospective_budget_surplus_deficit)).toBe(60000000.0);
  });

  it("handles diagnostic mode response with incomplete costs", async () => {
    vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: {
        assessment_id: "diag-id",
        knowledge_base_version_id: "kb-id",
        reporting_currency: "NGN",
        mode: "DIAGNOSTIC",
        decision_ready: false,
        is_cached: false,
        delta_eal: 12000000.0,
        delta_p95: 15000000.0,
        delta_p99: 20000000.0,
        risk_evaluation: {
          assessment_id: "diag-id",
          knowledge_base_version_id: "kb-id",
          reporting_currency: "NGN",
          trials: 1000,
          seed: 42,
          correlated: true,
          is_cached: false,
          current_residual: { eal_mean: 50000000, eal_median: 48000000, p95: 90000000, p99: 120000000 },
          prospective_future: { eal_mean: 38000000, eal_median: 36000000, p95: 75000000, p99: 100000000 },
          delta_eal: 12000000.0,
          delta_p95: 15000000.0,
          delta_p99: 20000000.0,
          scenarios: [],
          proposed_controls_evaluated: [{ control_code: "edr", proposed_maturity_level: "advanced" }],
        },
        prospective_annualised_cost: "0.00",
        cost_evaluation: {
          assessment_id: "diag-id",
          knowledge_base_version_id: "kb-id",
          reporting_currency: "NGN",
          evaluation_mode: "DIAGNOSTIC",
          is_decision_ready: false,
          total_annualised_cost: "0.00",
          total_annualised_capex: "0.00",
          total_annualised_opex: "0.00",
          controls_evaluated_count: 1,
          controls_with_cost_count: 0,
          items: [],
          control_summaries: [],
          missing_cost_controls: [
            {
              control_code: "edr",
              control_name: "Endpoint Detection and Response",
              missing_capex: true,
              missing_opex: true,
              diagnostic_reason: "No candidate cost or KB benchmark available",
            },
          ],
          isolated_foreign_costs: {},
          isolated_foreign_capex: {},
          isolated_foreign_opex: {},
        },
        decision_synthesis: {
          decision_ready: false,
          modelled_net_benefit: null,
          cost_effectiveness: null,
          breakeven_expenditure: null,
          status_reason: "Cost data incomplete",
        },
        modelled_net_benefit: null,
        cost_effectiveness: null,
        breakeven_expenditure: null,
        budget_headroom: {
          annual_cyber_budget: "50000000.00",
          committed_actual_annualised_spend: "10000000.00",
          remaining_budget_headroom: "40000000.00",
          prospective_budget_surplus_deficit: null,
          actual_investments_count: 1,
          reference_investments_count: 0,
          non_matching_annualised_actual_spend: {},
        },
        remaining_budget_headroom: "40000000.00",
        prospective_budget_surplus_deficit: null,
        status_reason: "Cost data incomplete",
        missing_cost_controls: [
          {
            control_code: "edr",
            control_name: "Endpoint Detection and Response",
            missing_capex: true,
            missing_opex: true,
            diagnostic_reason: "No candidate cost or KB benchmark available",
          },
        ],
      } as InvestmentAnalysisOut,
    });

    const result = await evaluateInvestmentAnalysis("diag-id", {
      proposed_controls: [{ control_code: "edr", proposed_maturity_level: "advanced" }],
      mode: "DIAGNOSTIC",
    });

    expect(result.decision_ready).toBe(false);
    expect(result.modelled_net_benefit).toBeNull();
    expect(result.cost_effectiveness).toBeNull();
    expect(result.missing_cost_controls).toHaveLength(1);
    expect(result.missing_cost_controls[0].control_code).toBe("edr");
  });
});
