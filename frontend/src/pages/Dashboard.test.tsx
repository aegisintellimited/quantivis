import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { fetchAssessments } from "../api/assessments";
import { AuthProvider } from "../context/AuthContext";
import { seedDraftAssessment, seedRegisteredUser } from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentQuestionnairePage } from "./AssessmentQuestionnaire";
import { DashboardPage } from "./Dashboard";

/**
 * QUAN-48: real integration tests, same discipline as
 * AssessmentReview.test.tsx/AssessmentResults.test.tsx -- every fixture
 * seeded through real HTTP, nothing mocked. This is the reachability
 * slice the investigation found missing: before this, no UI anywhere
 * could create or list an assessment.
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

function renderDashboard() {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/assessments/:id/questionnaire" element={<AssessmentQuestionnairePage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("DashboardPage -- QUAN-48 reachability (real HTTP, no mocking)", () => {
  it("shows an empty state for a fresh organisation with no assessments", async () => {
    const user = await seedRegisteredUser("dash-empty");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));

    localStorage.setItem("aeg8_token", user.token);
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("No assessments yet. Create one to start the control maturity questionnaire.")).toBeInTheDocument();
    });
    // Active Workspace Posture replaces Milestone 1 scaffold
    expect(screen.getByText("ACTIVE WORKSPACE POSTURE")).toBeInTheDocument();
    expect(screen.queryByText("MILESTONE 1")).not.toBeInTheDocument();
    expect(screen.getByText("Organisation")).toBeInTheDocument();
    expect(screen.getByText("Budget Ceiling")).toBeInTheDocument();
  });

  it("lists a real, already-existing assessment for the caller's org", async () => {
    const user = await seedRegisteredUser("dash-list");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByRole("link", { name: /draft/i })).toHaveAttribute(
        "href",
        `/assessments/${assessmentId}/review`
      );
    });
    expect(screen.getByText("Budget: Not set")).toBeInTheDocument();
    expect(screen.getByText(/Open/i)).toBeInTheDocument();
  });

  it("creates a real assessment end-to-end and navigates to its questionnaire page", async () => {
    const user = await seedRegisteredUser("dash-create");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Create Assessment" })).toBeEnabled();
    });

    await rtlUser.click(screen.getByRole("button", { name: "Create Assessment" }));

    // Navigated to the real new assessment's real questionnaire page.
    await waitFor(() => {
      expect(screen.getByText("Control Maturity Questionnaire")).toBeInTheDocument();
    });
    expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();

    // Clean up the assessment this test itself created -- its id is
    // only known now, via a fresh list call, not before the click.
    const [created] = await fetchAssessments(user.organisationId);
    trackForCleanup(() => teardownOnlyDeleteAssessment(created.id));
  });
});
