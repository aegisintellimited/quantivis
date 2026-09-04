/**
 * ============================================================
 * TEST-TEARDOWN-ONLY. DO NOT IMPORT FROM ANYTHING ELSE.
 * ============================================================
 *
 * This file connects directly to Postgres for exactly one purpose:
 * deleting, in a test's own afterEach block, the rows that test's own
 * real HTTP calls (via src/test/integrationSeed.ts) already created --
 * identified by the real ids those calls returned. It mirrors
 * backend/tests/test_assessments.py's own _cleanup_assessment helper.
 *
 * It must NEVER be imported by application code, by test *setup* or
 * fixture-seeding code, or by anything that is part of the system
 * under test. It creates nothing and reads nothing that a test asserts
 * against -- it only deletes, after the test is already finished with
 * the data. If a future change needs this file for anything other than
 * afterEach cleanup, that's a sign the boundary is being crossed --
 * stop and reconsider rather than extending this file's purpose.
 *
 * Connection details match docker-compose.yml's `db` service exactly
 * (dev-only credentials already present in that file, not a new
 * secret) -- this runs inside the frontend container, which reaches
 * Postgres at the Docker-internal `db:5432` address.
 */
import { Client } from "pg";

const TEARDOWN_ONLY_DATABASE_URL = "postgresql://aeg8:aeg8_dev_password@db:5432/aeg8_test";

async function withClient(work: (client: Client) => Promise<void>): Promise<void> {
  const client = new Client({ connectionString: TEARDOWN_ONLY_DATABASE_URL });
  await client.connect();
  try {
    await work(client);
  } finally {
    await client.end();
  }
}

export async function teardownOnlyDeleteAssessment(assessmentId: string): Promise<void> {
  await withClient(async (client) => {
    // Same deletion order as backend/tests/test_assessments.py's
    // _cleanup_assessment: children before the assessment row itself.
    // simulation_scenario_results/simulation_runs (QUAN-44) added here --
    // simulation_runs.assessment_id has a real FK with no ON DELETE
    // CASCADE (confirmed against real Postgres), so deleting the
    // assessment first would fail with a ForeignKeyViolation once a
    // test has triggered a real simulation.
    await client.query(
      "DELETE FROM simulation_scenario_results WHERE simulation_run_id IN " +
        "(SELECT id FROM simulation_runs WHERE assessment_id = $1)",
      [assessmentId]
    );
    await client.query("DELETE FROM simulation_runs WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM calibration_reviews WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM calibration_applied_rules WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM calibrated_cascade_rules WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM calibrated_correlations WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM calibrated_scenarios WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM assessment_control_responses WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM assessment_risk_model_selections WHERE assessment_id = $1", [assessmentId]);
    await client.query("DELETE FROM assessments WHERE id = $1", [assessmentId]);
  });
}

export async function teardownOnlyDeleteUser(userId: string, organisationId: string): Promise<void> {
  await withClient(async (client) => {
    // QUAN-45: organisation_invitations.invited_by/accepted_by both have a
    // real FK to users.id with no ON DELETE CASCADE (confirmed against real
    // Postgres) -- a user who invited or accepted must have their
    // invitation row(s) cleared first, or the DELETE FROM users below fails
    // with a ForeignKeyViolation.
    await client.query(
      "DELETE FROM organisation_invitations WHERE invited_by = $1 OR accepted_by = $1",
      [userId]
    );
    await client.query("DELETE FROM organisation_memberships WHERE user_id = $1", [userId]);
    await client.query("DELETE FROM users WHERE id = $1", [userId]);
    await client.query(
      "DELETE FROM organisations WHERE id = $1 AND NOT EXISTS " +
        "(SELECT 1 FROM organisation_memberships WHERE organisation_id = $1)",
      [organisationId]
    );
  });
}
