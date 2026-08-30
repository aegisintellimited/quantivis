import "../test/dialogPolyfill";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CalibrateTriggerPanel } from "./CalibrateTriggerPanel";

/**
 * QUAN-48: synthetic unit test (mocked useAuth, no network) for the
 * role-gated trigger visibility -- QUAN-38's real policy is
 * RISK_ANALYST/CISO/ADMINISTRATOR can trigger, EXECUTIVE cannot.
 *
 * Same accepted-gap reasoning as SimulationTriggerPanel.test.tsx: there
 * is still no real-HTTP path to add a second, non-privileged member to
 * the SAME organisation as a real assessment (QUAN-45), so the
 * EXECUTIVE-hidden case is proven synthetically here, not via real HTTP.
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
      <CalibrateTriggerPanel assessmentId="a1" onCalibrated={() => {}} />
    </QueryClientProvider>
  );
}

describe("CalibrateTriggerPanel -- QUAN-38 role-gated visibility (synthetic)", () => {
  it.each(["risk_analyst", "ciso", "administrator"] as const)("shows the trigger for %s", (role) => {
    mockRole(role);
    renderPanel();
    expect(screen.getByRole("button", { name: "Calibrate" })).toBeInTheDocument();
  });

  it("hides the trigger entirely for executive", () => {
    mockRole("executive");
    const { container } = renderPanel();
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole("button", { name: "Calibrate" })).not.toBeInTheDocument();
  });

  it("hides the trigger when there is no membership at all", () => {
    mockRole(undefined);
    const { container } = renderPanel();
    expect(container).toBeEmptyDOMElement();
  });
});
