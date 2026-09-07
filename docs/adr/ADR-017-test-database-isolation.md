# ADR-017

## Title
Test Database Isolation Strategy

## Status
APPROVED / IMPLEMENTED

## Date
2026-09-04

## Context
Following the implementation of user authentication, organisation invitations (QUAN-45), and persistent assessment workflows (M1–M4), the shared development PostgreSQL instance on the host VPS began holding real, non-test user accounts and assessment data. Automated test suites (backend Pytest and frontend Vitest real-HTTP tests) were initially connecting directly to the primary application database (`aeg8`), introducing critical operational risks:
1. Data pollution of development and demonstration environments with synthetic test fixtures;
2. Accidental deletion or mutation of legitimate assessment records during test teardown routines;
3. Flaky test execution caused by state collisions between concurrent test runs and active user sessions.

## Decision
Quantivis provisions a dedicated test database, **`aeg8_test`**, alongside the primary database (`aeg8`) on the PostgreSQL instance, and strictly routes all automated test runners to `aeg8_test` (QUAN-51).

### 1. Pytest Configuration & Fail-Fast Session Guard
Backend test execution is routed to `aeg8_test` via `backend/tests/conftest.py`:
- Overrides `DATABASE_URL` to target `/aeg8_test` specifically, ensuring that test runners never connect to the primary application database (`aeg8`), whether pytest is invoked locally or inside a container.
- Rebinds `app.database.engine` and `SessionLocal` to the verified test database connection string.
- Enforces an `autouse=True` session-scoped fixture (`enforce_test_database`) that verifies `SELECT current_database()` at test-session start. If connected to any database other than `"aeg8_test"`, test execution aborts immediately with a fail-fast safety violation error to protect non-test databases.

### 2. Frontend Vitest Isolation
Frontend real-HTTP integration tests execute teardown routines exclusively against `aeg8_test` via `frontend/src/test/testTeardownOnlyDb.ts`, ensuring scoped ID-based cleanup routines never execute against `aeg8`.

### 3. Container & Workspace Configuration
`docker-compose.yml` parameterizes database connection URLs (`DATABASE_URL`), allowing containerized test runners and local development tools to switch between `aeg8` and `aeg8_test` via environment configuration.

## Consequences
- Complete isolation between the development/demo database (`aeg8`) and automated test executions (`aeg8_test`).
- Zero risk of synthetic test fixtures polluting active development data.
- Hard fail-fast protection preventing any test runner from mutating non-test databases.
