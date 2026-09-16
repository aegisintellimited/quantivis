import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AppShell } from "./AppShell";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    currentUser: {
      user: {
        id: "user-123",
        email: "test@gatewaybank.ng",
        full_name: "Test User",
        is_active: true,
        created_at: new Date().toISOString(),
      },
      memberships: [
        {
          organisation: {
            id: "org-123",
            name: "Gateway Bank",
            industry: "Financial Services",
            country: "Nigeria",
            created_at: new Date().toISOString(),
          },
          role: "risk_analyst",
        },
      ],
    },
    token: "fake-jwt",
    logout: vi.fn(),
    setToken: vi.fn(),
    isLoading: false,
  }),
}));

describe("AppShell -- QUAN-69.1 Brand Unification & QUAN-69.2 Global Navigation Hygiene", () => {
  function renderShell() {
    return render(
      <MemoryRouter initialEntries={["/"]}>
        <AppShell>
          <div>Test Content</div>
        </AppShell>
      </MemoryRouter>
    );
  }

  it("renders Quantivis branding and eliminates customer-facing AEG-8 references", () => {
    renderShell();

    // Desktop and mobile branding headers
    const quantivisHeadings = screen.getAllByText("Quantivis");
    expect(quantivisHeadings.length).toBeGreaterThanOrEqual(1);

    // Customer-facing AEG-8 must NOT exist in the shell
    expect(screen.queryByText("AEG-8")).not.toBeInTheDocument();
  });

  it("renders only Dashboard navigation and removes placeholder routes", () => {
    renderShell();

    // Dashboard link is present and enabled
    const dashboardLinks = screen.getAllByRole("link", { name: /Dashboard/i });
    expect(dashboardLinks.length).toBeGreaterThanOrEqual(1);

    // Placeholder navigation routes must be removed
    expect(screen.queryByRole("link", { name: /Assessment/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Results/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /History/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Settings/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Coming in a later milestone")).not.toBeInTheDocument();
  });
});
