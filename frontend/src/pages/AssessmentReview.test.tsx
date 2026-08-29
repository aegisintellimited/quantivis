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
