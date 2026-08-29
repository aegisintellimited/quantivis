import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { AuthProvider } from "../context/AuthContext";
import {
  seedApprovedAssessment,
  seedRegisteredUser,
  seedSimulatedAssessment,
} from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentResultsPage } from "./AssessmentResults";

/**
 * QUAN-44: real integration tests, same discipline as
 * AssessmentReview.test.tsx -- every fixture seeded through real HTTP
 * (see integrationSeed.ts), nothing mocked. seedRegisteredUser's user is
 * always ADMINISTRATOR (confirmed against app/routers/auth.py), which
 * QUAN-38's real policy allows to both trigger and view a simulation --
 * this file cannot exercise the "insufficient role hides the trigger"
 * case, because there is no real-HTTP path to add a second, non-
 * privileged member to the SAME organisation (no invite/add-membership
 * endpoint exists anywhere -- confirmed by grep, same shape of gap as
 * QUAN-42). That case is proven instead by
 * SimulationTriggerPanel.test.tsx's synthetic unit test, which mocks
 * useAuth() directly -- not a silent gap, an explicitly logged one.
 */

let cleanupTasks: Array<() => Promise<void>> = [];

function trackForCleanup(task: () => Promise<void>) {
  cleanupTasks.push(task);
}

afterEach(async () => {
  localStorage.removeItem("aeg8_token");
  for (const task of cleanupTasks.reverse()) {
    await task();
  }
  cleanupTasks = [];
});

function renderPage(assessmentId: string) {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/results`]}>
        <AuthProvider>
          <Routes>
            <Route path="/assessments/:id/results" element={<AssessmentResultsPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("QUAN-44: simulation results page (real HTTP, no mocking)", () => {
  it("shows the not-yet-run state and a visible trigger for an approved assessment with no simulation", async () => {
    const user = await seedRegisteredUser("results-not-yet-run");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("No simulation has been run yet")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Run simulation" })).toBeEnabled();
  });

  it("triggers a real simulation end-to-end and renders the persisted results", async () => {
    const user = await seedRegisteredUser("results-trigger");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedApprovedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("No simulation has been run yet")).toBeInTheDocument();
    });

    await rtlUser.click(screen.getByRole("button", { name: "Run simulation" }));
    await waitFor(() => {
      expect(screen.getByText("Run a new simulation?")).toBeInTheDocument();
    });
    expect(
      screen.getByText(
        "This will run a new simulation and add it to this assessment's history. Previous results, if any, are kept, not replaced."
      )
    ).toBeInTheDocument();

    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(
      () => {
        expect(screen.getByText("Simulation results")).toBeInTheDocument();
      },
      { timeout: 10000 }
    );

    // real per-scenario results actually persisted -- 8 real risk models
    expect(screen.getAllByText("Share of total modelled loss").length).toBe(8);
  });

  it("renders every required loss/percentile/contribution label and caption with the exact required wording (ADR-010)", async () => {
    const user = await seedRegisteredUser("results-wording");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedSimulatedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Simulation results")).toBeInTheDocument();
    });

    // "latest run only" acknowledgment
    expect(screen.getByText("Showing the most recent simulation run for this assessment.")).toBeInTheDocument();

    // ADR-010's mandatory gross-of-insurance qualifier, verbatim, on every
    // loss figure -- run-level (x1) + per-scenario (x8 real risk models).
    expect(screen.getAllByText("Expected Annual Loss (before insurance recovery)").length).toBe(9);
    expect(screen.getAllByText("Median Annual Loss (before insurance recovery)").length).toBe(9);
    expect(screen.getAllByText("95th percentile loss (before insurance recovery)").length).toBe(9);
    expect(screen.getAllByText("99th percentile loss (before insurance recovery)").length).toBe(9);

    // plain-language captions, verbatim
    expect(
      screen.getAllByText("A modelled average across simulated years — not a prediction of what will actually happen.")
        .length
    ).toBe(9);
    expect(
      screen.getAllByText(
        "The middle outcome across simulated years — half of simulated years were lower, half higher."
      ).length
    ).toBe(9);
    expect(
      screen.getAllByText("In the simulated years, losses stayed at or below this figure in 95 out of 100.").length
    ).toBe(9);
    expect(
      screen.getAllByText("In the simulated years, losses stayed at or below this figure in 99 out of 100.").length
    ).toBe(9);

    // contribution_pct framing -- one per real risk model, never "risk score"
    expect(screen.getAllByText("Share of total modelled loss").length).toBe(8);
    expect(
      screen.getAllByText(
        "This scenario's share of the total Expected Annual Loss across all simulated scenarios — a modelled contribution, not a real-world measurement."
      ).length
    ).toBe(8);
    expect(screen.queryByText(/risk score/i)).not.toBeInTheDocument();
  });
});
