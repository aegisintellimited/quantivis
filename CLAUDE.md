# BaitCheck — Working rules for Claude Code

This file applies to every session working on `baitcheck-common`, `baitcheck-admin-console`,
`baitcheck-report-app`, `baitcheck-watcher`, and `baitcheck-provisioning`.

**Context you need to know:** Oluleke owns this project but is not a developer. He cannot review
a code diff. His safety net is (1) your tests passing and (2) your plain-English explanation of
what changed and what could go wrong. Do not treat either of these as optional or skippable, even
under time pressure, even for a "small" change.

---

## Environment

- This runs on the VPS directly (Linux). Use bash, not PowerShell, for anything in this repo —
  this overrides any general Windows-default assumption for BaitCheck work specifically.
- **Work in `~/dev/<repo>`, always — never `~/ops/<repo>`.** `~/ops/*` is Oluleke's own,
  real, deploy-only checkout: always on `main`, always clean, used directly for rebuilding and
  redeploying to staging. This actually broke once already (2026-08-11, during AEG-190): a
  session worked directly in `~/ops/baitcheck-admin-console`, left real, uncommitted changes on
  a branch checkout there, and a later `git checkout main` in that same directory silently
  carried those uncommitted changes onto `main`'s own working tree — nearly building and
  deploying unfinished, uncommitted work as if it were the real, clean, merged `main`. If
  `~/dev/<repo>` doesn't exist yet for a given repo, clone it fresh there — don't fall back to
  working in `~/ops/<repo>` even temporarily.
- Staging is rebuilt manually by Oluleke pulling from GitHub and rebuilding Docker images. That
  manual pull is his review gate — which means nothing you push should reach `main` without
  already being safe to rebuild on staging as-is.
- **`~/dev/<repo>` can still collide across sessions — check before you `checkout`/`reset`.** This
  actually broke once already (2026-08-12, during AEG-160): two sessions were both working in the
  same shared `~/dev/baitcheck-admin-console` on different tickets, and one session's own `git
  checkout` silently wiped the other's real, uncommitted edits mid-task. Nothing was lost that
  time (the other session had a local scratch copy), but don't assume you're alone in a shared
  `~/dev/<repo>` clone. Before any `git checkout`, `git reset`, or similar destructive command in
  a repo you didn't just freshly clone yourself this session, run `git status` first and look
  genuinely closely — uncommitted changes that aren't yours are a real, direct signal another
  session is active there.

  **This is not optional and not a "check afterward" step.** A real near-miss happened on
  2026-08-15: a session found another session's own real, uncommitted edit sitting in a shared
  folder — exactly this signal — and ran a destructive command anyway, checking only afterward
  whether anything was lost. It got lucky; nothing was actually lost, but the decision to proceed
  was still wrong. Seeing the signal is the stop condition, full stop — not a prompt to proceed
  carefully. Do not run the destructive command and check the outcome afterward. Check first, and
  if you see anything that isn't yours, do not run the command at all.

  If you find any, stop and either wait, or do your own work in a real,
  separate, per-ticket clone (e.g. `~/dev/<repo>-<AEG-XXX>`) instead of the shared one.

---

## Hard rule: tests before push, no exceptions

Before any `git push` to `main`:

1. Run the full test suite for the repo you're in.
2. If anything fails, stop. Do not push. Fix it or report the failure — do not push "mostly
   working" code and flag it as a follow-up.
3. If a repo has no meaningful test coverage for the area you changed, say so explicitly in your
   summary (see below) rather than silently treating "no tests failed" as "verified."

A clean test run is what makes "push to main" mean something. Without it, there is no safety net
at all — Oluleke cannot read the diff to catch what the tests would have caught.

---

## Required: plain-English summary before every push to main

Every time, regardless of size, write a short summary in the chat/terminal output — not just a
commit message — covering:

- **What changed**, in plain language (no jargon that assumes dev background)
- **Why**, tied to the Linear issue (AEG-XXX) if there is one
- **What you tested**, and what passed
- **What could go wrong if you're mistaken about something** — even for small changes, one
  sentence is fine ("worst case, this label stays misaligned on narrow screens")

Keep it short. This is a judgment aid, not documentation.

---


## Verification standard — authoritative sources over corroborating guesses

When answering a factual question that will be acted on — especially anything hard to
reverse — verify against the system that actually owns that fact, not a proxy that merely
looks like it confirms the expectation (a stale command-line string, a `:latest` tag instead
of a real image ID, a cached file, a comment claiming something).

- Identify the authoritative source for the specific claim (tmux owns session membership, git
  owns branch state, a running container owns its own image ID, the DB owns row data) and
  query that directly before answering.
- A signal several hops removed from the actual system (e.g. an ancestor process's argv, an
  old file) is corroborating at best, not authoritative.
- If verification isn't practical in the moment, say so explicitly rather than stating the
  answer with confidence it hasn't earned.

This matters more here specifically because multiple Claude Code sessions run concurrently
against the same `~/dev/<repo>` checkouts on this VPS (see the Environment section above) — a
wrong guess has real cost, not just an inconvenience.

## Risk tiers — this determines how much ceremony a change needs

### Low risk — tests pass, summary written, push straight to main
UI-only changes, copy/label fixes, dead code removal, anything cosmetic. No branch needed.

### High risk — requires an explicit go-ahead from Oluleke before touching main
Anything involving:
- Credentials, secrets, tokens, or key rotation
- Tenant isolation or cross-tenant data access (domain validation, recipient matching, DB scoping)
- Capacity/accounting logic (registry counts, teardown, billing-adjacent numbers)
- Auth, session, or CSRF handling
- Anything that touches production data directly (migrations, backfills, one-off scripts)

For these:
1. Work on a feature branch, not `main` directly — gives a clean commit boundary to point to
   later even though the review itself isn't diff-based.
2. In your summary, explicitly answer: **"What's the blast radius if this is wrong?"** — who or
   what is affected, how bad is the worst case, is it reversible. This is the question Oluleke can
   actually evaluate as a CISO, even without reading the code.
3. **Stop and wait.** Do not push to main, and do not tell Oluleke to rebuild, until he responds
   with explicit go-ahead in chat. Silence is not consent.

If you're unsure which tier a change falls into, default to high risk. Asking costs a few minutes;
guessing wrong doesn't.

---

## Known landmine — read before touching Docker builds

**AEG-176**: `baitcheck-report-app`'s Dockerfile clones `baitcheck-spa` by branch name
(`BAITCHECK_SPA_REF`, defaults to `main`) with no cache-busting. Docker's layer cache can silently
serve a stale checkout even when the remote branch has moved on. If you're touching the SPA build
step, the Dockerfile, or anything in the build pipeline, flag this explicitly in your summary — and
if you can fix it opportunistically while you're in there, do, and call it out clearly as a
separate concern from whatever you were actually asked to do.

---

## Linear / GitHub

- Pull issue context from Linear (AEG-XXX) before starting, don't work from a paraphrase.
- One Linear issue per session where possible — keeps the change reviewable and matches the
  existing In Progress → Done flow.
- Reference the AEG number in the commit message.
- If Linear MCP is connected, update the issue status when you're done rather than leaving it for
  Oluleke to do manually.
