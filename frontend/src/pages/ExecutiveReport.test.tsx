import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as assessmentsApi from "../api/assessments";
import { apiClient } from "../api/client";
import * as exportApi from "../api/export";
import type { ExecutiveExportOut } from "../api/export";
import { formatCurrency, formatRatio } from "../api/investmentAnalysis";
import type { InvestmentAnalysisOut } from "../api/investmentAnalysis";
import { ExecutiveReportPage } from "./ExecutiveReport";

vi.mock("../api/export", async () => {
  const actual = await vi.importActual<typeof import("../api/export")>("../api/export");
  return {
    ...actual,
    fetchExecutiveExport: vi.fn(),
  };
});

vi.mock("../api/assessments", async () => {
  const actual = await vi.importActual<typeof import("../api/assessments")>("../api/assessments");
  return {
    ...actual,
    fetchAssessment: vi.fn(),
    fetchAssessmentDetail: vi.fn(),
  };
});

const mockExportData: ExecutiveExportOut = {
  export_version: "1.0",
  exported_at: "2026-09-16T12:00:00Z",
  assessment: {
    id: "asm-board-1",
    organisation_id: "org-bank-1",
    knowledge_base_version_id: "kb-01",
    status: "approved",
    industry: "Banking & Financial Services",
    country: "Nigeria",
    annual_revenue: 50000000000,
    annual_cyber_budget: 850000000,
    employees: 4500,
    customer_count: 1200000,
    created_at: "2026-01-01T08:00:00Z",
    updated_at: "2026-01-15T10:00:00Z",
    reviewed_by_name: "Chief Information Security Officer",
    reviewed_at: "2026-01-15T10:00:00Z",
  },
  simulation: {
    id: "sim-run-99",
    assessment_id: "asm-board-1",
    status: "completed",
    trials: 10000,
    seed: 42,
    correlated: true,
    started_at: "2026-01-15T10:05:00Z",
    completed_at: "2026-01-15T10:06:00Z",
    exposure: {
      baseline_eal_mean: 1200000000,
      baseline_eal_median: 950000000,
      baseline_p95: 2500000000,
      baseline_p99: 3800000000,
      residual_eal_mean: 450000000,
      residual_eal_median: 380000000,
      residual_p95: 980000000,
      residual_p99: 1500000000,
    },
    risk_reduction: {
      realised_reduction_eal_mean: 750000000,
      realised_reduction_p95: 1520000000,
      realised_reduction_p99: 2300000000,
    },
  },
  programme_value: {
    reporting_currency: "NGN",
    exposure: {
      baseline_eal: 1200000000,
      residual_eal: 450000000,
    },
    risk_reduction: {
      estimated_financial_risk_reduction: 750000000,
      delta_p95: 1520000000,
      delta_p99: 2300000000,
    },
    investments: {
      actual_investments_count: 5,
      reference_investments_count: 0,
      annualised_actual_spend: 320000000,
      annualised_actual_opex: 200000000,
      annualised_actual_capex: 120000000,
      non_matching_annualised_actual_spend: {},
      annualised_reference_cost_by_currency: {},
    },
    programme_value: {
      modelled_net_programme_value: 430000000,
      cost_effectiveness: 2.34,
      cost_effectiveness_ratio: 2.34,
      qualifier: "pre_insurance_unhedged",
    },
    budget_headroom: {
      annual_cyber_budget: 850000000,
      remaining_budget_headroom: 530000000,
    },
  },
  scenarios: [
    {
      risk_model_code: "RM-01",
      risk_model_name: "Ransomware & Double Extortion",
      baseline_mean: 600000000,
      residual_mean: 180000000,
      realised_reduction_mean: 420000000,
      baseline_p95: 1200000000,
      residual_p95: 450000000,
      contribution_pct: 0.56,
    },
    {
      risk_model_code: "RM-02",
      risk_model_name: "Business Email Compromise (BEC)",
      baseline_mean: 350000000,
      residual_mean: 120000000,
      realised_reduction_mean: 230000000,
      baseline_p95: 750000000,
      residual_p95: 310000000,
      contribution_pct: 0.31,
    },
  ],
  investments: [],
  control_contribution: {
    reporting_currency: "NGN",
    programme_delta_eal: 750000000,
    sum_eligible_marginal_contributions: 680000000,
    sum_raw_marginal_contributions: 700000000,
    unallocated_programme_interaction_effect: 70000000,
    unallocated_programme_interaction_share: 0.0933,
    attribution_status: "ok",
    domains: [
      {
        name: "Endpoint Security",
        eligible_marginal_contribution: 380000000,
        relative_contribution_share: 0.5588,
        controls_count: 4,
      },
      {
        name: "Identity & Access Management",
        eligible_marginal_contribution: 300000000,
        relative_contribution_share: 0.4412,
        controls_count: 3,
      },
    ],
    controls: [],
  },
  provenance: {
    knowledge_base_version_id: "kb-01",
    kb_version: "2026.01-CBN-CYBER",
    engine_version: "quantivis-core 1.0.4",
    git_commit_sha: "a1b2c3d4e5f67890",
    contract_version: "ADR-022.v1",
    input_state_fingerprint: "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  },
};

const mockWhatIfData: InvestmentAnalysisOut = {
  assessment_id: "asm-board-1",
  knowledge_base_version_id: "kb-01",
  reporting_currency: "NGN",
  mode: "DECISION_STRICT",
  decision_ready: true,
  is_cached: false,
  delta_eal: 345000000,
  delta_p95: 580000000,
  delta_p99: 890000000,
  prospective_annualised_cost: 110000000,
  modelled_net_benefit: 235000000,
  cost_effectiveness: 3.14,
  breakeven_expenditure: 345000000,
  remaining_budget_headroom: 420000000,
  prospective_budget_surplus_deficit: 310000000,
  status_reason: null,
  missing_cost_controls: [],
  risk_evaluation: {
    assessment_id: "asm-board-1",
    knowledge_base_version_id: "kb-01",
    reporting_currency: "NGN",
    trials: 10000,
    seed: 42,
    correlated: true,
    is_cached: false,
    current_residual: {
      eal_mean: 450000000,
      eal_median: 380000000,
      p95: 980000000,
      p99: 1500000000,
    },
    prospective_future: {
      eal_mean: 105000000,
      eal_median: 95000000,
      p95: 400000000,
      p99: 610000000,
    },
    delta_eal: 345000000,
    delta_p95: 580000000,
    delta_p99: 890000000,
    scenarios: [],
    proposed_controls_evaluated: [
      { control_code: "ac-01", proposed_maturity_level: "high" },
      { control_code: "ir-02", proposed_maturity_level: "medium" },
    ],
  },
  cost_evaluation: {
    assessment_id: "asm-board-1",
    knowledge_base_version_id: "kb-01",
    reporting_currency: "NGN",
    evaluation_mode: "DECISION_STRICT",
    is_decision_ready: true,
    total_annualised_cost: 110000000,
    total_annualised_capex: 60000000,
    total_annualised_opex: 50000000,
    controls_evaluated_count: 2,
    controls_with_cost_count: 2,
    items: [],
    control_summaries: [],
    missing_cost_controls: [],
    isolated_foreign_costs: {},
    isolated_foreign_capex: {},
    isolated_foreign_opex: {},
  },
  decision_synthesis: {
    decision_ready: true,
    modelled_net_benefit: 235000000,
    cost_effectiveness: 3.14,
    breakeven_expenditure: 345000000,
    status_reason: null,
  },
  budget_headroom: {
    annual_cyber_budget: 850000000,
    committed_actual_annualised_spend: 320000000,
    remaining_budget_headroom: 420000000,
    prospective_budget_surplus_deficit: 310000000,
    actual_investments_count: 5,
    reference_investments_count: 0,
    non_matching_annualised_actual_spend: {},
  },
};

const mockDiagnosticWhatIfData: InvestmentAnalysisOut = {
  ...mockWhatIfData,
  decision_ready: false,
  modelled_net_benefit: null,
  cost_effectiveness: null,
  status_reason: "Missing benchmark data for candidate control AC-01.",
  missing_cost_controls: [
    {
      control_code: "AC-01",
      control_name: "Access Control",
      missing_capex: true,
      missing_opex: false,
      diagnostic_reason: "No CAPEX benchmark configured",
    },
  ],
  decision_synthesis: {
    decision_ready: false,
    modelled_net_benefit: null,
    cost_effectiveness: null,
    breakeven_expenditure: null,
    status_reason: "Missing benchmark data for candidate control AC-01.",
  },
};

function renderExecutiveReport(
  assessmentId: string = "asm-board-1",
  options?: {
    queryClient?: QueryClient;
    prospectiveAnalysis?: InvestmentAnalysisOut | null;
  }
) {
  const queryClient =
    options?.queryClient ??
    new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/executive-summary`]}>
        <Routes>
          <Route
            path="/assessments/:id/executive-summary"
            element={<ExecutiveReportPage prospectiveAnalysis={options?.prospectiveAnalysis} />}
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ExecutiveReportPage (QUAN-68.2 / QUAN-68.3 / QUAN-68.4)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the 4 core sections and authoritative executive value pillars", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1");

    // Section 1: Programme Value Bridge & Executive Summary
    await waitFor(() => {
      expect(screen.getByText("Executive Cybersecurity Programme Value Report")).toBeInTheDocument();
      expect(screen.getByText(/1\. Programme Value Bridge & Executive Summary/i)).toBeInTheDocument();
    });

    // Six Core Value Pillars check
    expect(screen.getByText("Baseline Risk Exposure")).toBeInTheDocument();
    expect(screen.getByText("Residual Risk Exposure")).toBeInTheDocument();
    expect(screen.getByText("Estimated Financial Risk Reduction")).toBeInTheDocument();
    expect(screen.getByText("Annualised Actual Security Investment")).toBeInTheDocument();
    expect(screen.getByText(/Nominal Recorded Spend:/)).toBeInTheDocument();
    expect(screen.getByText("Modelled Net Programme Value")).toBeInTheDocument();
    expect(screen.getByText("Cost Effectiveness")).toBeInTheDocument();

    // Section 2: Risk Distribution & Control Attribution
    expect(screen.getByText(/2\. Risk Distribution & Control Attribution/i)).toBeInTheDocument();
    expect(screen.getByText("Ransomware & Double Extortion")).toBeInTheDocument();
    expect(screen.getByText("Business Email Compromise (BEC)")).toBeInTheDocument();
    expect(screen.getByText("Endpoint Security (4 controls)")).toBeInTheDocument();

    // Section 3: Future Investment Analysis & What-If Modeling
    expect(screen.getByText(/Future Investment Analysis & What-If Modeling/i)).toBeInTheDocument();
    expect(screen.getByText(/Prospective What-If simulations model the counterfactual impact/i)).toBeInTheDocument();

    // Section 4: Audit Assurance, Governance Signoff & Cryptographic Provenance
    expect(screen.getByText(/4\. Audit Assurance, Governance Signoff & Cryptographic Provenance/i)).toBeInTheDocument();
    expect(screen.getByText("Chief Information Security Officer")).toBeInTheDocument();
    expect(screen.getByText("quantivis-core 1.0.4")).toBeInTheDocument();
    expect(screen.getByText("ADR-022.v1")).toBeInTheDocument();
  });

  it("displays prominent epistemic qualifier: 'Before insurance recovery'", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getAllByText(/Before insurance recovery/i).length).toBeGreaterThan(0);
    });
  });

  it("strictly avoids prohibited misleading financial terms ('savings', 'money saved', 'avoided loss')", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    const { container } = renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByText("Executive Cybersecurity Programme Value Report")).toBeInTheDocument();
    });

    const textContent = container.textContent?.toLowerCase() ?? "";

    // Strictly forbidden regulatory terms
    expect(textContent).not.toContain("savings");
    expect(textContent).not.toContain("money saved");
    expect(textContent).not.toContain("avoided loss");
  });

  it("triggers window.print when Print / Save as PDF button is clicked", async () => {
    const user = userEvent.setup();
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});

    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Print \/ Save as PDF/i })).toBeInTheDocument();
    });

    const printButton = screen.getByRole("button", { name: /Print \/ Save as PDF/i });
    await user.click(printButton);

    expect(printSpy).toHaveBeenCalledTimes(1);
    printSpy.mockRestore();
  });

  it("renders authoritative organisation name when available, falling back to industry sector when absent", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });

    // 1. With organisation_name provided
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue({
      ...mockExportData,
      assessment: {
        ...mockExportData.assessment,
        organisation_name: "Apex Global Financial Services",
      },
    });

    const { unmount } = renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByText("Apex Global Financial Services")).toBeInTheDocument();
    });

    unmount();

    // 2. Fallback when organisation_name is undefined or null
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue({
      ...mockExportData,
      assessment: {
        ...mockExportData.assessment,
        organisation_name: null,
        industry: "Banking & Financial Services",
      },
    });

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByText("Banking & Financial Services Sector")).toBeInTheDocument();
    });
  });

  it("renders empty state placeholder in Section C when no What-If analysis has been evaluated", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByText(/Future Investment Analysis & What-If Modeling/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/No Active Proposal Evaluated:/i)).toBeInTheDocument();
    expect(screen.getByText(/Open What-If Simulator →/i)).toBeInTheDocument();
  });

  it("renders canonical QUAN-64 values in Section C when prospective analysis is provided via prop", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1", {
      prospectiveAnalysis: mockWhatIfData,
    });

    await waitFor(() => {
      expect(screen.getByTestId("prospective-whatif-active")).toBeInTheDocument();
    });

    const sectionC = screen.getByTestId("prospective-whatif-active");
    const withinC = within(sectionC);

    // Badge
    expect(screen.getByText("Decision-Ready")).toBeInTheDocument();

    // Proposed Candidate Upgrades
    expect(withinC.getByText(/AC-01 → HIGH, IR-02 → MEDIUM/)).toBeInTheDocument();

    // The 6 Value Pillars
    expect(withinC.getByText("Projected Residual EAL (Future)")).toBeInTheDocument();
    expect(
      withinC.getByText(formatCurrency(mockWhatIfData.risk_evaluation.prospective_future.eal_mean, "NGN"))
    ).toBeInTheDocument();

    expect(withinC.getByText("Estimated Financial Risk Reduction (ΔEAL)")).toBeInTheDocument();
    expect(withinC.getByText(formatCurrency(mockWhatIfData.delta_eal, "NGN"))).toBeInTheDocument();

    expect(withinC.getByText("Annualised Candidate Investment")).toBeInTheDocument();
    expect(
      withinC.getByText(formatCurrency(mockWhatIfData.prospective_annualised_cost, "NGN"))
    ).toBeInTheDocument();

    expect(withinC.getByText("Modelled Net Benefit")).toBeInTheDocument();
    expect(withinC.getByText(formatCurrency(mockWhatIfData.modelled_net_benefit, "NGN"))).toBeInTheDocument();

    expect(withinC.getByText("Cost Effectiveness")).toBeInTheDocument();
    expect(withinC.getByText(formatRatio(mockWhatIfData.cost_effectiveness))).toBeInTheDocument();

    expect(withinC.getByText("Remaining Budget Headroom")).toBeInTheDocument();
    expect(
      withinC.getByText(formatCurrency(mockWhatIfData.remaining_budget_headroom, "NGN"))
    ).toBeInTheDocument();
  });

  it("renders live Section C values when prospective analysis is read from query client cache", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    queryClient.setQueryData(["investmentAnalysis", "asm-board-1"], mockWhatIfData);

    renderExecutiveReport("asm-board-1", { queryClient });

    await waitFor(() => {
      expect(screen.getByTestId("prospective-whatif-active")).toBeInTheDocument();
    });

    const sectionC = screen.getByTestId("prospective-whatif-active");
    const withinC = within(sectionC);

    expect(screen.getByText("Decision-Ready")).toBeInTheDocument();
    expect(withinC.getByText(/AC-01 → HIGH, IR-02 → MEDIUM/)).toBeInTheDocument();
    expect(withinC.getByText(formatCurrency(mockWhatIfData.delta_eal, "NGN"))).toBeInTheDocument();
  });

  it("renders diagnostic warning state when prospective cost data is incomplete (decision_ready: false)", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1", {
      prospectiveAnalysis: mockDiagnosticWhatIfData,
    });

    await waitFor(() => {
      expect(screen.getByText("Diagnostic Mode")).toBeInTheDocument();
    });

    expect(screen.getByText(/Diagnostic State: Incomplete Candidate Cost Data/i)).toBeInTheDocument();
    expect(screen.getByText(/Missing benchmark data for candidate control AC-01/i)).toBeInTheDocument();
    expect(screen.getByText(/Missing: AC-01/i)).toBeInTheDocument();
  });

  it("strictly avoids prohibited financial vocabulary ('savings', 'money saved', 'avoided loss') in What-If mode", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    const { container } = renderExecutiveReport("asm-board-1", {
      prospectiveAnalysis: mockWhatIfData,
    });

    await waitFor(() => {
      expect(screen.getByTestId("prospective-whatif-active")).toBeInTheDocument();
    });

    const textContent = container.textContent?.toLowerCase() ?? "";

    expect(textContent).not.toContain("savings");
    expect(textContent).not.toContain("money saved");
    expect(textContent).not.toContain("avoided loss");
  });

  it("triggers authenticated apiClient download when Export JSON is clicked", async () => {
    const user = userEvent.setup();
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { export_version: "1.0", assessment: { id: "asm-board-1" } },
      headers: {},
    });

    // Mock URL.createObjectURL and revokeObjectURL
    const createObjectURLSpy = vi.spyOn(window.URL, "createObjectURL").mockReturnValue("blob:http://localhost/fake-uuid");
    const revokeObjectURLSpy = vi.spyOn(window.URL, "revokeObjectURL").mockImplementation(() => {});

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Export JSON/i })).toBeInTheDocument();
    });

    const exportBtn = screen.getByRole("button", { name: /Export JSON/i });
    await user.click(exportBtn);

    expect(getSpy).toHaveBeenCalledWith("/api/assessments/asm-board-1/export", {
      params: { format: "json" },
    });
    expect(createObjectURLSpy).toHaveBeenCalled();
    expect(revokeObjectURLSpy).toHaveBeenCalled();

    getSpy.mockRestore();
    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
  });

  it("triggers authenticated apiClient download when Export CSV is clicked", async () => {
    const user = userEvent.setup();
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({
      data: "risk_scenario,baseline_eal\r\nRM-01,600000000\r\n",
      headers: {},
    });

    const createObjectURLSpy = vi.spyOn(window.URL, "createObjectURL").mockReturnValue("blob:http://localhost/fake-uuid");
    const revokeObjectURLSpy = vi.spyOn(window.URL, "revokeObjectURL").mockImplementation(() => {});

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Export CSV/i })).toBeInTheDocument();
    });

    const exportBtn = screen.getByRole("button", { name: /Export CSV/i });
    await user.click(exportBtn);

    expect(getSpy).toHaveBeenCalledWith("/api/assessments/asm-board-1/export", {
      params: { format: "csv" },
      responseType: "blob",
    });
    expect(createObjectURLSpy).toHaveBeenCalled();
    expect(revokeObjectURLSpy).toHaveBeenCalled();

    getSpy.mockRestore();
    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
  });

  it("displays both exact monetary values and compact representations in Section A", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-board-1",
      status: "approved",
    });
    vi.mocked(exportApi.fetchExecutiveExport).mockResolvedValue(mockExportData);

    renderExecutiveReport("asm-board-1");

    await waitFor(() => {
      expect(screen.getByText("Baseline Risk Exposure")).toBeInTheDocument();
    });

    // Exact value with cents and compact value
    expect(screen.getByText("₦1,200,000,000.00")).toBeInTheDocument();
    expect(screen.getByText("₦1.20B")).toBeInTheDocument();

    // Risk reduction
    expect(screen.getByText("₦750,000,000.00")).toBeInTheDocument();
    expect(screen.getByText("₦750.00M")).toBeInTheDocument();

    // Annualised spend (appears in both Pillar 4 and Committed Actual Spend)
    expect(screen.getAllByText("₦320,000,000.00").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("₦320.00M").length).toBeGreaterThanOrEqual(1);
  });
});
