import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SimulationTriggerPanel } from "./SimulationTriggerPanel";

/**
 * QUAN-44: synthetic unit test (mocked useAuth, no network) for the
 * role-gated trigger visibility -- QUAN-38's real policy is
 * RISK_ANALYST/CISO/ADMINISTRATOR can trigger, EXECUTIVE cannot.
 *
 * This is the only place the EXECUTIVE-hidden case is proven: there is
 * no real-HTTP path to add a second, non-privileged member to the SAME
 * organisation as a real approved assessment (no invite/add-membership
 * endpoint exists anywhere in the backend -- confirmed by grep during
 * the QUAN-44 investigation), so AssessmentResults.test.tsx's real
 * integration fixture can only ever produce an ADMINISTRATOR caller
 * (app/routers/auth.py's /register always assigns ADMINISTRATOR to a
 * new org's first user). Same accepted-gap pattern as QUAN-14 Phase 4/5
 * proving the "explicit" answer_source and Critical compounding tier
 * via synthetic tests only, for the identical missing-endpoint reason.
 */
vi.mock("../context/AuthContext", () => ({
  useAuth: vi.fn(),
}));

import { useAuth } from "../context/AuthContext";

function mockRole(role: "risk_analyst" | "ciso" | "executive" | "administrator" | undefined) {
  vi.mocked(useAuth).mockReturnValue({
    token: "fake-token",
    isLoading: false,
    setToken: vi.fn(),
    logout: vi.fn(),
    currentUser:
      role === undefined
        ? undefined
        : {
            user: { id: "u1", email: "test@example.com", full_name: null, is_active: true, created_at: "" },
            memberships: [{ organisation: { id: "o1", name: "Gateway Bank", industry: null, country: null, created_at: "" }, role }],
          },
  });
}

function renderPanel() {
  const queryClient = new QueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <SimulationTriggerPanel assessmentId="a1" onSimulated={() => {}} />
    </QueryClientProvider>
  );
}

describe("SimulationTriggerPanel -- QUAN-38 role-gated visibility (synthetic)", () => {
  it.each(["risk_analyst", "ciso", "administrator"] as const)("shows the trigger for %s", (role) => {
    mockRole(role);
    renderPanel();
    expect(screen.getByRole("button", { name: "Run simulation" })).toBeInTheDocument();
  });

  it("hides the trigger entirely for executive", () => {
    mockRole("executive");
    const { container } = renderPanel();
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole("button", { name: "Run simulation" })).not.toBeInTheDocument();
  });

  it("hides the trigger when there is no membership at all", () => {
    mockRole(undefined);
    const { container } = renderPanel();
    expect(container).toBeEmptyDOMElement();
  });
});
