import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { seedDraftAssessment, seedRegisteredUser } from "../test/integrationSeed";
import { teardownOnlyDeleteAssessment, teardownOnlyDeleteUser } from "../test/testTeardownOnlyDb";
import { AssessmentQuestionnairePage } from "./AssessmentQuestionnaire";

/**
 * QUAN-12: real integration tests, same discipline as
 * AssessmentReview.test.tsx/AssessmentResults.test.tsx -- every fixture
 * seeded through real HTTP (integrationSeed.ts), nothing mocked.
 *
 * No synthetic role-hide test is needed here (unlike
 * SimulationTriggerPanel.test.tsx): this page has no role-conditional
 * rendering of its own -- it always renders the form and lets a 403
 * flow through the existing generic ErrorState/classifyApiError path,
 * already covered elsewhere. Testing an EXECUTIVE role hitting this
 * page via real HTTP is blocked by the same missing add-membership
 * endpoint gap already logged for QUAN-42/QUAN-44 (seedRegisteredUser's
 * user is always ADMINISTRATOR), so it isn't attempted here either.
 *
 * Unknown-control-code and invalid-maturity-level 422s aren't
 * triggerable through this UI at all (the form only ever submits real
 * control codes/levels fetched from the backend) -- those are proven at
 * the backend layer instead (test_assessments.py's
 * test_control_responses_put_unknown_control_code_returns_422_no_side_effects
 * and test_questionnaire.py's own direct-function tests).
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
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/questionnaire`]}>
        <Routes>
          <Route path="/assessments/:id/questionnaire" element={<AssessmentQuestionnairePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

/** Locates the maturity-level radio for a given real control name and option label. */
function getMaturityRadio(controlName: string, optionLabel: string): HTMLInputElement {
  const heading = screen.getByText(controlName);
  const card = heading.closest("div")!.parentElement!;
  return within(card).getByRole("radio", { name: optionLabel }) as HTMLInputElement;
}

describe("QUAN-12: control maturity questionnaire (real HTTP, no mocking)", () => {
  it("shows all 10 real controls, unanswered, for a fresh draft assessment", async () => {
    const user = await seedRegisteredUser("questionnaire-fresh");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Control Maturity Questionnaire")).toBeInTheDocument();
    });

    // real control names, not placeholders
    expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    expect(screen.getByText("Security Awareness Training")).toBeInTheDocument();
    expect(screen.getByText("SIEM")).toBeInTheDocument();

    // 10 controls x 4 maturity options = 40 radios, none checked yet
    const radios = screen.getAllByRole("radio") as HTMLInputElement[];
    expect(radios).toHaveLength(40);
    expect(radios.every((r) => !r.checked)).toBe(true);

    expect(screen.getByRole("button", { name: "Save answers" })).toBeDisabled();
  });

  it("saves a real answer end-to-end and it persists across a fresh page load", async () => {
    const user = await seedRegisteredUser("questionnaire-save");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    const { unmount } = renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });

    await rtlUser.click(getMaturityRadio("Multi-Factor Authentication", "Advanced"));
    expect(screen.getByRole("button", { name: "Save answers" })).toBeEnabled();

    await rtlUser.click(screen.getByRole("button", { name: "Save answers" }));
    await waitFor(() => {
      expect(screen.getByText("Answers saved.")).toBeInTheDocument();
    });

    unmount();

    // Fresh mount, fresh QueryClient -- proves the answer is really
    // persisted server-side, not just held in this component's state.
    renderPage(assessmentId);
    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });
    expect(getMaturityRadio("Multi-Factor Authentication", "Advanced").checked).toBe(true);
  });

  it("a partial save of one control does not erase a previously-saved answer for a different control", async () => {
    const user = await seedRegisteredUser("quest-partial");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();

    // First visit: answer MFA only, save.
    const { unmount: unmountFirst } = renderPage(assessmentId);
    await waitFor(() => expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument());
    await rtlUser.click(getMaturityRadio("Multi-Factor Authentication", "Basic"));
    await rtlUser.click(screen.getByRole("button", { name: "Save answers" }));
    await waitFor(() => expect(screen.getByText("Answers saved.")).toBeInTheDocument());
    unmountFirst();

    // Second visit: MFA should be pre-filled from the first save; answer
    // SIEM only this time, save.
    const { unmount: unmountSecond } = renderPage(assessmentId);
    await waitFor(() => expect(screen.getByText("SIEM")).toBeInTheDocument());
    expect(getMaturityRadio("Multi-Factor Authentication", "Basic").checked).toBe(true);

    await rtlUser.click(getMaturityRadio("SIEM", "Intermediate"));
    await rtlUser.click(screen.getByRole("button", { name: "Save answers" }));
    await waitFor(() => expect(screen.getByText("Answers saved.")).toBeInTheDocument());
    unmountSecond();

    // Third visit: both answers must now be present -- the second save
    // (SIEM only) must not have erased the first (MFA).
    renderPage(assessmentId);
    await waitFor(() => expect(screen.getByText("SIEM")).toBeInTheDocument());
    expect(getMaturityRadio("Multi-Factor Authentication", "Basic").checked).toBe(true);
    expect(getMaturityRadio("SIEM", "Intermediate").checked).toBe(true);
  });

  it("QUAN-12-guidance: shows the real, exact maturity-tier guidance text for every option, always visible (not a tooltip)", async () => {
    const user = await seedRegisteredUser("quest-guidance");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });

    // Exact wording, not just presence -- matching this session's own
    // QUAN-14/QUAN-44 standard. No user interaction needed to reveal
    // this text -- it's rendered on initial load, unconditionally.
    expect(screen.getByText("No MFA in place.")).toBeInTheDocument();
    expect(
      screen.getByText("SMS/push-based MFA; legacy authentication protocols still allowed.")
    ).toBeInTheDocument();
    expect(
      screen.getByText("Organisation-wide MFA, legacy protocols disabled, app-based authenticator.")
    ).toBeInTheDocument();
    expect(
      screen.getByText("FIDO2 hardware security keys or passkeys, no legacy fallback.")
    ).toBeInTheDocument();

    // The radio's own accessible name must stay just the level label --
    // the guidance text is visually adjacent, not folded into it.
    expect(getMaturityRadio("Multi-Factor Authentication", "Advanced")).toBeInTheDocument();
  });
});
