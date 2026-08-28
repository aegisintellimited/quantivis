import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ClassifiedError } from "../api/errors";
import { ErrorState, LoadingState } from "./QueryState";

function classified(kind: ClassifiedError["kind"], detail: string | null = null): ClassifiedError {
  return { kind, detail, status: null };
}

describe("LoadingState", () => {
  it("renders visible loading content", () => {
    render(<LoadingState />);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("renders a custom label when given one", () => {
    render(<LoadingState label="Fetching calibration…" />);
    expect(screen.getByText("Fetching calibration…")).toBeInTheDocument();
  });

  it("exposes accessible status semantics", () => {
    render(<LoadingState />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("renders the FORBIDDEN message", () => {
    render(<ErrorState error={classified("FORBIDDEN")} />);
    expect(screen.getByText("You don't have access to this.")).toBeInTheDocument();
  });

  it("renders the backend detail verbatim for NOT_FOUND when present", () => {
    render(<ErrorState error={classified("NOT_FOUND", "No calibration exists for this assessment.")} />);
    expect(screen.getByText("No calibration exists for this assessment.")).toBeInTheDocument();
  });

  it("renders a generic NOT_FOUND message when no detail is present", () => {
    render(<ErrorState error={classified("NOT_FOUND", null)} />);
    expect(screen.getByText("Not found.")).toBeInTheDocument();
  });

  it("renders the backend detail verbatim for CONFLICT when present", () => {
    render(<ErrorState error={classified("CONFLICT", "Assessment has status 'draft', not 'calibrated'.")} />);
    expect(screen.getByText("Assessment has status 'draft', not 'calibrated'.")).toBeInTheDocument();
  });

  it("renders a generic CONFLICT message when no detail is present", () => {
    render(<ErrorState error={classified("CONFLICT", null)} />);
    expect(screen.getByText("This action can't be completed right now.")).toBeInTheDocument();
  });

  it("renders the VALIDATION_ERROR message", () => {
    render(<ErrorState error={classified("VALIDATION_ERROR")} />);
    expect(screen.getByText("The request was invalid.")).toBeInTheDocument();
  });

  it("renders a fixed generic SERVER_ERROR message and never the fabricated detail", () => {
    render(<ErrorState error={classified("SERVER_ERROR", "SELECT * FROM calibrated_scenarios WHERE ...")} />);
    expect(screen.getByText("Something went wrong. Please try again.")).toBeInTheDocument();
    expect(screen.queryByText(/SELECT \* FROM/)).not.toBeInTheDocument();
  });

  it("renders the NETWORK_ERROR message", () => {
    render(<ErrorState error={classified("NETWORK_ERROR")} />);
    expect(screen.getByText("Unable to reach the server. Check your connection.")).toBeInTheDocument();
  });

  it("renders a fixed generic UNKNOWN_ERROR message and never the fabricated detail", () => {
    render(<ErrorState error={classified("UNKNOWN_ERROR", "TypeError: cannot read property 'x' of undefined")} />);
    expect(screen.getByText("Something went wrong. Please try again.")).toBeInTheDocument();
    expect(screen.queryByText(/TypeError/)).not.toBeInTheDocument();
  });

  it("exposes accessible alert semantics", () => {
    render(<ErrorState error={classified("SERVER_ERROR")} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("communicates meaning through text content, not only colour", () => {
    // The message text itself is the meaning-bearing content, present
    // regardless of any CSS class -- querying by accessible text (not by
    // class name or computed style) is the proof that colour isn't the
    // only channel.
    render(<ErrorState error={classified("FORBIDDEN")} />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toBe("You don't have access to this.");
  });
});
