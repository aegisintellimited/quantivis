import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { ControlOut } from "../../api/questionnaire";
import { ProposalBuilder, ProposalItemState } from "./ProposalBuilder";

const mockControls: ControlOut[] = [
  {
    code: "pam",
    name: "Privileged Access Management",
    description: "Manage privileged accounts",
    category: "Access Control",
    current_maturity_level: "basic",
    tiers: [],
  },
  {
    code: "mfa",
    name: "Multi-Factor Authentication",
    description: "MFA on accounts",
    category: "Access Control",
    current_maturity_level: "not_implemented",
    tiers: [],
  },
  {
    code: "edr",
    name: "Endpoint Detection and Response",
    description: "EDR agents",
    category: "Endpoint Security",
    current_maturity_level: "intermediate",
    tiers: [],
  },
];

function ControlledProposalBuilder(props: {
  initialProposed?: ProposalItemState[];
  onEvaluate?: () => void;
  isEvaluating?: boolean;
  evaluationError?: string | null;
}) {
  const [proposed, setProposed] = useState<ProposalItemState[]>(props.initialProposed || []);
  return (
    <ProposalBuilder
      availableControls={mockControls}
      proposedControls={proposed}
      onProposedControlsChange={setProposed}
      onEvaluate={props.onEvaluate || vi.fn()}
      isEvaluating={props.isEvaluating || false}
      evaluationError={props.evaluationError}
    />
  );
}

