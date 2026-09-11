import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { AuthProvider } from "../context/AuthContext";
import {
  seedApprovedAssessment,
  seedDraftAssessment,
  seedRegisteredUser,
} from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentInvestmentAnalysisPage } from "./AssessmentInvestmentAnalysis";

let cleanupTasks: Array<() => Promise<void>> = [];

function trackForCleanup(task: () => Promise<void>) {
  cleanupTasks.push(task);
}

afterEach(async () => {
  localStorage.removeItem("aeg8_token");
  const tasks = cleanupTasks.reverse();
  cleanupTasks = [];
  const errors: unknown[] = [];
  for (const task of tasks) {
    try {
      await task();
    } catch (err) {
      errors.push(err);
    }
  }
  if (errors.length > 0) {
    throw errors[0];
  }
});

function renderPage(assessmentId: string) {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/investment-analysis`]}>
        <AuthProvider>
          <Routes>
            <Route
              path="/assessments/:id/investment-analysis"
              element={<AssessmentInvestmentAnalysisPage />}
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("QUAN-65: Gateway Bank End-to-End Investment Analysis (Real HTTP, No Mocking)", () => {
  it("enforces Review Gate: blocks unapproved draft assessments with clear guidance", async () => {
    const user = await seedRegisteredUser("review-gate-block");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByTestId("review-gate-barrier")).toBeInTheDocument();
    });

    const msg = screen.getByTestId("review-gate-message");
    expect(msg).toHaveTextContent("Approved assessment required. Assessment status is 'draft.'");
    expect(screen.queryByTestId("proposal-builder")).not.toBeInTheDocument();
  }, 20000);

  it("prevents empty proposal evaluation", async () => {
    const user = await seedRegisteredUser("empty-eval");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByTestId("proposal-builder")).toBeInTheDocument();
    });

    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    expect(evalBtn).toBeDisabled();
    expect(screen.getByTestId("empty-proposal-state")).toBeInTheDocument();
  }, 20000);

  it("CASE B (Decision Incomplete): evaluates risk reduction with incomplete costs and highlights remediation", async () => {
    const user = await seedRegisteredUser("case-b-diag");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    // Wait for controls dropdown to load from backend
    await waitFor(() => {
      expect(screen.getByTestId("select-add-control")).toBeInTheDocument();
    });

    // Add candidate control 'pam'
    await rtlUser.selectOptions(screen.getByTestId("select-add-control"), "pam");
    await rtlUser.click(screen.getByTestId("btn-add-control"));

    await waitFor(() => {
      expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    });

    // Leave CAPEX amount empty, evaluate in diagnostic mode
    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    expect(evalBtn).toBeEnabled();
    await rtlUser.click(evalBtn);

    // Wait for real backend simulation evaluation to return
    await waitFor(
      () => {
        expect(screen.getByTestId("evaluation-results-section")).toBeInTheDocument();
      },
      { timeout: 30000 }
    );

    // Verify Decision Incomplete state
    expect(screen.getByTestId("diagnostic-banner")).toBeInTheDocument();
    expect(screen.getByTestId("missing-cost-pam")).toBeInTheDocument();
    expect(screen.getByTestId("decision-readiness-badge")).toHaveTextContent(
      "Decision Incomplete — Cost Data Required"
    );

    // Verify risk reduction is available from QUAN-62
    const deltaEalEl = screen.getByTestId("value-delta-eal");
    expect(deltaEalEl).toBeInTheDocument();
    expect(deltaEalEl.textContent).toContain("₦");

    // Verify financial decision metrics are NOT fabricated as 0
    expect(screen.getByTestId("value-net-benefit")).toHaveTextContent("Cost Data Required");
    expect(screen.getByTestId("value-cost-effectiveness")).toHaveTextContent("Cost Data Required");
  }, 45000);

  it("CASE A (Decision Ready): full single-control evaluation produces authoritative decision metrics", async () => {
    const user = await seedRegisteredUser("case-a-ready");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    // Wait for controls dropdown to load from backend
    await waitFor(() => {
      expect(screen.getByTestId("select-add-control")).toBeInTheDocument();
    });

    // Add candidate control 'pam'
    await rtlUser.selectOptions(screen.getByTestId("select-add-control"), "pam");
    await rtlUser.click(screen.getByTestId("btn-add-control"));

    await waitFor(() => {
      expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    });

    // Configure target maturity to advanced
    await rtlUser.selectOptions(screen.getByTestId("select-maturity-pam"), "advanced");

    // Enter candidate CAPEX: ₦5,000,000 amortised over 1 year
    const capexInput = screen.getByTestId("input-capex-pam");
    await rtlUser.type(capexInput, "5000000");

    // Explicitly configure candidate CAPEX amortisation: 1 year (frontend does not invent default)
    const amortInput = screen.getByTestId("input-amortisation-pam");
    await rtlUser.type(amortInput, "1");

    // Evaluate proposal
    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    await rtlUser.click(evalBtn);

    // Wait for real backend simulation to complete
    await waitFor(
      () => {
        expect(screen.getByTestId("evaluation-results-section")).toBeInTheDocument();
      },
      { timeout: 30000 }
    );

    // Verify Decision Ready state
    expect(screen.getByTestId("decision-readiness-badge")).toHaveTextContent("Decision Ready");
    expect(screen.queryByTestId("diagnostic-banner")).not.toBeInTheDocument();

    // Verify prospective annualised cost
    expect(screen.getByTestId("value-prospective-cost")).toHaveTextContent("5,000,000");

    // Verify Estimated Financial Risk Reduction
    const deltaEalEl = screen.getByTestId("value-delta-eal");
    expect(deltaEalEl.textContent).toContain("₦");

    // Verify Modelled Net Benefit & Cost Effectiveness are calculated
    const netBenefitEl = screen.getByTestId("value-net-benefit");
    expect(netBenefitEl.textContent).toContain("₦");

    const costEffectivenessEl = screen.getByTestId("value-cost-effectiveness");
    expect(costEffectivenessEl.textContent).toMatch(/x$/);

    // Verify breakeven expenditure
    const breakevenEl = screen.getByTestId("value-breakeven");
    expect(breakevenEl.textContent).toContain("₦");

    // Verify budget headroom section
    expect(screen.getByTestId("budget-headroom-bar")).toBeInTheDocument();
  }, 45000);

  it("enforces explicit amortisation when candidate CAPEX is specified without inventing default 1", async () => {
    const user = await seedRegisteredUser("amort-validation");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    // Wait for controls dropdown
    await waitFor(() => {
      expect(screen.getByTestId("select-add-control")).toBeInTheDocument();
    });

    // Add candidate control 'pam'
    await rtlUser.selectOptions(screen.getByTestId("select-add-control"), "pam");
    await rtlUser.click(screen.getByTestId("btn-add-control"));

    await waitFor(() => {
      expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    });

    // Enter CAPEX amount but leave amortisation empty
    await rtlUser.type(screen.getByTestId("input-capex-pam"), "5000000");
    expect(screen.getByTestId("input-amortisation-pam")).toHaveValue(null);

    // Attempt evaluation without providing amortisation
    await rtlUser.click(screen.getByTestId("btn-evaluate-proposal"));

    // Verify clear validation error is rendered and evaluation is prevented
    await waitFor(() => {
      expect(screen.getByTestId("evaluation-error-banner")).toBeInTheDocument();
    });
    expect(screen.getByTestId("evaluation-error-banner")).toHaveTextContent(
      "Explicit amortisation period (years >= 1) is strictly required when candidate CAPEX is specified"
    );
    expect(screen.queryByTestId("evaluation-results-section")).not.toBeInTheDocument();
  }, 30000);

  it("PORTFOLIO: evaluates multi-control package with portfolio non-additivity callout", async () => {
    const user = await seedRegisteredUser("portfolio-eval");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    // Wait for controls
    await waitFor(() => {
      expect(screen.getByTestId("select-add-control")).toBeInTheDocument();
    });

    // Add first control: 'pam'
    await rtlUser.selectOptions(screen.getByTestId("select-add-control"), "pam");
    await rtlUser.click(screen.getByTestId("btn-add-control"));

    await waitFor(() => {
      expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    });

    // Add second control: 'mfa'
    await rtlUser.selectOptions(screen.getByTestId("select-add-control"), "mfa");
    await rtlUser.click(screen.getByTestId("btn-add-control"));

    await waitFor(() => {
      expect(screen.getByTestId("proposed-control-mfa")).toBeInTheDocument();
    });

    // Verify portfolio mode badge
    expect(screen.getByTestId("proposal-mode-badge")).toHaveTextContent("Portfolio Analysis (2 Controls)");

    // Enter costs and explicit amortisation for both controls
    await rtlUser.type(screen.getByTestId("input-capex-pam"), "5000000");
    await rtlUser.type(screen.getByTestId("input-amortisation-pam"), "1");
    await rtlUser.type(screen.getByTestId("input-capex-mfa"), "3000000");
    await rtlUser.type(screen.getByTestId("input-amortisation-mfa"), "1");

    // Evaluate
    await rtlUser.click(screen.getByTestId("btn-evaluate-proposal"));

    // Wait for results
    await waitFor(
      () => {
        expect(screen.getByTestId("evaluation-results-section")).toBeInTheDocument();
      },
      { timeout: 35000 }
    );

    // Verify portfolio non-additivity callout (Rule 12)
    const callout = screen.getByTestId("portfolio-non-additivity-callout");
    expect(callout).toBeInTheDocument();
    expect(callout).toHaveTextContent(
      "This package is evaluated as one combined future security state and one Monte Carlo simulation. Individual control benefits are not summed."
    );

    // Verify prospective annualised investment matches combined total: ₦8,000,000
    expect(screen.getByTestId("value-prospective-cost")).toHaveTextContent("8,000,000");
  }, 50000);
});
