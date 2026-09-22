import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AssessmentOut } from "../api/assessments";
import * as assessmentsApi from "../api/assessments";
import type { ControlOut } from "../api/questionnaire";
import * as questionnaireApi from "../api/questionnaire";
import { AssessmentQuestionnairePage } from "./AssessmentQuestionnaire";

vi.mock("../api/assessments", async () => {
  const actual = await vi.importActual<typeof import("../api/assessments")>("../api/assessments");
  return {
    ...actual,
    fetchAssessment: vi.fn(),
  };
});

vi.mock("../api/questionnaire", async () => {
  const actual = await vi.importActual<typeof import("../api/questionnaire")>("../api/questionnaire");
  return {
    ...actual,
    fetchAssessmentControls: vi.fn(),
    submitControlResponses: vi.fn(),
  };
});

const mockControls: ControlOut[] = [
  {
    code: "EDR",
    name: "Endpoint Detection & Response",
    description: "Monitors and mitigates endpoint threats.",
    category: "Detect",
    current_maturity_level: "basic",
    tiers: [
      { level: "not_implemented", description: "No centralized endpoint monitoring." },
      { level: "basic", description: "Standard antivirus with periodic definition updates." },
      { level: "intermediate", description: "Automated behavioral EDR deployed across 80%+ endpoints." },
      { level: "advanced", description: "24/7 managed EDR with automated isolation and threat hunting." },
    ],
  },
  {
    code: "MFA",
    name: "Multi-Factor Authentication",
    description: "Enforces strong authentication across services.",
    category: "Protect",
    current_maturity_level: null,
    tiers: [
      { level: "not_implemented", description: "No MFA in place." },
      { level: "basic", description: "SMS/push-based MFA; legacy authentication protocols still allowed." },
      { level: "intermediate", description: "Organisation-wide MFA, legacy protocols disabled, app-based authenticator." },
      { level: "advanced", description: "FIDO2 hardware security keys or passkeys, no legacy fallback." },
    ],
  },
];

const mockDraftAssessment: AssessmentOut = {
  id: "test-draft-asm-123",
  status: "draft",
};

const mockApprovedAssessment: AssessmentOut = {
  id: "test-approved-asm-456",
  status: "approved",
};

function renderQuestionnaire(assessmentId: string) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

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

describe("AssessmentQuestionnaire v1.0.2 Accessibility & Interaction Regressions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(questionnaireApi.fetchAssessmentControls).mockResolvedValue(mockControls);
    vi.mocked(questionnaireApi.submitControlResponses).mockResolvedValue(mockControls);
  });

  it("1. Full option card click selects the radio", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    const cardLabel = screen.getByTestId("option-EDR-advanced");
    const radio = cardLabel.querySelector("input[type='radio']") as HTMLInputElement;
    expect(radio.checked).toBe(false);

    // Clicking the outer card element
    await user.click(cardLabel);
    expect(radio.checked).toBe(true);
  });

  it("2. Guidance text click selects the radio", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });

    const guidanceText = screen.getByText(
      "Organisation-wide MFA, legacy protocols disabled, app-based authenticator."
    );
    const cardLabel = guidanceText.closest("label")!;
    const radio = cardLabel.querySelector("input[type='radio']") as HTMLInputElement;
    expect(radio.checked).toBe(false);

    // Clicking directly on the guidance text inside the card
    await user.click(guidanceText);
    expect(radio.checked).toBe(true);
  });

  it("3. Option label click selects the radio", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });

    const cardLabel = screen.getByTestId("option-MFA-advanced");
    const labelSpan = cardLabel.querySelector("span.font-medium")!;
    expect(labelSpan.textContent).toBe("Advanced");

    const radio = cardLabel.querySelector("input[type='radio']") as HTMLInputElement;
    expect(radio.checked).toBe(false);

    // Clicking the option label text ("Advanced")
    await user.click(labelSpan);
    expect(radio.checked).toBe(true);
  });

  it("4. Selected state updates correctly with distinct visual indicator", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    const basicCard = screen.getByTestId("option-EDR-basic");
    const intermediateCard = screen.getByTestId("option-EDR-intermediate");

    // EDR initial maturity is "basic"
    expect(basicCard.className).toContain("border-accent");
    expect(intermediateCard.className).not.toContain("border-accent");

    // Select intermediate
    await user.click(intermediateCard);

    expect(intermediateCard.className).toContain("border-accent");
    expect(basicCard.className).not.toContain("border-accent");
  });

  it("5. Keyboard interaction remains functional via Space/Enter key", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Multi-Factor Authentication")).toBeInTheDocument();
    });

    const cardLabel = screen.getByTestId("option-MFA-basic");
    const radio = cardLabel.querySelector("input[type='radio']") as HTMLInputElement;

    radio.focus();
    expect(radio).toHaveFocus();
    expect(radio.checked).toBe(false);

    await user.keyboard(" ");
    expect(radio.checked).toBe(true);
  });

  it("6. Draft assessment allows editing and enables Save answers button", async () => {
    const unselectedControls: ControlOut[] = mockControls.map((c) => ({
      ...c,
      current_maturity_level: null,
    }));
    vi.mocked(questionnaireApi.fetchAssessmentControls).mockResolvedValue(unselectedControls);
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    // Save answers should initially be disabled before any answers are chosen
    const saveButton = screen.getByRole("button", { name: "Save answers" });
    expect(saveButton).toBeDisabled();

    // Select an option
    await user.click(screen.getByTestId("option-EDR-advanced"));

    // Save button becomes enabled
    expect(saveButton).toBeEnabled();
  });

  it("7. Approved assessment is read-only and displays locked banner", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockApprovedAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-approved-asm-456");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    // Locked banner is displayed
    expect(
      screen.getByText("This assessment is approved. Questionnaire answers are locked in read-only mode.")
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();

    // All radio inputs are disabled
    const radios = screen.getAllByRole("radio") as HTMLInputElement[];
    expect(radios.length).toBeGreaterThan(0);
    expect(radios.every((r) => r.disabled)).toBe(true);

    // Initial checked state is preserved
    const basicRadio = screen.getByTestId("option-EDR-basic").querySelector("input[type='radio']") as HTMLInputElement;
    const advancedRadio = screen.getByTestId("option-EDR-advanced").querySelector("input[type='radio']") as HTMLInputElement;
    expect(basicRadio.checked).toBe(true);
    expect(advancedRadio.checked).toBe(false);

    // Attempting to click on an option does not change selection
    await user.click(screen.getByTestId("option-EDR-advanced"));
    expect(basicRadio.checked).toBe(true);
    expect(advancedRadio.checked).toBe(false);
  });

  it("8. Approved assessment does not present an active Save action", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockApprovedAssessment);
    renderQuestionnaire("test-approved-asm-456");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    expect(screen.queryByRole("button", { name: /save/i })).toBeNull();
  });

  it("9. Existing questionnaire persistence remains functional", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue(mockDraftAssessment);
    const user = userEvent.setup();
    renderQuestionnaire("test-draft-asm-123");

    await waitFor(() => {
      expect(screen.getByText("Endpoint Detection & Response")).toBeInTheDocument();
    });

    await user.click(screen.getByTestId("option-EDR-advanced"));

    const saveButton = screen.getByRole("button", { name: "Save answers" });
    await user.click(saveButton);

    expect(questionnaireApi.submitControlResponses).toHaveBeenCalledWith("test-draft-asm-123", [
      { control_code: "EDR", maturity_level: "advanced" },
    ]);

    await waitFor(() => {
      expect(screen.getByText("Answers saved.")).toBeInTheDocument();
    });
  });
});
