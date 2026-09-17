import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AssessmentDetailOut } from "../api/assessments";
import * as assessmentsApi from "../api/assessments";
import { AssessmentProfileDrawer } from "./AssessmentProfileDrawer";

vi.mock("../api/assessments", async () => {
  const actual = await vi.importActual<typeof import("../api/assessments")>("../api/assessments");
  return {
    ...actual,
    fetchAssessmentDetail: vi.fn(),
    updateAssessment: vi.fn(),
  };
});

const mockDraftDetail: AssessmentDetailOut = {
  id: "asm-123",
  organisation_id: "org-1",
  knowledge_base_version_id: "kb-1",
  status: "draft",
  industry: "Financial Services",
  country: "Nigeria",
  annual_revenue: 5000000000,
  employees: 1200,
  customer_count: 350000,
  avg_revenue_per_day: 13700000,
  max_tolerable_outage_hours: 4,
  annual_cyber_budget: 150000000,
  business_units: "Retail, Corporate, Treasury",
  cloud_providers: "AWS, Azure",
  critical_applications: "Core Banking, Mobile App",
  critical_third_parties: "Interswitch, NIBSS",
  regulatory_frameworks: "CBN Cybersecurity Guidelines, NDPR",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-02T00:00:00Z",
  reviewed_by_name: null,
  reviewed_at: null,
};

const mockApprovedDetail: AssessmentDetailOut = {
  ...mockDraftDetail,
  status: "approved",
  reviewed_by_name: "CISO User",
  reviewed_at: "2026-01-10T12:00:00Z",
};

function renderDrawer(props: { assessmentId?: string; isOpen?: boolean; onClose?: () => void }) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  const onClose = props.onClose ?? vi.fn();
  const assessmentId = props.assessmentId ?? "asm-123";
  const isOpen = props.isOpen !== undefined ? props.isOpen : true;

  const result = render(
    <QueryClientProvider client={queryClient}>
      <AssessmentProfileDrawer assessmentId={assessmentId} isOpen={isOpen} onClose={onClose} />
    </QueryClientProvider>
  );

  return { ...result, onClose, queryClient };
}

describe("AssessmentProfileDrawer (QUAN-67.3 / QUAN-67.4)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not render when isOpen is false", () => {
    renderDrawer({ isOpen: false });
    expect(screen.queryByText("Assessment Profile & Cyber Budget")).not.toBeInTheDocument();
  });

  it("renders and displays loading state while fetching detail", async () => {
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockReturnValue(new Promise(() => {}));
    renderDrawer({ isOpen: true });

    expect(screen.getByText("Assessment Profile & Cyber Budget")).toBeInTheDocument();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("renders draft assessment data with Group B operational scale fields editable", async () => {
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockResolvedValue(mockDraftDetail);
    renderDrawer({ isOpen: true });

    await waitFor(() => {
      expect(screen.getByDisplayValue("150000000")).toBeInTheDocument();
    });

    const revenueInput = screen.getByDisplayValue("5000000000") as HTMLInputElement;
    const employeesInput = screen.getByDisplayValue("1200") as HTMLInputElement;

    expect(revenueInput).not.toBeDisabled();
    expect(employeesInput).not.toBeDisabled();
    expect(screen.getByText("Editable (DRAFT)")).toBeInTheDocument();
  });

  it("locks Group B operational scale fields when assessment status is approved", async () => {
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockResolvedValue(mockApprovedDetail);
    renderDrawer({ isOpen: true });

    await waitFor(() => {
      expect(screen.getByText(/Locked after Approval/i)).toBeInTheDocument();
    });

    const revenueInput = screen.getByDisplayValue("5000000000") as HTMLInputElement;
    const employeesInput = screen.getByDisplayValue("1200") as HTMLInputElement;
    const budgetInput = screen.getByDisplayValue("150000000") as HTMLInputElement;

    // Group B locked
    expect(revenueInput).toBeDisabled();
    expect(employeesInput).toBeDisabled();

    // Group A (Cyber Budget) remains editable
    expect(budgetInput).not.toBeDisabled();
  });

  it("submits budget update and closes drawer on success", async () => {
    const user = userEvent.setup();
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockResolvedValue(mockApprovedDetail);
    vi.mocked(assessmentsApi.updateAssessment).mockResolvedValue({
      ...mockApprovedDetail,
      annual_cyber_budget: 180000000,
    });

    const { onClose } = renderDrawer({ isOpen: true });

    await waitFor(() => {
      expect(screen.getByDisplayValue("150000000")).toBeInTheDocument();
    });

    const budgetInput = screen.getByDisplayValue("150000000");
    await user.clear(budgetInput);
    await user.type(budgetInput, "180000000");

    const saveButton = screen.getByRole("button", { name: /Save Changes/i });
    await user.click(saveButton);

    await waitFor(() => {
      expect(assessmentsApi.updateAssessment).toHaveBeenCalledWith(
        "asm-123",
        expect.objectContaining({
          annual_cyber_budget: 180000000,
        })
      );
      expect(onClose).toHaveBeenCalled();
    });
  });

  it("displays server error message when update fails with 409 Conflict", async () => {
    const user = userEvent.setup();
    vi.mocked(assessmentsApi.fetchAssessmentDetail).mockResolvedValue(mockDraftDetail);
    vi.mocked(assessmentsApi.updateAssessment).mockRejectedValue({
      response: {
        status: 409,
        data: {
          detail: "Cannot update operational scale fields: assessment calibration has already been approved.",
        },
      },
    });

    renderDrawer({ isOpen: true });

    await waitFor(() => {
      expect(screen.getByDisplayValue("150000000")).toBeInTheDocument();
    });

    const saveButton = screen.getByRole("button", { name: /Save Changes/i });
    await user.click(saveButton);

    await waitFor(() => {
      expect(
        screen.getByText(/Cannot update operational scale fields: assessment calibration has already been approved./i)
      ).toBeInTheDocument();
    });
  });
});
