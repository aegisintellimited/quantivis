Quantivis — Working rules for Claude Code
## Current State — Documentation v1.0

Quantivis is a functioning FAIR-based cyber risk quantification and
security-programme decision-support platform. The current analytical path
includes Knowledge Base, Calibration, Review Gate, `quantivis_core`,
Simulation, Programme Value, Control Contribution, Prospective Risk/Cost,
Investment Analysis, Executive Reporting, analytical provenance, and runtime
protection.

For current product context, use the v1.0 documentation in `docs/`. The
`docs/versions/v0.1/` snapshot is historical and must not be treated as the
current architecture.

This file applies to every session working on this repo (currently a
single repo: `quantivis`, containing the FastAPI backend, React
frontend, and the `quantivis_core` simulation package).

Context you need to know: Oluleke Olatunji owns this project. He is a
security/GRC professional (CISSP, CCISO, CISA, three-time CISO) and is
hands-on with infrastructure — he has personally run Docker, Postgres,
and shell commands directly on this VPS — but he is not a full-time
software engineer and does not review code diffs line by line. His real
safety net is (1) your tests passing and (2) your plain-English
explanation of what changed and what could go wrong. Do not treat
either of these as optional or skippable, even under time pressure,
even for a "small" change.

## Environment

This runs on a Melbicom VPS (KVM, Ubuntu 24.04 LTS), Lagos, Nigeria data
center — chosen deliberately for NDPA/data-residency reasons, not
arbitrarily. Use bash for anything in this repo.

There is currently **one** checkout on this VPS, at `~/aeg8-portal`,
which serves double duty as both the working directory and the thing
`docker compose up` actually runs from. This is a known simplification
for a single-developer MVP stage, not an oversight — but be aware of
it: there is no separate dev/staging split yet, so anything run here
via `docker compose up --build` is effectively live on the only
environment that exists.

**Naming landmine**: the repo is pushed to GitHub as
`aegisintellimited/quantivis`, but the local directory on this VPS is
still named `aeg8-portal` (predates the Quantivis rename). Don't assume
directory name matches repo name — check `git remote -v` if unsure
which repo a checkout points to.

Staging/production: there is no CI/CD pipeline. Rebuilds happen via
manual `docker compose up --build` run directly on this VPS, by Oluleke
or by you in a Claude Code session. That manual rebuild is the real
review gate — nothing should be left in a state where `docker compose
up --build` would fail or behave unexpectedly if run right after your
session ends.

## Hard rule: tests before push, no exceptions

Before any git push to master:
- Backend: run `cd backend && python3 -m pytest tests/ -v`. Currently
  only `tests/test_auth.py` exists (3 tests, SQLite-based). If you add
  backend logic, add corresponding tests in the same session — don't
  leave it as a follow-up.
- If anything fails, stop. Do not push. Fix it or report the failure —
  do not push "mostly working" code and flag it as a follow-up.
