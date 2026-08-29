import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ContributingRuleOut } from "../api/assessments";
import { ContributingRule } from "./ContributingRule";

/**
 * QUAN-14 Phase 4: pure unit tests (synthetic props, no network) pinning
 * down the exact, non-negotiable badge wording for both answer_source
 * and basis states -- independent of whatever real data happens to
 * exist, since the real seeded fixtures can only ever produce
 * defaulted_unanswered (there is no HTTP endpoint to submit an explicit
 * control answer yet -- an accepted, explicitly-logged gap).
 */

function makeRule(overrides: Partial<ContributingRuleOut> = {}): ContributingRuleOut {
  return {
    fair_mapping_rule_id: "11111111-1111-1111-1111-111111111111",
    control_code: "edr",
    maturity_level: "advanced",
    adjustment_value: 0.45,
    basis: "cited_research",
    rationale: "Baseline: >200-day dwell time cohort, Primary Loss Magnitude unadjusted.",
    source_citation: "docs/fair_mapping_rules_final_v2.md",
    answer_source: "explicit",
    ...overrides,
  };
}

describe("ContributingRule -- auditable core", () => {
  it("shows control_code, maturity_level, and adjustment_value immediately, without expanding", () => {
    render(<ContributingRule rule={makeRule()} />);
    expect(screen.getByText("edr")).toBeInTheDocument();
    expect(screen.getByText("Advanced")).toBeInTheDocument();
    expect(screen.getByText("x0.45")).toBeInTheDocument();
  });

  it("title-cases maturity_level for display", () => {
    render(<ContributingRule rule={makeRule({ maturity_level: "not_implemented" })} />);
    expect(screen.getByText("Not Implemented")).toBeInTheDocument();
  });

  it("does not show rationale or source_citation before the toggle is used", () => {
    render(<ContributingRule rule={makeRule()} />);
    expect(screen.queryByText(/dwell time cohort/)).not.toBeInTheDocument();
    expect(screen.queryByText("docs/fair_mapping_rules_final_v2.md")).not.toBeInTheDocument();
  });

  it("uses a real, keyboard-operable button for the expand toggle, with aria-expanded", () => {
    render(<ContributingRule rule={makeRule()} />);
    const toggle = screen.getByRole("button", { name: "Show rationale & source" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("reveals rationale and source_citation exactly as supplied when expanded", async () => {
    const user = userEvent.setup();
    render(<ContributingRule rule={makeRule()} />);
    await user.click(screen.getByRole("button", { name: "Show rationale & source" }));
    expect(screen.getByText("Baseline: >200-day dwell time cohort, Primary Loss Magnitude unadjusted.")).toBeInTheDocument();
    expect(screen.getByText("docs/fair_mapping_rules_final_v2.md")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hide rationale & source" })).toHaveAttribute("aria-expanded", "true");
  });
});

describe("ContributingRule -- answer_source badge", () => {
  it("labels an explicit answer as 'Answered'", () => {
    render(<ContributingRule rule={makeRule({ answer_source: "explicit" })} />);
    expect(screen.getByText("Answered")).toBeInTheDocument();
  });

  it("labels a defaulted-unanswered control as 'Not answered (defaulted)', clearly distinct from 'Answered'", () => {
    render(<ContributingRule rule={makeRule({ answer_source: "defaulted_unanswered" })} />);
    expect(screen.getByText("Not answered (defaulted)")).toBeInTheDocument();
    expect(screen.queryByText("Answered")).not.toBeInTheDocument();
  });

  it("gives both answer_source states identical styling -- neither is alarm/red-colored", () => {
    const explicitRender = render(<ContributingRule rule={makeRule({ answer_source: "explicit" })} />);
    const explicitBadge = screen.getByText("Answered").closest("span");
    const explicitClassName = explicitBadge?.className;
    explicitRender.unmount();

    render(<ContributingRule rule={makeRule({ answer_source: "defaulted_unanswered" })} />);
    const defaultedBadge = screen.getByText("Not answered (defaulted)").closest("span");

    expect(explicitClassName).toBe(defaultedBadge?.className);
    expect(explicitClassName ?? "").not.toMatch(/red|amber|yellow|warn|alarm/i);
    expect(defaultedBadge?.className ?? "").not.toMatch(/red|amber|yellow|warn|alarm/i);
  });
});

describe("ContributingRule -- basis badge", () => {
  it("labels cited_research as 'Evidence: Cited research'", () => {
    render(<ContributingRule rule={makeRule({ basis: "cited_research" })} />);
    expect(screen.getByText("Evidence: Cited research")).toBeInTheDocument();
  });

  it("labels modelling_judgment as 'Evidence: Quantivis judgment'", () => {
    render(<ContributingRule rule={makeRule({ basis: "modelling_judgment" })} />);
    expect(screen.getByText("Evidence: Quantivis judgment")).toBeInTheDocument();
  });

  it("gives cited_research and modelling_judgment equal visual weight -- identical styling, neither styled as inferior", () => {
    const citedRender = render(<ContributingRule rule={makeRule({ basis: "cited_research" })} />);
    const citedBadge = screen.getByText("Evidence: Cited research").closest("span");
    const citedClassName = citedBadge?.className;
    citedRender.unmount();

    render(<ContributingRule rule={makeRule({ basis: "modelling_judgment" })} />);
    const judgmentBadge = screen.getByText("Evidence: Quantivis judgment").closest("span");

    expect(citedClassName).toBe(judgmentBadge?.className);
    expect(citedClassName ?? "").not.toMatch(/red|amber|yellow|warn|inferior/i);
    expect(judgmentBadge?.className ?? "").not.toMatch(/red|amber|yellow|warn|inferior/i);
  });
});
