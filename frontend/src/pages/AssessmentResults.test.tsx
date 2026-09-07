import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { AuthProvider } from "../context/AuthContext";
import {
  seedApprovedAssessment,
  seedOrgMemberWithRole,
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
 * QUAN-38's real policy allows to both trigger and view a simulation.
 *
 * QUAN-45 update: seedOrgMemberWithRole (a real second user, real
 * invite, real accept) is the first thing in this codebase able to
 * construct a real multi-organisation user via HTTP. That immediately
 * surfaced a genuine, previously-only-theoretical limitation:
 * SimulationTriggerPanel.tsx's role gate reads currentUser.memberships[0],
 * which for a real multi-org user is not necessarily their membership in
 * THIS organisation -- so the trigger is shown to this EXECUTIVE even
 * though it shouldn't be. The test below therefore doesn't assert the
 * button is hidden (it isn't, and fixing that UI shortcut is a separate,
 * cross-cutting change, out of QUAN-45's scope); it proves the actual
 * security boundary instead -- the server's own _require_role check,
 * scoped to assessment.organisation_id -- still correctly rejects the
 * click with a real 403. SimulationTriggerPanel.test.tsx's synthetic
 * "hides the trigger" test still exists and still passes for the single-
 * org case it actually covers -- kept as fast, isolated coverage.
 */

let cleanupTasks: Array<() => Promise<void>> = [];

function trackForCleanup(task: () => Promise<void>) {
  cleanupTasks.push(task);
}

afterEach(async () => {
  localStorage.removeItem("aeg8_token");
  // QUAN-45: reset the shared array BEFORE running tasks, and run every
  // task even if one throws (e.g. a real FK violation) -- otherwise one
  // failed cleanup leaves stale tasks in cleanupTasks, which then get
  // re-run (and re-fail) on every subsequent test's afterEach in this
  // file, cascading a single teardown failure into every later test.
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
    // QUAN-45: currentUser (AuthContext's own useQuery) loads independently
    // of the simulation-status query above -- a genuine, pre-existing race
    // surfaced under concurrent test load, not previously caught. Wait for
    // the role-gated button itself rather than assuming it's already
    // rendered by the time the unrelated query above resolved.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Run simulation" })).toBeEnabled();
    });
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
    // QUAN-45: currentUser (AuthContext's own useQuery) loads independently
    // of the simulation-status query above -- wait for the role-gated
    // button itself rather than assuming it's already rendered.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Run simulation" })).toBeInTheDocument();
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

  it("QUAN-45: a real EXECUTIVE member of the SAME organisation is blocked server-side from triggering a simulation, via the real invite/accept flow", async () => {
    const admin = await seedRegisteredUser("results-role-admin");
    trackForCleanup(() => teardownOnlyDeleteUser(admin.userId, admin.organisationId));
    const assessmentId = await seedApprovedAssessment(admin);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    const executive = await seedOrgMemberWithRole(admin, "executive");
    trackForCleanup(() => teardownOnlyDeleteUser(executive.userId, executive.organisationId));

    localStorage.setItem("aeg8_token", executive.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("No simulation has been run yet")).toBeInTheDocument();
    });

    // KNOWN, PRE-EXISTING LIMITATION (SimulationTriggerPanel.tsx): role
    // gating there reads currentUser.memberships[0], which for this
    // executive is their OWN auto-created organisation (where they are
    // ADMINISTRATOR via /register), not their real EXECUTIVE membership
    // in THIS organisation -- so the trigger control is (wrongly) shown.
    // This is the first real, multi-organisation user this codebase has
    // ever been able to construct via a real HTTP flow, so it's the
    // first test that can actually exercise that documented edge case
    // rather than merely assert it away. What this test proves instead
    // is the real, actual security boundary: the server's _require_role
    // check (app/routers/assessments.py) is scoped to
    // assessment.organisation_id, not "any role this user holds
    // anywhere" -- so the click is correctly rejected with a real 403.
    // currentUser (AuthContext's own useQuery) loads independently of the
    // simulation-status query above -- wait for the role-gated button
    // itself rather than assuming it's already rendered by the time the
    // unrelated query above resolved.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Run simulation" })).toBeInTheDocument();
    });
    await rtlUser.click(screen.getByRole("button", { name: "Run simulation" }));
    await waitFor(() => {
      expect(screen.getByText("Run a new simulation?")).toBeInTheDocument();
    });
    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => {
      expect(screen.getByText("You don't have access to this.")).toBeInTheDocument();
    });
    // and, critically, no simulation actually ran
    expect(screen.getByText("No simulation has been run yet")).toBeInTheDocument();
  });

  it("QUAN-53: displays Baseline Exposure, Residual Exposure, and Estimated Financial Risk Reduction with gross-of-insurance qualifiers", async () => {
    const user = await seedRegisteredUser("results-quan53");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedSimulatedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Programme Value Summary")).toBeInTheDocument();
    });

    // Executive comparison pillars
    expect(screen.getByText("Baseline Exposure")).toBeInTheDocument();
    expect(screen.getByText("Residual Exposure")).toBeInTheDocument();
    expect(screen.getByText("Estimated Financial Risk Reduction")).toBeInTheDocument();

    // Required labels with gross-of-insurance qualifiers (ADR-010)
    expect(screen.getByText("Baseline Expected Annual Loss (before insurance recovery)")).toBeInTheDocument();
    expect(screen.getByText("Residual Expected Annual Loss (before insurance recovery)")).toBeInTheDocument();
    expect(screen.getByText("Estimated Financial Risk Reduction (before insurance recovery)")).toBeInTheDocument();

    // Scenario-level baseline and reduction
    expect(screen.getAllByText("Baseline EAL (before insurance recovery)").length).toBe(8);
    expect(screen.getAllByText("Estimated Risk Reduction (before insurance recovery)").length).toBe(8);

    // Disclaimer and banned phrasing checks
    expect(
      screen.getByText(
        "A modelled reduction in expected annual loss across simulated trials — not a prediction or commercial guarantee."
      )
    ).toBeInTheDocument();

    // Banned phrasing: never claim money saved or avoided loss
    expect(screen.queryByText(/money saved/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/avoided loss/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/actual savings/i)).not.toBeInTheDocument();
  });

  it("QUAN-56: renders ControlContributionPanel in AssessmentResultsPage without disrupting results", async () => {
    const user = await seedRegisteredUser("results-quan56");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedSimulatedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Programme Value Summary")).toBeInTheDocument();
    });

    // QUAN-56: Control Contribution is rendered directly in executive narrative sequence
    await waitFor(() => {
      expect(screen.getByText("Control Contribution Analysis")).toBeInTheDocument();
    });
    expect(screen.getByText(/No active controls are available for contribution analysis/i)).toBeInTheDocument();
  });
});
