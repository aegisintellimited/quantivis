import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { randomUUID } from "node:crypto";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import {
  seedAnsweredDraftAssessment,
  seedApprovedAssessment,
  seedCalibratedAssessment,
  seedDraftAssessment,
  seedOrgMemberWithRole,
  seedRegisteredUser,
} from "../test/integrationSeed";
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
 * "not_implemented" (adjustment_value 1.00), answer_source always
 * "defaulted_unanswered". This reliably produces several distinct real
 * states from the SAME fixture, confirmed against the real dev
 * Postgres before writing these tests:
 *   - "ransomware"'s vulnerability parameter: 3 applicable controls,
 *     all unanswered (fraction 1.0, contributing_rules.length === 3).
 *   - "ransomware"'s primary_loss parameter: the real 5-rule collision
 *     -- edr, incident_response_plan, mdr, offline_immutable_backups,
 *     siem (2 cited_research, 3 modelling_judgment).
 *   - "ddos"'s vulnerability and TEF parameters: ZERO applicable
 *     controls at the Knowledge Base level (fraction 1.0,
 *     contributing_rules.length === 0) -- the Section 7 state.
 *
 * QUAN-14 Phase 4 note: there is still no HTTP endpoint to submit an
 * AssessmentControlResponse, so this fixture can only ever produce
 * answer_source = "defaulted_unanswered" -- never "explicit". That's
 * an accepted, explicitly-logged gap, not a silent one: the "explicit"
 * state's exact wording/treatment is proven instead by the synthetic
 * ContributingRule.test.tsx unit tests.
 *
 * QUAN-14 Phase 5 note: for the same reason, residual_exposure_fraction
 * is always 1.0 in this fixture, so the Critical compounding tier
 * (fraction <= 0.10) is not reachable here either -- covered instead by
 * CompoundingIndicator.test.tsx's synthetic tests. Warning IS reachable
 * with real data via the rule-count trigger alone: ransomware's
 * primary_loss (5 rules) qualifies for Warning even at fraction 1.0.
 * Informational (ransomware's vulnerability, 3 rules) and the below-
 * floor case (ransomware's tef, 1 rule) are also real and asserted here.
 * A fully-calibrated assessment (all 8 real risk models) has exactly 4
 * real cascade rows and 28 real correlation rows, confirmed directly
 * against Postgres before writing this test.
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
      <MemoryRouter initialEntries={[`/assessments/${assessmentId}/review`]}>
        <AuthProvider>
          <Routes>
            <Route path="/assessments/:id/review" element={<AssessmentReviewPage />} />
          </Routes>
        </AuthProvider>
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

    // Phase 5: Informational tier -- 3 real contributing rules, fraction
    // 1.0 -- neutral text, no "Compounding note" alarm treatment.
    expect(within(vulnerabilitySection).getByText("Combined effect of 3 contributing controls.")).toBeInTheDocument();
    expect(within(vulnerabilitySection).queryByText("Compounding note")).not.toBeInTheDocument();

    // 4/5. TEF and Primary Loss render min/ml/max, never flattened.
    const tefSection = within(ransomware).getByText("TEF").closest("div") as HTMLElement;
    expect(within(tefSection).getAllByText("min").length).toBeGreaterThan(0);
    expect(within(tefSection).getAllByText("ml").length).toBeGreaterThan(0);
    expect(within(tefSection).getAllByText("max").length).toBeGreaterThan(0);

    // Phase 5: below the 2-rule floor -- ransomware's TEF has exactly 1
    // real contributing rule (secure_email_gateway), so no compounding
    // indicator of any kind should render.
    expect(within(tefSection).queryByText(/Combined effect of/)).not.toBeInTheDocument();
    expect(within(tefSection).queryByText("Compounding note")).not.toBeInTheDocument();

    // 12. Passthrough/reference values render once, clearly not presented
    // as a calibrated adjustment.
    expect(within(ransomware).getByText(/Additional Scenario Details/)).toBeInTheDocument();
    expect(within(ransomware).getByText(/not adjusted by calibration/)).toBeInTheDocument();
    expect(within(ransomware).getByText("Confidence")).toBeInTheDocument();

    // Phase 4: the real 5-rule ransomware/primary_loss collision renders
    // all 5 rules, no truncation -- exact control_codes and basis mix
    // confirmed directly against Postgres before writing this test.
    const primaryLossSection = within(ransomware).getByText("Primary Loss").closest("div") as HTMLElement;
    const primaryLossRules = within(primaryLossSection).getAllByRole("listitem");
    expect(primaryLossRules).toHaveLength(5);
    for (const controlCode of ["edr", "incident_response_plan", "mdr", "offline_immutable_backups", "siem"]) {
      expect(within(primaryLossSection).getByText(controlCode)).toBeInTheDocument();
    }
    // Auditable core (maturity_level, answer_source badge) visible
    // immediately, without expanding -- none of these were ever answered.
    expect(within(primaryLossSection).getAllByText("Not Implemented").length).toBe(5);
    expect(within(primaryLossSection).getAllByText("Not answered (defaulted)").length).toBe(5);
    expect(within(primaryLossSection).queryByText("Answered")).not.toBeInTheDocument();
    // basis: equal-weight treatment for both real values in this group.
    expect(within(primaryLossSection).getAllByText("Evidence: Cited research").length).toBe(2);
    expect(within(primaryLossSection).getAllByText("Evidence: Quantivis judgment").length).toBe(3);
    // rationale/source_citation collapsed by default, but a visible
    // affordance exists per rule that evidence can be expanded.
    expect(within(primaryLossSection).getAllByRole("button", { name: "Show rationale & source" })).toHaveLength(5);

    // Phase 5: Warning tier -- 5 real contributing rules triggers Warning
    // via the rule-count threshold alone, even though fraction is 1.0
    // (never answered) -- this is the real ransomware/primary_loss case.
    expect(within(primaryLossSection).getByText("Compounding note")).toBeInTheDocument();
    expect(
      within(primaryLossSection).getByText(
        "This calibration reflects the combined multiplicative effect of 5 controls. Multiplicative compounding is a modelling assumption and may overstate combined benefit where controls have overlapping effects."
      )
    ).toBeInTheDocument();
    expect(within(primaryLossSection).queryByText("Compounding note (high impact)")).not.toBeInTheDocument();
    expect(within(primaryLossSection).queryByText(/is wrong/i)).not.toBeInTheDocument();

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

    // Phase 5: Scenario Relationships -- real, styled presentation,
    // resolved to scenario names (not raw codes), kept structurally
    // separate from the per-scenario calibration above it.
    const relationshipsHeading = screen.getByRole("heading", { level: 3, name: /Scenario Relationships/ });
    expect(
      screen.getByText("(defined by the Knowledge Base — not affected by your organisation's controls)")
    ).toBeInTheDocument();
    const relationshipsSection = relationshipsHeading.closest("div") as HTMLElement;

    // Never nested inside a ScenarioCard -- confirms structural
    // separation from organisation-specific control calibration.
    expect(within(ransomware).queryByText(/Scenario Relationships/)).not.toBeInTheDocument();
    expect(within(ddos).queryByText(/Scenario Relationships/)).not.toBeInTheDocument();

    // Real counts confirmed against Postgres before writing this test:
    // a fully-selected assessment (all 8 real risk models) always
    // produces exactly 4 cascade rows and 28 correlation rows.
    const cascadesHeading = within(relationshipsSection).getByRole("heading", { level: 4, name: "Cascades" });
    const cascadesList = cascadesHeading.nextElementSibling as HTMLElement;
    expect(within(cascadesList).getAllByRole("listitem")).toHaveLength(4);

    const correlationsHeading = within(relationshipsSection).getByRole("heading", { level: 4, name: "Correlations" });
    const correlationsList = correlationsHeading.nextElementSibling as HTMLElement;
    expect(within(correlationsList).getAllByRole("listitem")).toHaveLength(28);

    // Real cascade row, names resolved -- not raw risk-model codes.
    // ransomware -> core_banking_outage, uplift 0.4, confirmed against
    // Postgres before writing this test.
    const cascadeRows = within(cascadesList).getAllByRole("listitem");
    const ransomwareCascadeRow = cascadeRows.find(
      (row) =>
        row.textContent?.includes("Ransomware / destructive malware") &&
        row.textContent?.includes("Core banking system outage (availability)")
    );
    expect(ransomwareCascadeRow).toBeDefined();
    expect(ransomwareCascadeRow?.textContent).toContain("0.4");
    expect(within(cascadesList).queryByText("core_banking_outage")).not.toBeInTheDocument();
    expect(within(cascadesList).queryByText("ransomware")).not.toBeInTheDocument();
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

  it("QUAN-12: shows a neutral 'not yet calibrated' state with a questionnaire link for an uncalibrated (draft) assessment, not a bare 404 error", async () => {
    const user = await seedRegisteredUser("uncalibrated");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);

    renderPage(assessmentId);

    await waitFor(() => {
      expect(screen.getByText("Not yet calibrated")).toBeInTheDocument();
    });
    // Not the old bare error state -- a real link toward the actual next step.
    expect(screen.queryByText("No calibration exists for this assessment.")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to questionnaire" })).toHaveAttribute(
      "href",
      `/assessments/${assessmentId}/questionnaire`
    );
    // QUAN-48: a calibrate button too, not just a link elsewhere -- the
    // ADMINISTRATOR seed user is allowed to trigger it. Waited for
    // separately: CalibrateTriggerPanel's own useAuth()/`/me` fetch
    // resolves independently of the calibration-404 detection above, so
    // under load the button can render a tick later than the text.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument();
    });
  });

  it("QUAN-48: the calibrate trigger works end-to-end for a never-calibrated draft assessment, matching GET /calibration independently", async () => {
    const user = await seedRegisteredUser("calibrate-trigger");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => expect(screen.getByText("Not yet calibrated")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument());

    await rtlUser.click(screen.getByRole("button", { name: "Calibrate" }));
    await waitFor(() => expect(screen.getByText("Run calibration?")).toBeInTheDocument());
    expect(
      screen.getByText(
        "This calculates the assessment's calibrated FAIR values from the answered questionnaire. Any control not answered defaults to Not Implemented."
      )
    ).toBeInTheDocument();

    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
    // The page transitioned into the real CalibrationResult/ReviewDecisionPanel
    // view -- not just a status flip.
    expect(screen.getByRole("button", { name: "Approve assessment" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Calibrate" })).not.toBeInTheDocument();

    const { data: independent } = await apiClient.get(`/api/assessments/${assessmentId}/calibration`, {
      headers: { Authorization: `Bearer ${user.token}` },
    });
    expect(independent.status).toBe("calibrated");
    expect(independent.scenarios.length).toBeGreaterThan(0);
  });

  it("QUAN-48: the calibrate trigger also works for a draft assessment with prior questionnaire answers already saved", async () => {
    const user = await seedRegisteredUser("calibrate-answered");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedAnsweredDraftAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => expect(screen.getByText("Not yet calibrated")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument());
    await rtlUser.click(screen.getByRole("button", { name: "Calibrate" }));
    await waitFor(() => expect(screen.getByText("Run calibration?")).toBeInTheDocument());
    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
  });

  it("QUAN-48: shows a working recalibration trigger for a rejected-back-to-draft assessment", async () => {
    const user = await seedRegisteredUser("recalibrate");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
    const assessmentId = await seedCalibratedAssessment(user);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    localStorage.setItem("aeg8_token", user.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
    await rtlUser.click(screen.getByRole("button", { name: "Reject assessment" }));
    await rtlUser.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(screen.getByText("Returned to draft")).toBeInTheDocument(), { timeout: 10000 });
    await waitFor(() => expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument(), { timeout: 10000 });

    await rtlUser.click(screen.getByRole("button", { name: "Calibrate" }));
    await waitFor(() => expect(screen.getByText("Run calibration?")).toBeInTheDocument());
    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
    expect(screen.queryByText("Returned to draft")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve assessment" })).toBeInTheDocument();
  }, 15000);

  it("QUAN-45: a real EXECUTIVE member of the SAME organisation is blocked server-side from triggering calibration, via the real invite/accept flow", async () => {
    const admin = await seedRegisteredUser("review-role-admin");
    trackForCleanup(() => teardownOnlyDeleteUser(admin.userId, admin.organisationId));
    const assessmentId = await seedDraftAssessment(admin);
    trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

    const executive = await seedOrgMemberWithRole(admin, "executive");
    trackForCleanup(() => teardownOnlyDeleteUser(executive.userId, executive.organisationId));

    localStorage.setItem("aeg8_token", executive.token);
    const rtlUser = userEvent.setup();
    renderPage(assessmentId);

    await waitFor(() => expect(screen.getByText("Not yet calibrated")).toBeInTheDocument());

    // KNOWN, PRE-EXISTING LIMITATION (CalibrateTriggerPanel.tsx): role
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
    // calibration-status query above -- wait for the role-gated button
    // itself rather than assuming it's already rendered by the time the
    // unrelated query above resolved.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument();
    });
    await rtlUser.click(screen.getByRole("button", { name: "Calibrate" }));
    await waitFor(() => expect(screen.getByText("Run calibration?")).toBeInTheDocument());
    await rtlUser.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(screen.getByText("You don't have access to this.")).toBeInTheDocument());
    // and, critically, no calibration actually ran
    expect(screen.getByText("Not yet calibrated")).toBeInTheDocument();
  });

  it("QUAN-12: still shows a genuine 404 (not the questionnaire link) for a nonexistent assessment id", async () => {
    const user = await seedRegisteredUser("not-found-review");
    trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));

    localStorage.setItem("aeg8_token", user.token);

    renderPage(randomUUID());

    await waitFor(() => {
      expect(screen.getByText("Assessment not found.")).toBeInTheDocument();
    });
    expect(screen.queryByText("Not yet calibrated")).not.toBeInTheDocument();
  });

  describe("QUAN-14 Phase 6: review decision workflow (real HTTP, no mocking)", () => {
    it("shows enabled Approve and Reject buttons for a calibrated assessment", async () => {
      const user = await seedRegisteredUser("review-calibrated");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());

      expect(screen.getByRole("button", { name: "Approve assessment" })).toBeEnabled();
      expect(screen.getByRole("button", { name: "Reject assessment" })).toBeEnabled();
      // QUAN-48: the calibrate trigger only belongs on the two draft
      // states, not here.
      expect(screen.queryByRole("button", { name: "Calibrate" })).not.toBeInTheDocument();
    });

    it("approves a real calibrated assessment end-to-end, trusting the refetched backend status", async () => {
      const user = await seedRegisteredUser("review-approve");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());

      await rtlUser.click(screen.getByRole("button", { name: "Approve assessment" }));

      // Exact confirmation copy.
      expect(screen.getByText("Approve this assessment?")).toBeInTheDocument();
      expect(
        screen.getByText(
          "This will mark the assessment as approved. Once approved, no further review decision can be submitted from this page."
        )
      ).toBeInTheDocument();

      await rtlUser.click(screen.getByRole("button", { name: "Approve" }));

      // Persisted status, from the refetched GET /calibration -- not a
      // locally-assumed value -- drives the next UI state.
      await waitFor(() => expect(screen.getByText(/status: approved/i)).toBeInTheDocument());
      expect(screen.getByText("Approved")).toBeInTheDocument();
      expect(
        screen.getByText("This assessment has already been approved. No further review decision can be submitted from this page.")
      ).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Approve assessment" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Reject assessment" })).not.toBeInTheDocument();
    });

    it("rejects a real calibrated assessment with a note end-to-end, showing the draft banner with retained calibration content", async () => {
      const user = await seedRegisteredUser("review-reject-note");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());

      await rtlUser.click(screen.getByRole("button", { name: "Reject assessment" }));

      expect(screen.getByText("Reject this assessment?")).toBeInTheDocument();
      expect(screen.getByText("This will return the assessment to draft so it can be recalibrated.")).toBeInTheDocument();
      // Optional, not mandatory -- no "required" wording, no asterisk.
      expect(screen.getByText("Reviewer note (optional)")).toBeInTheDocument();
      expect(
        screen.getByText("Optional, but recommended: briefly explain what needs to be reviewed or recalibrated.")
      ).toBeInTheDocument();

      await rtlUser.type(screen.getByLabelText("Reviewer note (optional)"), "Numbers look off, please recheck.");
      await rtlUser.click(screen.getByRole("button", { name: "Reject" }));

      await waitFor(() => expect(screen.getByText(/status: draft/i)).toBeInTheDocument());
      expect(screen.getByText("Returned to draft")).toBeInTheDocument();
      expect(
        screen.getByText(
          "This assessment was rejected and returned to draft. The values below reflect the calibration that was reviewed and are not yet updated. Recalibration is required before this assessment can be reviewed again."
        )
      ).toBeInTheDocument();
      // Retained, not hidden -- the stale calibration content is still there.
      expect(screen.getByRole("heading", { level: 3, name: "Ransomware / destructive malware" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Approve assessment" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Reject assessment" })).not.toBeInTheDocument();
    });

    it("succeeds rejecting with NO note -- the frontend must not invent a requirement the backend doesn't have", async () => {
      const user = await seedRegisteredUser("review-reject-empty");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Reject assessment" }));
      // No note typed at all.
      await rtlUser.click(screen.getByRole("button", { name: "Reject" }));

      await waitFor(() => expect(screen.getByText(/status: draft/i)).toBeInTheDocument());
      expect(screen.getByText("Returned to draft")).toBeInTheDocument();
    });

    it("shows the approved state and no review controls for a real already-approved assessment on fresh load", async () => {
      const user = await seedRegisteredUser("review-preapproved");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedApprovedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: approved/i)).toBeInTheDocument());
      expect(screen.getByText("Approved")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Approve assessment" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Reject assessment" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Calibrate" })).not.toBeInTheDocument();
    });

    it("prevents a duplicate submission -- a second click while the first request is in flight sends only one POST", async () => {
      const user = await seedRegisteredUser("review-double-submit");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Approve assessment" }));

      const postSpy = vi.spyOn(apiClient, "post");
      const confirmButton = screen.getByRole("button", { name: "Approve" });

      await rtlUser.click(confirmButton);
      // The button must already be disabled before a second click could
      // fire a second request -- a real disabled <button> won't dispatch
      // a click at all, matching real browser behaviour.
      expect(confirmButton).toBeDisabled();
      await rtlUser.click(confirmButton);

      await waitFor(() => expect(screen.getByText(/status: approved/i)).toBeInTheDocument());
      const reviewPostCalls = postSpy.mock.calls.filter(([url]) => String(url).includes("/reviews"));
      expect(reviewPostCalls).toHaveLength(1);
      postSpy.mockRestore();
    });

    it("surfaces a real 409 via the existing classifyApiError/ErrorState, without locally changing the displayed status", async () => {
      // Simulates a second reviewer: the assessment is approved directly
      // via a real HTTP call while this page still shows the (now stale)
      // "calibrated" state with enabled buttons -- a genuine race, not a
      // contrived 409.
      const user = await seedRegisteredUser("review-409");
      trackForCleanup(() => teardownOnlyDeleteUser(user.userId, user.organisationId));
      const assessmentId = await seedCalibratedAssessment(user);
      trackForCleanup(() => teardownOnlyDeleteAssessment(assessmentId));

      localStorage.setItem("aeg8_token", user.token);
      const rtlUser = userEvent.setup();
      renderPage(assessmentId);

      await waitFor(() => expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument());
      await rtlUser.click(screen.getByRole("button", { name: "Approve assessment" }));

      // The "other reviewer" approves it first, for real, out of band.
      await apiClient.post(
        `/api/assessments/${assessmentId}/reviews`,
        { status: "approved", notes: null },
        { headers: { Authorization: `Bearer ${user.token}` } }
      );

      await rtlUser.click(screen.getByRole("button", { name: "Approve" }));

      // ErrorState's CONFLICT branch renders the backend's own detail text
      // when present (see components/QueryState.tsx), not a generic
      // fallback -- the real 409 detail names the actual current status.
      await waitFor(() => {
        expect(screen.getByText(/has status 'approved', not 'calibrated'/)).toBeInTheDocument();
      });
      // No custom mutation-error component -- this is Phase 1's ErrorState,
      // reused exactly, and the page's own displayed status is untouched
      // (still shows "calibrated" -- the stale value this render started
      // with -- since the failed mutation never locally changed anything).
      expect(screen.getByText(/status: calibrated/i)).toBeInTheDocument();
    });
  });
});
