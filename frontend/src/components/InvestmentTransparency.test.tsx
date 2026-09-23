import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  calculateAnnualisedInvestment,
  getElapsedDays,
  SecurityInvestmentOut,
} from "../api/investments";
import { formatCompactCurrency } from "../api/investmentAnalysis";
import { useAuth } from "../context/AuthContext";
import { InvestmentDialog } from "./InvestmentDialog";
import { SecurityInvestmentsPanel } from "./SecurityInvestmentsPanel";
import * as investmentsApi from "../api/investments";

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

describe("v1.0.3 Investment Transparency & Annualisation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("Utility calculations", () => {
    it("calculates elapsed days correctly using exclusive end convention", () => {
      // 2026-12-01 to 2026-12-31 is 30 days
      expect(getElapsedDays("2026-12-01", "2026-12-31")).toBe(30);
      // Full year 2026-01-01 to 2027-01-01 is 365 days
      expect(getElapsedDays("2026-01-01", "2027-01-01")).toBe(365);
    });

    it("annualises OPEX using 365.25 / elapsed_days convention", () => {
      const shortOpex = {
        cost_type: "OPEX" as const,
        amount: 400000000,
        period_start: "2026-12-01",
        period_end: "2026-12-31",
      };
      const annualised = calculateAnnualisedInvestment(shortOpex);
      // 400M * 365.25 / 30 = 4,870,000,000
      expect(annualised).toBeCloseTo(4870000000, -5);
    });

    it("annualises CAPEX using amount / amortisation_years", () => {
      const capex = {
        cost_type: "CAPEX" as const,
        amount: 150000000,
        period_start: "2026-01-01",
        amortisation_years: 3,
      };
      expect(calculateAnnualisedInvestment(capex)).toBe(50000000);
    });

    it("formats compact currency accurately with symbols and suffixes", () => {
      expect(formatCompactCurrency(135609334969, "NGN")).toBe("₦135.61B");
      expect(formatCompactCurrency(4870000000, "NGN")).toBe("₦4.87B");
      expect(formatCompactCurrency(400000000, "NGN")).toBe("₦400.00M");
      expect(formatCompactCurrency(15000, "NGN")).toBe("₦15.00K");
      expect(formatCompactCurrency(null, "NGN")).toBe("—");
    });
  });

  describe("InvestmentDialog live calculation and warning", () => {
    it("displays live annualised run-rate and short period warning when period < 90 days", async () => {
      const user = userEvent.setup();
      const onSave = vi.fn();
      const onClose = vi.fn();

      render(
        <InvestmentDialog
          open={true}
          isSaving={false}
          initialData={null}
          onSave={onSave}
          onClose={onClose}
        />
      );

      // Enter 400M
      const amountInput = screen.getByPlaceholderText("e.g. 50000000");
      await user.type(amountInput, "400000000");

      // Enter 30 days period: 2026-12-01 to 2026-12-31
      const startInput = screen.getByLabelText(/Period Start \*/i);
      const endInput = screen.getByLabelText(/Period End \*/i);
      fireEvent.change(startInput, { target: { value: "2026-12-01" } });
      fireEvent.change(endInput, { target: { value: "2026-12-31" } });

      // Verify live preview and warning
      await waitFor(() => {
        expect(screen.getByText(/Annualised Run-Rate Calculation Preview/i)).toBeInTheDocument();
        expect(screen.getByText(/Short investment period/i)).toBeInTheDocument();
        expect(screen.getAllByText(/30 days/i).length).toBeGreaterThanOrEqual(1);
      });
    });

    it("does not show short period warning when period is a full year (>= 90 days)", async () => {
      const user = userEvent.setup();
      const onSave = vi.fn();
      const onClose = vi.fn();

      render(
        <InvestmentDialog
          open={true}
          isSaving={false}
          initialData={null}
          onSave={onSave}
          onClose={onClose}
        />
      );

      const amountInput = screen.getByPlaceholderText("e.g. 50000000");
      await user.type(amountInput, "50000000");

      const startInput = screen.getByLabelText(/Period Start \*/i);
      const endInput = screen.getByLabelText(/Period End \*/i);
      fireEvent.change(startInput, { target: { value: "2026-01-01" } });
      fireEvent.change(endInput, { target: { value: "2027-01-01" } });

      await waitFor(() => {
        expect(screen.getByText(/Annualised Run-Rate Calculation Preview/i)).toBeInTheDocument();
      });

      expect(screen.queryByText(/Short Expenditure Period/i)).not.toBeInTheDocument();
    });
  });

  describe("SecurityInvestmentsPanel distinction", () => {
    it("renders both nominal amount and annualised rate with short period badge", async () => {
      mockRole("ciso");
      const shortPeriodInvestment: SecurityInvestmentOut = {
        id: "inv-short-1",
        assessment_id: "a1",
        name: "Q4 Incident Retainer",
        category: "professional_services",
        cost_type: "OPEX",
        amount: 400000000,
        currency: "NGN",
        period_start: "2026-12-01",
        period_end: "2026-12-31",
        amortisation_years: null,
        control_code: null,
        is_reference_cost: false,
        notes: "End-of-year burst coverage",
        created_by: "u1",
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      };

      vi.mocked(investmentsApi.fetchInvestments).mockResolvedValue([shortPeriodInvestment]);

      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      render(
        <QueryClientProvider client={queryClient}>
          <SecurityInvestmentsPanel assessmentId="a1" />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByText("Q4 Incident Retainer")).toBeInTheDocument();
      });

      // Shows nominal spend in card
      expect(screen.getByText("Nominal Recorded Spend")).toBeInTheDocument();

      // Shows annualised run-rate in card
      expect(screen.getByText("Annualised Run-Rate")).toBeInTheDocument();

      // Table displays "Short Period" badge
      expect(screen.getByText("Short Period")).toBeInTheDocument();
      expect(screen.getByText("30 days")).toBeInTheDocument();
      expect(screen.getByText(/Annual run-rate/i)).toBeInTheDocument();
    });
  });
});
