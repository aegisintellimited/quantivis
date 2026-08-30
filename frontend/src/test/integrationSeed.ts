import axios from "axios";
import { randomUUID } from "node:crypto";

/**
 * QUAN-14 Phase 2 TEST FIXTURE SEEDING ONLY. Creates fixture data
 * exclusively through real HTTP calls against the real backend
 * (register, QUAN-40's POST /api/assessments, calibrate) -- never
 * writes to Postgres directly. See testTeardownOnlyDb.ts for the
 * (also real-id-only) teardown counterpart.
 *
 * Uses its own axios instance, not the app's `apiClient`: apiClient's
 * request interceptor always reads the CURRENT token out of
 * localStorage, which would make seeding a second user clobber the
 * first user's request headers. Seeding needs one call per user with
 * that exact user's own token, independent of whatever the page under
 * test currently has in localStorage.
 *
 * adapter: "http" forces axios's Node adapter instead of letting it
 * auto-select jsdom's XMLHttpRequest shim (present as a global under
 * Vitest's jsdom environment). Confirmed empirically: jsdom's XHR
 * adapter intermittently mangled these real cross-container POST
 * requests (inconsistent 404/422 responses across otherwise-identical
 * calls), while the Node http adapter is reliable for the same calls.
 * Not applied to the app's own apiClient -- that's real production code
 * that must keep working in an actual browser, where the Node adapter
 * doesn't exist.
 */
const seedClient = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL, adapter: "http" });

export interface SeededUser {
  token: string;
  userId: string;
  organisationId: string;
  email: string;
}

export async function seedRegisteredUser(label: string): Promise<SeededUser> {
  // EmailStr enforces RFC 5321's 64-character local-part limit -- keep
  // the prefix short so label + uuid never risks exceeding it.
  const email = `quan14-${label}-${randomUUID()}@example.com`;
  const { data: registerData } = await seedClient.post("/api/auth/register", {
    email,
    password: "TestPassw0rd!23",
    organisation_name: "Gateway Bank",
  });
  const token = registerData.access_token as string;

  const { data: me } = await seedClient.get("/api/auth/me", {
    headers: { Authorization: `Bearer ${token}` },
  });

  return {
    token,
    userId: me.user.id as string,
    organisationId: me.memberships[0].organisation.id as string,
    email,
  };
}

/**
 * QUAN-45: registers a real second user (their own account, via a real
 * fresh organisation seedRegisteredUser always creates -- irrelevant
 * here, only their identity matters) and has them accept a real
 * invitation into `admin`'s organisation with the given role, via the
 * real invite/accept flow -- not a direct DB insert. This is what
 * finally closes the gap SimulationTriggerPanel.test.tsx/
 * CalibrateTriggerPanel.test.tsx's own synthetic tests had to work
 * around: "two real users, same real organisation, different roles."
 * `admin` must itself be an ADMINISTRATOR of the target organisation
 * (true for every seedRegisteredUser() result, per app/routers/auth.py).
 */
export async function seedOrgMemberWithRole(
  admin: SeededUser,
  role: "risk_analyst" | "ciso" | "executive" | "administrator"
): Promise<SeededUser> {
  const invitee = await seedRegisteredUser(`invitee-${role.slice(0, 4)}`);

  const { data: invitation } = await seedClient.post(
    `/api/organisations/${admin.organisationId}/invitations`,
    { email: invitee.email, role },
    { headers: { Authorization: `Bearer ${admin.token}` } }
  );

  await seedClient.post(
    "/api/organisations/invitations/accept",
    { token: invitation.token },
    { headers: { Authorization: `Bearer ${invitee.token}` } }
  );

  return invitee;
}

export async function seedDraftAssessment(user: SeededUser): Promise<string> {
  const { data } = await seedClient.post(
    "/api/assessments",
    { organisation_id: user.organisationId },
    { headers: { Authorization: `Bearer ${user.token}` } }
  );
  return data.id as string;
}

/**
 * QUAN-48: a draft assessment with one real questionnaire answer
 * already submitted -- for proving the calibrate trigger works
 * identically whether or not any controls have been answered first.
 */
export async function seedAnsweredDraftAssessment(user: SeededUser): Promise<string> {
  const assessmentId = await seedDraftAssessment(user);
  await seedClient.put(
    `/api/assessments/${assessmentId}/control-responses`,
    { responses: [{ control_code: "mfa", maturity_level: "advanced" }] },
    { headers: { Authorization: `Bearer ${user.token}` } }
  );
  return assessmentId;
}

export async function seedCalibratedAssessment(user: SeededUser): Promise<string> {
  const assessmentId = await seedDraftAssessment(user);
  await seedClient.post(
    `/api/assessments/${assessmentId}/calibrate`,
    {},
    { headers: { Authorization: `Bearer ${user.token}` } }
  );
  return assessmentId;
}

export async function seedApprovedAssessment(user: SeededUser): Promise<string> {
  const assessmentId = await seedCalibratedAssessment(user);
  await seedClient.post(
    `/api/assessments/${assessmentId}/reviews`,
    { status: "approved", notes: null },
    { headers: { Authorization: `Bearer ${user.token}` } }
  );
  return assessmentId;
}

/**
 * QUAN-44: a real POST /simulate call against a real approved
 * assessment. seedRegisteredUser's user is always ADMINISTRATOR
 * (app/routers/auth.py's register endpoint), which QUAN-38's real
 * policy allows to trigger a simulation -- confirmed, not assumed.
 */
export async function seedSimulatedAssessment(user: SeededUser): Promise<string> {
  const assessmentId = await seedApprovedAssessment(user);
  await seedClient.post(
    `/api/assessments/${assessmentId}/simulate`,
    {},
    { headers: { Authorization: `Bearer ${user.token}` } }
  );
  return assessmentId;
}
