import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { seedCalibratedAssessment, seedDraftAssessment, seedRegisteredUser } from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentReviewPage } from "./AssessmentReview";

/**
 * QUAN-14 Phase 2: real integration tests. Every fixture is seeded
 * through real HTTP calls against the real backend (see
 * integrationSeed.ts) -- nothing here is mocked. Cleanup runs in
 * afterEach via testTeardownOnlyDb.ts's teardown-only helper, tracked
 * per-test so it still runs when an assertion throws.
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
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/review`]}>
        <Routes>
          <Route path="/assessments/:id/review" element={<AssessmentReviewPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("AssessmentReviewPage", () => {
  it("renders real calibrated data for a member, after a loading state", async () => {
    const user = await seedRegisteredUser("member-success");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedCalibratedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);

    renderPage(assessmentId);

    expect(screen.getByRole("status")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument();
    });
    // All 8 real seeded risk models are auto-selected by QUAN-40, so a
    // real, known risk model code is guaranteed to be present. Matches
    // more than one text node (the scenario's code and its name both
    // contain "ransomware"), so assert presence rather than uniqueness.
    expect(screen.getAllByText(/ransomware/i).length).toBeGreaterThan(0);
  });

  it("shows the FORBIDDEN error for a non-member", async () => {
    const owner = await seedRegisteredUser("non-member-owner");
    trackForCleanup(() => teardownOnlyDeleteUser(owner.userId, owner.organisationId));
    const assessmentId = await seedCalibratedAssessment(owner);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    const outsider = await seedRegisteredUser("non-member-outsider");
    trackForCleanup(() => teardownOnlyDeleteUser(outsider.userId, outsider.organisationId));

    localStorage.setItem("aeg8_token", outsider.token);

    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("You don't have access to this.")).toBeInTheDocument();
    });
  });

  it("shows the NOT_FOUND error for an uncalibrated (draft) assessment", async () => {
    const user = await seedRegisteredUser("uncalibrated");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);

    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("No calibration exists for this assessment.")).toBeInTheDocument();
    });
  });
});