- **Known current gap, say this explicitly until it's fixed**: there is
  no golden-master test suite for the simulation engine yet (that's
  Milestone 2's deliverable). Until it exists, any change touching
  `quantivis_core` or the simulation math has *no* automated safety net
  — say so plainly rather than letting "tests passed" imply more
  coverage than exists.
- Frontend has no test suite yet either. If you touch frontend logic
  beyond styling, say so in your summary rather than implying it was
  verified.

## Hard rule: milestone completion requires remote target-branch verification

Milestone completion requires remote target-branch verification. A commit existing on a remote branch, a PR being mergeable, or a local branch being clean does not constitute a merge. A milestone may only be marked CLOSED after verifying that the intended target branch contains the milestone implementation/commit and the relevant tests pass.

After every milestone merge:
1. verify the PR is actually merged;
2. fetch/inspect the remote target branch;
3. verify milestone commit ancestry or equivalent content presence;
4. verify migration head where applicable;
5. run the relevant regression tests;
6. only then mark the milestone CLOSED.

## Required: plain-English summary before every push to master

Every time, regardless of size, write a short summary covering:
- What changed, in plain language
- Why, tied to the Linear issue if there is one (see Issue tracker below)
- What you tested, and what passed — and explicitly what you did NOT
  test, if coverage is incomplete (see the gap noted above)
- What could go wrong if you're mistaken about something — even for
  small changes, one sentence is fine

Keep it short. This is a judgment aid, not documentation.

## Verification standard — authoritative sources over corroborating guesses

This bit the project directly, twice, in one evening: two real bugs
(a Postgres ENUM double-create, and a SQLAlchemy enum
name-vs-value mismatch) were **completely invisible** when tested
against SQLite, and only surfaced when actually run against real
Postgres. SQLite's behavior was a corroborating guess, not
authoritative confirmation — it happened to accept both bugs silently.

When answering a factual question that will be acted on, verify against
the system that actually owns that fact:
- Database schema behavior → the real Postgres instance, not SQLite,
  not a model definition read in isolation.
- Whether a migration works → actually run it, don't just review the
  Alembic script.
- Whether the engine's math is preserved during extraction → the
  golden-master comparison against the real workbook output, not
  "the refactored code looks equivalent."
- Whether a citation supports a specific number → the actual source
  document, not the fact that an AI research assistant (Gemini or
  otherwise) attributed a plausible-sounding number to a real report
  name. This has already caught one fabricated statistic
  (a Proofpoint figure that didn't match the real report) — see Known
  Landmines.

If verification isn't practical in the moment, say so explicitly rather
than stating the answer with confidence it hasn't earned.

## Stale-checkout and stale-pin protection

The build sandbox this project has partly been developed in resets
between sessions — meaning "the code exists" has sometimes needed
re-verifying via git history/bundles rather than assumed. On the VPS
itself this is less of a risk (nothing resets), but still: before
concluding something is broken based on reading code, confirm you're
looking at `HEAD`, not a stale local view. Before concluding a fix
landed, confirm the actual running containers reflect it — `docker
compose up --build`, not just `git log` showing the commit exists.

## "Deployed" doesn't mean "invoked" or "reachable"

Watch for this specifically on analytical execution paths:
a simulation endpoint that exists and is tested in isolation but that
nothing in the Assessment → Calibration → Review Gate pipeline actually
calls yet. "The function works" and "the user can trigger it end to
end" are different claims — don't conflate them in a summary.

## Duplicate code paths

The original engine (`cyber_loss_monte_carlo_finalv5.py`) has a
documented history of exactly this bug class — `triggers.yaml` and
`scorer.py`-style logic duplicated across files and drifting out of
sync (see the BaitCheck project's AEG-191/AEG-193 for the pattern, even
though that's a different codebase — same failure mode is plausible
here). Before fixing a bug in `quantivis_core` once it exists, check
whether the same logic still also lives in the original monolithic
engine file, and whether both copies need the fix or the old one should
be retired.

## Fixes need to reach every real instance

Not yet applicable in the strict multi-tenant sense (see below), but
applies today in a narrower form: this VPS is currently the only
running instance. A fix isn't "done" until `docker compose up --build`
has actually been re-run and verified here — not just committed.

## If/when this project becomes multi-tenant

Per ADR-008, Quantivis is deliberately **not** multi-tenant SaaS right
now — standalone deployment per customer, schema kept
`organisation_id`-scoped so it's ready later without building tenant
isolation prematurely. This section is forward-looking, not current
practice. When a second real customer is actually being onboarded onto
shared infrastructure, revisit ADR-008 explicitly before treating any
of the following as active:

- Tenant isolation becomes a real, direct high-risk category —
  database scoping, anything that determines which organisation's data
  a given request can see or touch.
- The Knowledge Base version an organisation is pinned to (ADR-011)
  becomes safety-critical at scale — a bug that moves multiple
  organisations onto a newer Knowledge Base version without their
  explicit action would silently invalidate reproducibility guarantees
  for all of them at once.
- Never test against a shared production resource once one exists.

## Risk tiers — this determines how much ceremony a change needs

**Low risk — tests pass, summary written, push straight to master**
UI-only changes, copy/label fixes, documentation, README edits,
dead code removal.

**High risk — requires an explicit go-ahead from Oluleke before touching master**
Anything involving:
- Credentials, secrets, JWT keys, or `.env` contents
- **`quantivis_core` simulation math once it exists** — the Monte Carlo
  engine, cascade/correlation logic, Control ROI, Investment Analysis.
  This is the actual product; a silent regression here produces a
  confident, precise, wrong number that could reach a board or
  examiner.
- **`fair_mapping_rules` content** — any calibration multiplier,
  target-parameter choice, or citation. Per the Knowledge Base
  finalisation process, no rule ships without an explicit rationale and
  a verified (not just plausible) source citation. AI-generated
  citations are especially not to be trusted without independent
  verification — see Known Landmines.
- Auth, JWT, session handling
- Database migrations — anything touching real schema on the VPS's
  Postgres instance
- Anything that would change which Knowledge Base version an
  organisation's assessment is pinned to (ADR-011)

For these:
- Work on a feature branch, not master directly.
- In your summary, explicitly answer: "What's the blast radius if this
  is wrong?"
- Stop and wait. Do not push to master, and do not tell Oluleke to
  rebuild, until he responds with explicit go-ahead in chat. Silence is
  not consent.

If unsure which tier a change falls into, default to high risk.

## Plan before starting — for major or high-risk work specifically

The Risk Tiers section above governs what happens before a push to
master. This section governs something earlier: before you *start*
writing any implementation code for major or high-risk work, produce a
short written plan and get explicit go-ahead — not just before merging
it.

This applies to:
- Anything in the existing High Risk category (quantivis_core math,
  fair_mapping_rules content, auth/JWT, database migrations, anything
  affecting a Knowledge Base version pin)
- The first real work on a new milestone (e.g. the actual extraction
  work for M2, not the inspection/audit that precedes it)
- Anything that establishes a pattern later code will follow — the
  shape of a new typed model, a new module boundary, a new testing
  approach — since a wrong early choice here is expensive to unwind
  once other code depends on it
- New infrastructure of any kind (CI, deployment changes, new services)

It does NOT apply to: bug fixes with an already-clear fix (like
QUAN-30), low-risk changes, or continuing an already-approved plan.

The plan itself should be short — a few sentences per point, not a
document — and cover:
- What will actually be touched (which files/functions/tables)
- The approach or design choice being made, and why, especially where
  more than one reasonable approach exists
- What's explicitly NOT being done as part of this (scope boundary)
- How it'll be verified (tests, manual checks, against what baseline)
- Blast radius if the approach turns out to be wrong — same format as
  the existing high-risk blast-radius answer

Wait for explicit go-ahead on the plan before writing implementation
code. A plan that gets silently proceeded past isn't a gate, it's a
formality — treat "produce the plan" and "wait for approval" as two
separate steps, not one.

## Data hygiene — real institution names

**Never reference any real financial institution by name in example
data, test fixtures, seed data, commit messages, or logs.** Use
"Gateway Bank" as the standing placeholder for any example organisation
in this codebase. This applies to test registrations, seed scripts,
documentation examples — everywhere.

## Known landmines — read before touching Docker/Postgres/auth

- **Postgres ENUM double-create.** Alembic migration `0001` creates the
  `role` enum type explicitly with `role_enum.create(checkfirst=True)`,
  then `op.create_table()` for `organisation_memberships` (which uses
  that enum as a column type) *also* tries to auto-create the type —
  without `checkfirst`. On Postgres this collides and rolls back the
  whole transaction (crash-loops indefinitely on `docker compose up`).
  **Invisible on SQLite** (no native ENUM type, so SQLAlchemy silently
  substitutes a CHECK constraint instead). Fix: add `create_type=False`
  to the `postgresql.ENUM(...)` definition so only the explicit call
  creates it. Already fixed in `models.py`/migration `0001` — if you
  see this pattern again in a future migration with a new enum, apply
  the same fix immediately.
- **SQLAlchemy Enum binds member *names*, not *values*, by default.**
  `Role.ADMINISTRATOR = "administrator"` — SQLAlchemy's `Enum` column
  type sends `"ADMINISTRATOR"` (the Python name) to the database by
  default, not `"administrator"` (the value), unless told otherwise.
  Migration `0001` hand-created the Postgres enum type using lowercase
  values, so inserts failed with `DataError: invalid input value for
  enum role`. **Also invisible on SQLite** for the same reason as
  above — `create_all()` and the hand-written migration used
  inconsistent-but-self-consistent-within-each-test defaults, so
  neither test caught the mismatch; only real Postgres did. Fix:
  `Enum(Role, name="role", values_callable=lambda obj: [e.value for e
  in obj])`. Already fixed. Watch for this pattern on any future enum
  column.
- **bcrypt/passlib version incompatibility.** `passlib==1.7.4` with
  `bcrypt>=4.1` throws a spurious "password cannot be longer than 72
  bytes" error on *every* password, due to a removed `__about__`
  attribute passlib's backend-detection probes for. Pinned
  `bcrypt==4.0.1` in `requirements.txt`. Do not bump bcrypt without
  re-testing this specific failure mode.
- **`docker-compose.yml`'s `version:` attribute** triggers a cosmetic
  "obsolete" warning on modern Docker Compose. Harmless, safe to ignore
  or remove; not a real problem.
- **Engine RNG ordering contract (critical for analytical reproducibility).** The
  simulation engine's random draws are data-dependent — cascade draws
  are conditionally skipped, and later draw shapes depend on earlier
  simulated results. Scenario and cascade-rule **order** is therefore
  part of the frozen numerical contract, not cosmetic. Every read
  feeding `quantivis_core` must sort by explicit `sequence_number`,
  never insertion order or primary key, or golden-master comparisons
  will silently diverge even though nothing is actually "wrong." See
  `docs/DATA_MODEL.md` and `docs/adr/` for the full reasoning.
- **AI-generated calibration citations are not pre-verified.** At least
  one citation from an earlier Gemini-assisted research pass (a
  Proofpoint "State of the Phish" figure) turned out not to match what
  the actual cited report says — a real source, misattributed number.
  Never seed a `fair_mapping_rules` row whose citation hasn't been
  independently checked against the actual source document.
- **A monkeypatch "proof" test can pass for the wrong reason.** A test
  that patches a function reference to prove some code path never calls
  it (e.g. "this read endpoint never invokes the calibration engine")
  will pass regardless of whether the code is actually correct, *if the
  patch target is wrong* — Python's `from module import name` binds a
  new local reference in the importing module, so patching the
  *origin* module's attribute does nothing to a caller that already
  holds its own bound reference; the code path under test can be
  completely broken and the test still shows green, because the patch
  never touches anything that path actually calls. Caught during
  QUAN-39 (the calibration-detail read endpoint): the correct target
  (`app.routers.assessments.calibrate_assessment`, not
  `app.calibration_engine.calibrate_assessment`) was identified up
  front from import-semantics reasoning, but that reasoning was only
  confirmed, not just asserted, by deliberately breaking the endpoint
  (making it actually call the calibration engine) and watching the
  test fail as it should before reverting. Any monkeypatch-based test
  whose whole point is "prove X never happens" needs this same
  negative-control step — verify it fails when X *does* happen — before
  trusting a green result from it. A monkeypatch test that has never
  been seen to fail hasn't proven anything yet.

## Issue tracker / GitHub

- Linear team `AegisIntelQuantivis` (issue prefix `QUAN`), project
  "Quantivis MVP". Pull issue context from Linear before starting —
  don't work from a paraphrase.
- One tracked issue per session where possible.
- Reference the issue number (e.g. `QUAN-15`) in commit messages.
- Update the issue status in Linear when done, if the MCP integration
  is connected in that session; otherwise flag it for Oluleke to update
  manually.
- GitHub repo: `aegisintellimited/quantivis` (private). Push
  authentication should happen directly on the VPS — do not relay
  GitHub tokens through a chat session with Claude.

## Architecture — read before proposing structural changes

The reference architecture is documented across the ADR lineage in
`docs/adr/`, with current synthesis in `docs/ARCHITECTURE.md`,
`docs/METHODOLOGY.md`, and `docs/DATA_MODEL.md`. `docs/DECISIONS.md` is a
concise decision index; Linear is the work-management source of truth.
Historical documentation is preserved under `docs/versions/v0.1/` and must
not be treated as the current architecture. Do not reopen a settled
ADR decision (modular monolith, Knowledge Base versioning, the Review
Gate, Control-ROI-vs-Investment-Analysis split, deferred Insurance/
Capital, uniform min/ml/max loss scaling, etc.) without first explaining
the genuine technical contradiction that requires it, identifying the
affected ADR, proposing the smallest necessary change, and waiting for
explicit approval before making a structural change.

---

# Addendum — Coding-agent operating model

Everything above this section still applies in full — risk tiers, the
plan-before-starting gate, Known Landmines, the verification standard,
data hygiene, all of it. This addendum defines how any coding or analysis
agent should operate when more than one tool may be used over the life of
the project.

## The split

- **Human / architecture direction**: Architectural decisions, approvals,
  scope boundaries, and acceptance decisions are established by the
  project owner and recorded in durable project artifacts.
- **Coding / implementation agent**: The agent executing approved work is
  responsible for inspecting the repository, implementing within scope,
  testing, committing, and reporting evidence according to this file.
- **Analysis / review agents**: Any agent performing investigation or review
  must distinguish findings from decisions and must not silently convert a
  review into implementation.
- **Linear** is the shared work-management record.
- **Git/GitHub** is the source of truth for repository state, commits and
  merge history.
- **This file and the current v1.0 documentation** provide durable operating
  and architectural context.

Different tools may be used at different times. No rule in this file depends
on a particular vendor, model, CLI, or agent product.

## What this means in practice, for whichever tool is reading this

1. **Before starting any non-trivial task, check recent git log and the
   relevant Linear ticket's current state directly** — don't assume you have
   the full picture because you have the file open.

2. **Do not assume a plan was approved unless the approval is visible
   somewhere durable** — a Linear ticket description, an approved project
   document, a commit record, or explicit current-session human approval.

3. **High-risk work still requires explicit human approval before
   implementation**, regardless of which tool is doing the work. If the
   approved plan is not clear, stop and ask rather than inferring approval.

4. **Findings belong in the durable project record.** If the agent has
   Linear access, verify the ticket's current state before updating it. If it
   does not, report the finding for the project owner to record.

5. **If evidence of work appears that the agent does not have context for** —
   an unfamiliar commit, an unreviewed working-tree change, or a Linear ticket
   referencing an unknown decision — stop and report it plainly rather than
   building on it or silently reconciling it.

6. **Uncommitted changes are not an implicit handover.** Do not assume another
   agent will understand or preserve speculative work. Either get it reviewed
   and committed or remove it according to the approved scope.

7. **A coding agent must not declare an architectural decision settled merely
   because implementation appears to work.** Architectural acceptance and
   milestone closure require the verification gates defined above.

## Current documentation entry point

For current Quantivis context, use:

1. `README.md`
2. `docs/PROJECT_PRINCIPLES.md`
3. `docs/ARCHITECTURE.md`
4. `docs/METHODOLOGY.md`
5. `docs/DATA_MODEL.md`
6. Relevant `docs/adr/` records
7. `docs/DECISIONS.md`
8. `docs/ROADMAP.md`

`docs/versions/v0.1/` is historical documentation and is not a current
architecture source unless the task explicitly concerns historical lineage.

