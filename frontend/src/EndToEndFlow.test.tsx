import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import App from "./App";
import { fetchAssessments } from "./api/assessments";
import { AuthProvider } from "./context/AuthContext";
import "./test/dialogPolyfill";
import { seedRegisteredUser } from "./test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "./test/testTeardownOnlyDb";

/**
 * QUAN-48: the full real-HTTP, real-UI chain in ONE run, per the
 * explicit instruction not to report this complete based on each piece
 * verified in isolation. Renders the actual App component (the real
 * route table, not a hand-assembled subset), driving every step through
 * real user interactions and real backend calls:
 *
 * Dashboard (list + create) -> POST /assessments -> navigate to
 * /assessments/{id}/questionnaire -> answer -> back to
 * /assessments/{id}/review -> calibrate -> existing review-decision
 * panel -> approve -> navigate to /assessments/{id}/results -> existing
 * simulate trigger -> view results.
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

function renderApp() {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("QUAN-48: the full assessment lifecycle, real HTTP, real UI, one continuous run", () => {
  it(
    "Dashboard -> create -> questionnaire -> back to review -> calibrate -> approve -> results -> simulate",
    async () => {
      const user = await seedRegisteredUser("e2e-flow");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderApp();

      // 1. Dashboard: empty state, then create a real assessment.
      await waitFor(() => {
        expect(
          screen.getByText("No assessments yet. Create one to start the control maturity questionnaire.")
        ).toBeInTheDocument();
      });
      await rtlUser.click(screen.getByRole("button", { name: "Create Assessment" }));

      // 2. Landed on the real new assessment's questionnaire page.
      await waitFor(() => {
        expect(screen.getByText("Control Maturity Questionnaire")).toBeInTheDocument();
      });
      const [created] = await fetchAssessments(user.organisationId);
      trackForCleanup(() => teardownOnlyDeleteAssessment(created.id));

      // 3. Answer one control, save.
      const mfaHeading = screen.getByText("Multi-Factor Authentication");
      const mfaCard = mfaHeading.closest("div")!.parentElement!;
      await rtlUser.click(within(mfaCard).getByRole("radio", { name: "Advanced" }));
      await rtlUser.click(screen.getByRole("button", { name: "Save answers" }));
      await waitFor(() => expect(screen.getByText("Answers saved.")).toBeInTheDocument());

      // 4. Back to the review page -- not yet calibrated, real Calibrate trigger.
      await rtlUser.click(screen.getByRole("link", { name: "Back to assessment" }));
      await waitFor(() => expect(screen.getByText("Not yet calibrated")).toBeInTheDocument());
      await waitFor(() => expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument());

      // 5. Calibrate.
      await rtlUser.click(screen.getByRole("button", { name: "Calibrate" }));
      await waitFor(() => expect(screen.getByText("Run calibration?")).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument(), {
        timeout: 15000,
      });

      // 6. The existing review-decision panel -- approve.
      await rtlUser.click(screen.getByRole("button", { name: "Approve assessment" }));
      await waitFor(() => expect(screen.getByText("Approve this assessment?")).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Approve" }));
      await waitFor(() => expect(screen.getByText(/status: approved/i)).toBeInTheDocument(), {
        timeout: 15000,
      });

      // 7. Navigate to results.
      await rtlUser.click(screen.getByRole("link", { name: "View simulation results" }));
      await waitFor(() => expect(screen.getByText("No simulation has been run yet")).toBeInTheDocument());
      await waitFor(() => expect(screen.getByRole("button", { name: "Run simulation" })).toBeInTheDocument());

      // 8. Run the simulation, view real results.
      await rtlUser.click(screen.getByRole("button", { name: "Run simulation" }));
      await waitFor(() => expect(screen.getByText("Run a new simulation?")).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));
      await waitFor(
        () => {
          expect(screen.getByText("Simulation results")).toBeInTheDocument();
        },
        { timeout: 15000 }
      );
      expect(screen.getAllByText("Expected Annual Loss (before insurance recovery)").length).toBeGreaterThan(0);
    },
    30000
  );
});
