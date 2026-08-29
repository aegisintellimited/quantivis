import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { seedCalibratedAssessment, seedDraftAssessment, seedRegisteredUser } from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentReviewPage } from "./AssessmentReview";

/**
 * QUAN-14 Phase 2/3: real integration tests. Every fixture is seeded
 * through real HTTP calls against the real backend (see
 * integrationSeed.ts) -- nothing here is mocked. Cleanup runs in
 * afterEach via testTeardownOnlyDb.ts's teardown-only helper, tracked
 * per-test so it still runs when an assertion throws.
 *
 * QUAN-40's create-assessment endpoint auto-selects all 8 real seeded
 * risk models, and no AssessmentControlResponse is ever submitted by
 * this seeding path -- so every applicable control resolves to
 * "not_implemented" (adjustment_value 1.00). This reliably produces two
 * distinct real states from the SAME fixture, confirmed against the
 * real dev Postgres before writing these tests:
 *   - "ransomware"'s vulnerability parameter: 3 applicable controls,
 *     all unanswered (fraction 1.0, contributing_rules.length === 3).
 *   - "ddos"'s vulnerability and TEF parameters: ZERO applicable
 *     controls at the Knowledge Base level (fraction 1.0,
 *     contributing_rules.length === 0) -- the Section 7 state.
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

/** Locates a ScenarioCard's rendered region by its heading text. */
function getScenarioRegion(scenarioName: string): HTMLElement {
  const heading = screen.getByRole("heading", { level: 3, name: scenarioName });
  const card = heading.closest("div")?.parentElement;
  if (!card) throw new Error(`Could not locate scenario card for "${scenarioName}"`);
  return card as HTMLElement;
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

    // 1. Scenario code and name render correctly.
    const ransomware = getScenarioRegion("Ransomware / destructive malware");
    expect(within(ransomware).getByText("ransomware")).toBeInTheDocument();

    // 2. Three FAIR parameters render (Vulnerability, TEF, Primary Loss).
    expect(within(ransomware).getByText("Vulnerability")).toBeInTheDocument();
    expect(within(ransomware).getByText("TEF")).toBeInTheDocument();
    expect(within(ransomware).getByText("Primary Loss")).toBeInTheDocument();

    // 3/6/7. Vulnerability renders as a single scalar value (Baseline and
    // Calibrated each show one number, not min/ml/max) -- ransomware's
    // baseline_vulnerability is 0.1, unanswered controls leave it uncalibrated.
    const vulnerabilitySection = within(ransomware).getByText("Vulnerability").closest("div") as HTMLElement;
    expect(vulnerabilitySection).not.toBeNull();
    expect(within(vulnerabilitySection).getAllByText("0.1").length).toBeGreaterThan(0);

    // 4/5. TEF and Primary Loss render min/ml/max, never flattened.
    const tefSection = within(ransomware).getByText("TEF").closest("div") as HTMLElement;
    expect(within(tefSection).getAllByText("min").length).toBeGreaterThan(0);
    expect(within(tefSection).getAllByText("ml").length).toBeGreaterThan(0);
    expect(within(tefSection).getAllByText("max").length).toBeGreaterThan(0);

    // 12. Passthrough/reference values render once, clearly not presented
    // as a calibrated adjustment.
    expect(within(ransomware).getByText(/Additional Scenario Details/)).toBeInTheDocument();
    expect(within(ransomware).getByText(/not adjusted by calibration/)).toBeInTheDocument();
    expect(within(ransomware).getByText("Confidence")).toBeInTheDocument();

    // 14. Non-zero contributing-rule count matches real API data (3
    // applicable-but-unanswered controls on ransomware's vulnerability).
    expect(within(ransomware).getByText("3 contributing controls")).toBeInTheDocument();

    // 13/15. ddos's vulnerability and TEF have ZERO applicable controls at
    // the Knowledge Base level (confirmed against real Postgres) --
    // rendered as the expected "no applicable controls" state, not an
    // error, warning, or missing-data indication.
    const ddos = getScenarioRegion("DDoS against digital/USSD channels");
    const ddosNoControlNotes = within(ddos).getAllByText(
      "No applicable controls for this parameter — the calibrated value matches the reference baseline."
    );
    expect(ddosNoControlNotes.length).toBeGreaterThanOrEqual(2); // vulnerability AND tef
    expect(within(ddos).queryByRole("alert")).not.toBeInTheDocument();

    // Cascades/correlations remain, exactly as Phase 2 built them (raw,
    // unstyled) -- not hidden, not replaced with real UI this phase.
    expect(screen.getByText("Cascades")).toBeInTheDocument();
    expect(screen.getByText("Correlations")).toBeInTheDocument();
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
