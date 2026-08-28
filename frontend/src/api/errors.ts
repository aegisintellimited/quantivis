import axios from "axios";

/**
 * QUAN-14 Phase 1 foundation: error classification + retry policy for
 * authenticated API requests. Deliberately small -- see errors.test.ts
 * and the approved Phase 1 plan for the reasoning behind each choice.
 *
 * Both backend 404 meanings ("assessment does not exist" and "no
 * calibration exists for this assessment") are treated identically as
 * NOT_FOUND here. The backend distinguishes them only through the
 * human-readable `detail` string -- this module deliberately does not
 * parse or branch on that text. If a future feature genuinely needs to
 * tell the two apart, that requires a backend/API contract change
 * providing a machine-readable error code, not a frontend string match.
 */

export type ApiErrorKind =
  | "FORBIDDEN"
  | "NOT_FOUND"
  | "CONFLICT"
  | "VALIDATION_ERROR"
  | "SERVER_ERROR"
  | "NETWORK_ERROR"
  | "UNKNOWN_ERROR";

export interface ClassifiedError {
  kind: ApiErrorKind;
  detail: string | null;
  status: number | null;
}

const NO_RETRY_KINDS: ReadonlySet<ApiErrorKind> = new Set<ApiErrorKind>([
  "FORBIDDEN",
  "NOT_FOUND",
  "CONFLICT",
  "VALIDATION_ERROR",
]);

const MAX_RETRIES = 2;

function extractDetail(data: unknown): string | null {
  if (data !== null && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail?: unknown }).detail;
    if (typeof detail === "string") {
      return detail;
    }
  }
  return null;
}

/**
 * Classifies an unknown caught error (from an apiClient/axios call) into
 * one of the 7 kinds above. Never throws, regardless of the shape of
 * `error` -- an unexpected shape becomes UNKNOWN_ERROR rather than
 * crashing whatever caller is handling a request failure.
 */
export function classifyApiError(error: unknown): ClassifiedError {
  if (axios.isAxiosError(error)) {
    const response = error.response;

    if (!response) {
      // Axios error with no response at all -- the request never got a
      // reply (offline, DNS failure, CORS block, timeout, etc).
      return { kind: "NETWORK_ERROR", detail: null, status: null };
    }

    const status = response.status;
    const detail = extractDetail(response.data);

    if (status === 403) return { kind: "FORBIDDEN", detail, status };
    if (status === 404) return { kind: "NOT_FOUND", detail, status };
    if (status === 409) return { kind: "CONFLICT", detail, status };
    if (status === 422) return { kind: "VALIDATION_ERROR", detail, status };
    if (status >= 500 && status < 600) return { kind: "SERVER_ERROR", detail, status };

    return { kind: "UNKNOWN_ERROR", detail, status };
  }

  return { kind: "UNKNOWN_ERROR", detail: null, status: null };
}

/**
 * React Query v5 `retry` option: (failureCount, error) => boolean.
 * Never retries a request that failed for a reason retrying can't fix
 * (403/404/409/422). Retries transient failures (5xx, network errors,
 * anything unclassified) up to MAX_RETRIES times -- 3 total attempts.
 *
 * This is supplied explicitly per useQuery() call by future callers, not
 * a global QueryClient default -- see errors.test.ts and the approved
 * Phase 1 plan.
 */
export function queryRetryPolicy(failureCount: number, error: unknown): boolean {
  const { kind } = classifyApiError(error);
  if (NO_RETRY_KINDS.has(kind)) {
    return false;
  }
  return failureCount < MAX_RETRIES;
}
