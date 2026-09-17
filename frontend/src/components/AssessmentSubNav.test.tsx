import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as assessmentsApi from "../api/assessments";
import { AssessmentSubNav } from "./AssessmentSubNav";

vi.mock("../api/assessments", async () => {
  const actual = await vi.importActual<typeof import("../api/assessments")>("../api/assessments");
  return {
    ...actual,
    fetchAssessment: vi.fn(),
    fetchAssessmentDetail: vi.fn(),
  };
});

function renderSubNav(assessmentId: string, initialRoute: string = `/assessments/${assessmentId}/results`) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <AssessmentSubNav assessmentId={assessmentId} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("AssessmentSubNav (QUAN-69.3 / QUAN-69.5)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders nothing if assessmentId is empty", () => {
    const { container } = renderSubNav("");
    expect(container.firstChild).toBeNull();
  });

  it("renders contextual navigation tabs in draft status with downstream links disabled", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-draft-1",
      status: "draft",
    });

    renderSubNav("asm-draft-1", "/assessments/asm-draft-1/questionnaire");

    await waitFor(() => {
      expect(screen.getByText("Questionnaire")).toBeInTheDocument();
      expect(screen.getByText("Review Gate")).toBeInTheDocument();
    });

    expect(screen.getByText("DRAFT")).toBeInTheDocument();

    // Active enabled tab is a link
    expect(screen.getByRole("link", { name: /Questionnaire/i })).toBeInTheDocument();

    // In draft, downstream tabs are rendered as disabled non-links
    expect(screen.queryByRole("link", { name: /Results & Value/i })).not.toBeInTheDocument();
    expect(screen.getByText("Results & Value")).toBeInTheDocument();

    expect(screen.queryByRole("link", { name: /Executive Report/i })).not.toBeInTheDocument();
    expect(screen.getByText("Executive Report")).toBeInTheDocument();
  });

  it("enables all tabs when assessment status is approved", async () => {
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-app-1",
      status: "approved",
    });

    renderSubNav("asm-app-1", "/assessments/asm-app-1/results");

    await waitFor(() => {
      expect(screen.getByText("APPROVED")).toBeInTheDocument();
    });

    // In approved, tabs should be enabled links
    const resultsLink = screen.getByRole("link", { name: /Results & Value/i });
    expect(resultsLink).toHaveAttribute("href", "/assessments/asm-app-1/results");

    const execLink = screen.getByRole("link", { name: /Executive Report/i });
    expect(execLink).toHaveAttribute("href", "/assessments/asm-app-1/executive-summary");

    const investmentsLink = screen.getByRole("link", { name: /Investments/i });
    expect(investmentsLink).toHaveAttribute("href", "/assessments/asm-app-1/investments");
  });

  it("opens the AssessmentProfileDrawer when Profile & Cyber Budget button is clicked", async () => {
    const user = userEvent.setup();
    vi.mocked(assessmentsApi.fetchAssessment).mockResolvedValue({
      id: "asm-prof-1",
      status: "approved",
    });
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockResolvedValue({
      id: "asm-prof-1",
      organisation_id: "org-1",
      knowledge_base_version_id: "kb-1",
      status: "approved",
      annual_cyber_budget: 150000000,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    renderSubNav("asm-prof-1", "/assessments/asm-prof-1/results");

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Profile & Cyber Budget/i })).toBeInTheDocument();
    });

    const profileButton = screen.getByRole("button", { name: /Profile & Cyber Budget/i });
    await user.click(profileButton);

    await waitFor(() => {
      expect(screen.getByText("Assessment Profile & Cyber Budget")).toBeInTheDocument();
    });
  });
});
