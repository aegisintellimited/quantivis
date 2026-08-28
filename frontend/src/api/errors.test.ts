import { AxiosError } from "axios";
import { describe, expect, it } from "vitest";

import { classifyApiError, queryRetryPolicy } from "./errors";

function fakeAxiosError(status: number, data?: unknown): AxiosError {
  return new AxiosError(
    "Request failed",
    "ERR_BAD_REQUEST",
    undefined,
    undefined,
    {
      status,
      data,
      statusText: "",
      headers: {},
      // @ts-expect-error -- minimal fake config, not exercised by classifyApiError
      config: {},
    }
  );
}

function fakeNetworkError(): AxiosError {
  // A real Axios network failure: isAxiosError is true, but there is no
  // `response` at all (the request never got a reply).
  return new AxiosError("Network Error", "ERR_NETWORK");
}

describe("classifyApiError", () => {
  it("classifies 403 as FORBIDDEN", () => {
    const result = classifyApiError(fakeAxiosError(403, { detail: "Not a member." }));
    expect(result.kind).toBe("FORBIDDEN");
    expect(result.status).toBe(403);
    expect(result.detail).toBe("Not a member.");
  });

  it("classifies 404 as NOT_FOUND", () => {
    const result = classifyApiError(fakeAxiosError(404, { detail: "Assessment not found." }));
    expect(result.kind).toBe("NOT_FOUND");
    expect(result.status).toBe(404);
    expect(result.detail).toBe("Assessment not found.");
  });

  it("classifies 409 as CONFLICT", () => {
    const result = classifyApiError(fakeAxiosError(409, { detail: "Already calibrated." }));
    expect(result.kind).toBe("CONFLICT");
    expect(result.status).toBe(409);
  });

  it("classifies 422 as VALIDATION_ERROR", () => {
    const result = classifyApiError(fakeAxiosError(422, { detail: "Invalid status value." }));
    expect(result.kind).toBe("VALIDATION_ERROR");
    expect(result.status).toBe(422);
  });

  it("classifies 500 as SERVER_ERROR", () => {
    const result = classifyApiError(fakeAxiosError(500, { detail: "Calibration data is inconsistent." }));
    expect(result.kind).toBe("SERVER_ERROR");
    expect(result.status).toBe(500);
  });

  it("classifies another 5xx (503) as SERVER_ERROR", () => {
    const result = classifyApiError(fakeAxiosError(503));
    expect(result.kind).toBe("SERVER_ERROR");
    expect(result.status).toBe(503);
  });

  it("classifies an Axios error with no response as NETWORK_ERROR", () => {
    const result = classifyApiError(fakeNetworkError());
    expect(result.kind).toBe("NETWORK_ERROR");
    expect(result.status).toBeNull();
    expect(result.detail).toBeNull();
  });

  it("classifies a plain Error (non-Axios) as UNKNOWN_ERROR", () => {
    const result = classifyApiError(new Error("something else broke"));
    expect(result.kind).toBe("UNKNOWN_ERROR");
    expect(result.status).toBeNull();
    expect(result.detail).toBeNull();
  });

  it("classifies an unexpected/non-Axios value (not even an Error) as UNKNOWN_ERROR without throwing", () => {
    expect(() => classifyApiError({ totally: "unexpected" })).not.toThrow();
    expect(() => classifyApiError(null)).not.toThrow();
    expect(() => classifyApiError(undefined)).not.toThrow();
    expect(classifyApiError("a plain string").kind).toBe("UNKNOWN_ERROR");
  });

  it("preserves response.data.detail when it is a string", () => {
    const result = classifyApiError(fakeAxiosError(404, { detail: "No calibration exists for this assessment." }));
    expect(result.detail).toBe("No calibration exists for this assessment.");
  });

  it("uses null when detail is missing", () => {
    const result = classifyApiError(fakeAxiosError(404, {}));
    expect(result.detail).toBeNull();
  });

  it("uses null when detail is present but not a string", () => {
    const result = classifyApiError(fakeAxiosError(500, { detail: { nested: "object" } }));
    expect(result.detail).toBeNull();
  });
});

describe("queryRetryPolicy", () => {
  it("does not retry FORBIDDEN (403)", () => {
    expect(queryRetryPolicy(0, fakeAxiosError(403))).toBe(false);
  });

  it("does not retry NOT_FOUND (404)", () => {
    expect(queryRetryPolicy(0, fakeAxiosError(404))).toBe(false);
  });

  it("does not retry CONFLICT (409)", () => {
    expect(queryRetryPolicy(0, fakeAxiosError(409))).toBe(false);
  });

  it("does not retry VALIDATION_ERROR (422)", () => {
    expect(queryRetryPolicy(0, fakeAxiosError(422))).toBe(false);
  });

  it("retries a transient SERVER_ERROR at failureCount 0", () => {
    expect(queryRetryPolicy(0, fakeAxiosError(500))).toBe(true);
  });

  it("retries a transient SERVER_ERROR at failureCount 1", () => {
    expect(queryRetryPolicy(1, fakeAxiosError(500))).toBe(true);
  });

  it("stops retrying at failureCount 2 (maximum 3 total attempts)", () => {
    expect(queryRetryPolicy(2, fakeAxiosError(500))).toBe(false);
  });

  it("retries NETWORK_ERROR the same as other transient failures", () => {
    expect(queryRetryPolicy(0, fakeNetworkError())).toBe(true);
    expect(queryRetryPolicy(2, fakeNetworkError())).toBe(false);
  });

  it("retries UNKNOWN_ERROR the same as other transient failures", () => {
    expect(queryRetryPolicy(0, new Error("mystery failure"))).toBe(true);
    expect(queryRetryPolicy(2, new Error("mystery failure"))).toBe(false);
  });
});
