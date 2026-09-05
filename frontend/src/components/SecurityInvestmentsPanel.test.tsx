import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../context/AuthContext", () => ({
  useAuth: vi.fn(),
}));

vi.mock("../api/investments", async () => {
  const actual = await vi.importActual<typeof import("../api/investments")>("../api/investments");
  return {
    ...actual,
    fetchInvestments: vi.fn(),
    createInvestment: vi.fn(),
    updateInvestment: vi.fn(),
    deleteInvestment: vi.fn(),
  };
});

import * as investmentsApi from "../api/investments";
import type { SecurityInvestmentOut } from "../api/investments";
import { useAuth } from "../context/AuthContext";
import { SecurityInvestmentsPanel } from "./SecurityInvestmentsPanel";

function mockRole(role: "risk_analyst" | "ciso" | "executive" | "administrator") {
  vi.mocked(useAuth).mockReturnValue({
    token: "fake-token",
    isLoading: false,
    setToken: vi.fn(),
    logout: vi.fn(),
    currentUser: {
      user: { id: "u1", email: "user@test.com", full_name: "Security Lead", is_active: true, created_at: "" },
      memberships: [{ organisation: { id: "o1", name: "Apex Org", industry: null, country: null, created_at: "" }, role }],
    },
  });
}

const mockInvestments: SecurityInvestmentOut[] = [
  {
    id: "inv-1",
    assessment_id: "a1",
    name: "CrowdStrike Falcon EDR",
    category: "product_licence",
    cost_type: "OPEX",
    amount: 15000000,
    currency: "NGN",
    period_start: "2026-01-01",
    period_end: "2026-12-31",
    amortisation_years: null,
    control_code: "edr",
    is_reference_cost: false,
    notes: "Enterprise annual subscription",
    created_by: "u1",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: "inv-2",
    assessment_id: "a1",
    name: "Immutable Backup Hardware Appliance",
    category: "infrastructure",
    cost_type: "CAPEX",
    amount: 45000000,
    currency: "NGN",
    period_start: "2026-02-01",
    period_end: null,
    amortisation_years: 3,
    control_code: "offline_immutable_backups",
    is_reference_cost: true,
    notes: "Industry benchmark estimate",
    created_by: "u1",
    created_at: "2026-02-01T00:00:00Z",
    updated_at: "2026-02-01T00:00:00Z",
  },
];

function renderPanel(assessmentId = "a1") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SecurityInvestmentsPanel assessmentId={assessmentId} />
    </QueryClientProvider>
  );
}

describe("SecurityInvestmentsPanel (QUAN-54)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders empty state when no investments exist", async () => {
    mockRole("ciso");
    vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue([]);

    renderPanel();

    await waitFor(() => {
      expect(screen.getByText("No security investments recorded yet")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "+ Add Investment" })).toBeInTheDocument();
  });

  it("renders investment items with OPEX/CAPEX and Reference Cost distinction", async () => {
    mockRole("ciso");
    vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue(mockInvestments);

    renderPanel();

    await waitFor(() => {
      expect(screen.getByText("CrowdStrike Falcon EDR")).toBeInTheDocument();
    });

    // Name & category
    expect(screen.getByText("CrowdStrike Falcon EDR")).toBeInTheDocument();
    expect(screen.getByText("Immutable Backup Hardware Appliance")).toBeInTheDocument();

    // Cost type badges
    expect(screen.getByText("OPEX")).toBeInTheDocument();
    expect(screen.getByText("CAPEX")).toBeInTheDocument();

    // Reference vs Actual badges
    expect(screen.getByText("Actual Spend")).toBeInTheDocument();
    expect(screen.getByText("Reference Cost")).toBeInTheDocument();

    // Summary headers
    expect(screen.getByText("Verified Actual Spend")).toBeInTheDocument();
    expect(screen.getAllByText("Reference / Benchmark Cost").length).toBeGreaterThan(0);
    expect(screen.getByText("Portfolio Structure")).toBeInTheDocument();
  });

  it("restricts mutation buttons (Add, Edit, Delete) for read-only roles (risk_analyst, executive)", async () => {
    mockRole("risk_analyst");
    vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue(mockInvestments);

    renderPanel();

    await waitFor(() => {
      expect(screen.getByText("CrowdStrike Falcon EDR")).toBeInTheDocument();
    });

    // Should NOT see Add button
    expect(screen.queryByRole("button", { name: "+ Add Investment" })).not.toBeInTheDocument();

    // Should NOT see Edit or Delete buttons
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("opens modal and calls createInvestment on submission", async () => {
    mockRole("administrator");
    vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue([]);
    vi.mocked(investmentsApi.createInvestment).mockResolvedValue({
      ...mockInvestments[0],
      id: "inv-new",
      name: "New Security Gateway",
    });

    const user = userEvent.setup();
    renderPanel();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "+ Add Investment" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "+ Add Investment" }));

    expect(screen.getByText("Add Security Investment")).toBeInTheDocument();

    // Fill form
    await user.type(screen.getByPlaceholderText(/e\.g\. Enterprise EDR/i), "New Security Gateway");
    await user.type(screen.getByPlaceholderText("e.g. 50000000"), "25000000");
    await user.type(screen.getByLabelText(/Period Start \*/i), "2026-01-01");
    await user.type(screen.getByLabelText(/Period End \*/i), "2026-12-31");

    await user.click(screen.getByRole("button", { name: "Add Investment" }));

    await waitFor(() => {
      expect(investmentsApi.createInvestment).toHaveBeenCalledTimes(1);
    });

    expect(investmentsApi.createInvestment).toHaveBeenCalledWith(
      "a1",
      expect.objectContaining({
        name: "New Security Gateway",
        amount: 25000000,
        cost_type: "OPEX",
        currency: "NGN",
        period_start: "2026-01-01",
        period_end: "2026-12-31",
      })
    );
  });

  it("triggers confirmation dialog and calls deleteInvestment when confirmed", async () => {
    mockRole("ciso");
    vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue([mockInvestments[0]]);
    vi.mocked(investmentsApi.deleteInvestment).mockResolvedValue(undefined);

    const user = userEvent.setup();
    renderPanel();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Delete" }));

    expect(screen.getByText("Delete Security Investment?")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete Investment" }));

    await waitFor(() => {
      expect(investmentsApi.deleteInvestment).toHaveBeenCalledWith("a1", "inv-1");
    });
  });
});