describe("QUAN-65 Slice 65.4: ProposalBuilder", () => {
  it("renders empty proposal state and disables Evaluate button", () => {
    render(<ControlledProposalBuilder initialProposed={[]} />);

    expect(screen.getByTestId("empty-proposal-state")).toBeInTheDocument();
    expect(screen.getByTestId("proposal-mode-badge")).toHaveTextContent("No Controls Selected");

    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    expect(evalBtn).toBeDisabled();
  });

  it("adds a control to the proposal when selected", async () => {
    const user = userEvent.setup();
    render(<ControlledProposalBuilder initialProposed={[]} />);

    const select = screen.getByTestId("select-add-control");
    await user.selectOptions(select, "pam");

    const addBtn = screen.getByTestId("btn-add-control");
    expect(addBtn).toBeEnabled();
    await user.click(addBtn);

    expect(screen.queryByTestId("empty-proposal-state")).not.toBeInTheDocument();
    expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    expect(screen.getByTestId("proposal-mode-badge")).toHaveTextContent("Single-Control Screening");
    expect(screen.getByTestId("input-amortisation-pam")).toHaveValue(null);
    expect(screen.getByTestId("input-amortisation-pam")).toHaveAttribute("placeholder", "e.g. 3");

    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    expect(evalBtn).toBeEnabled();
  });

  it("adjusts target maturity level and candidate costs with provenance", async () => {
    const user = userEvent.setup();
    const initialItem: ProposalItemState = {
      control_code: "pam",
      control_name: "Privileged Access Management",
      current_maturity_level: "basic",
      proposed_maturity_level: "intermediate",
      include_capex: true,
      capex_amount: "",
      amortisation_years: "",
      capex_source_type: "CUSTOMER_OVERRIDE",
      capex_source_reference: "",
      capex_override_reason: "",
      include_opex: false,
      opex_amount: "",
      opex_source_type: "CUSTOMER_OVERRIDE",
      opex_source_reference: "",
      opex_override_reason: "",
      currency: "NGN",
    };

    render(<ControlledProposalBuilder initialProposed={[initialItem]} />);

    // Change target maturity to advanced
    const maturitySelect = screen.getByTestId("select-maturity-pam");
    await user.selectOptions(maturitySelect, "advanced");
    expect(maturitySelect).toHaveValue("advanced");

    // Enter CAPEX amount
    const capexInput = screen.getByTestId("input-capex-pam");
    await user.type(capexInput, "12000000");
    expect(capexInput).toHaveValue(12000000);

    // Enter amortisation years
    const amortInput = screen.getByTestId("input-amortisation-pam");
    await user.clear(amortInput);
    await user.type(amortInput, "3");
    expect(amortInput).toHaveValue(3);

    // Select provenance
    const provenanceSelect = screen.getByTestId("select-provenance-pam");
    await user.selectOptions(provenanceSelect, "VENDOR_QUOTE");
    expect(provenanceSelect).toHaveValue("VENDOR_QUOTE");

    // Enter reference
    const refInput = screen.getByTestId("input-reference-pam");
    await user.type(refInput, "CyberArk-2026-Q3");
    expect(refInput).toHaveValue("CyberArk-2026-Q3");
  });

  it("removes a control from the proposal", async () => {
    const user = userEvent.setup();
    const initialItem: ProposalItemState = {
      control_code: "pam",
      control_name: "Privileged Access Management",
      current_maturity_level: "basic",
      proposed_maturity_level: "advanced",
      include_capex: true,
      capex_amount: "5000000",
      amortisation_years: 1,
      capex_source_type: "CUSTOMER_OVERRIDE",
      capex_source_reference: "",
      capex_override_reason: "",
      include_opex: false,
      opex_amount: "",
      opex_source_type: "CUSTOMER_OVERRIDE",
      opex_source_reference: "",
      opex_override_reason: "",
      currency: "NGN",
    };

    render(<ControlledProposalBuilder initialProposed={[initialItem]} />);

    expect(screen.getByTestId("proposed-control-pam")).toBeInTheDocument();
    const removeBtn = screen.getByTestId("btn-remove-pam");
    await user.click(removeBtn);

    expect(screen.queryByTestId("proposed-control-pam")).not.toBeInTheDocument();
    expect(screen.getByTestId("empty-proposal-state")).toBeInTheDocument();
  });

  it("shows portfolio mode badge when multiple controls are added", () => {
    const items: ProposalItemState[] = [
      {
        control_code: "pam",
        control_name: "Privileged Access Management",
        current_maturity_level: "basic",
        proposed_maturity_level: "advanced",
        include_capex: true,
        capex_amount: "5000000",
        amortisation_years: 1,
        capex_source_type: "CUSTOMER_OVERRIDE",
        capex_source_reference: "",
        capex_override_reason: "",
        include_opex: false,
        opex_amount: "",
        opex_source_type: "CUSTOMER_OVERRIDE",
        opex_source_reference: "",
        opex_override_reason: "",
        currency: "NGN",
      },
      {
        control_code: "mfa",
        control_name: "Multi-Factor Authentication",
        current_maturity_level: "not_implemented",
        proposed_maturity_level: "intermediate",
        include_capex: true,
        capex_amount: "2000000",
        amortisation_years: 1,
        capex_source_type: "CUSTOMER_OVERRIDE",
        capex_source_reference: "",
        capex_override_reason: "",
        include_opex: false,
        opex_amount: "",
        opex_source_type: "CUSTOMER_OVERRIDE",
        opex_source_reference: "",
        opex_override_reason: "",
        currency: "NGN",
      },
    ];

    render(<ControlledProposalBuilder initialProposed={items} />);
    expect(screen.getByTestId("proposal-mode-badge")).toHaveTextContent("Portfolio Analysis (2 Controls)");
  });

  it("calls onEvaluate when Evaluate button is clicked", async () => {
    const user = userEvent.setup();
    const onEvaluate = vi.fn();
    const initialItem: ProposalItemState = {
      control_code: "pam",
      control_name: "Privileged Access Management",
      current_maturity_level: "basic",
      proposed_maturity_level: "advanced",
      include_capex: true,
      capex_amount: "5000000",
      amortisation_years: 1,
      capex_source_type: "CUSTOMER_OVERRIDE",
      capex_source_reference: "",
      capex_override_reason: "",
      include_opex: false,
      opex_amount: "",
      opex_source_type: "CUSTOMER_OVERRIDE",
      opex_source_reference: "",
      opex_override_reason: "",
      currency: "NGN",
    };

    render(<ControlledProposalBuilder initialProposed={[initialItem]} onEvaluate={onEvaluate} />);

    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    await user.click(evalBtn);

    expect(onEvaluate).toHaveBeenCalledTimes(1);
  });

  it("disables Evaluate button and shows spinner while isEvaluating is true", () => {
    const initialItem: ProposalItemState = {
      control_code: "pam",
      control_name: "Privileged Access Management",
      current_maturity_level: "basic",
      proposed_maturity_level: "advanced",
      include_capex: true,
      capex_amount: "5000000",
      amortisation_years: 1,
      capex_source_type: "CUSTOMER_OVERRIDE",
      capex_source_reference: "",
      capex_override_reason: "",
      include_opex: false,
      opex_amount: "",
      opex_source_type: "CUSTOMER_OVERRIDE",
      opex_source_reference: "",
      opex_override_reason: "",
      currency: "NGN",
    };

    render(<ControlledProposalBuilder initialProposed={[initialItem]} isEvaluating={true} />);

    const evalBtn = screen.getByTestId("btn-evaluate-proposal");
    expect(evalBtn).toBeDisabled();
    expect(screen.getByText(/Evaluating Monte Carlo Simulation.../i)).toBeInTheDocument();
  });

  it("renders evaluation error message when provided", () => {
    render(
      <ControlledProposalBuilder
        initialProposed={[]}
        evaluationError="Approved assessment required. Assessment status is 'draft.'"
      />
    );

    expect(screen.getByTestId("evaluation-error-banner")).toHaveTextContent(
      "Approved assessment required. Assessment status is 'draft.'"
    );
  });
});
