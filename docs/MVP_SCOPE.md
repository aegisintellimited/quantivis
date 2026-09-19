# Quantivis MVP Scope Freeze — v1.0.0

**Status:** Authoritative & Frozen  
**Release Identifier:** `v1.0.0`  
**Release Tag:** `v1.0.0`  
**Release Commit SHA:** `a377f9df4fdbe12d2aa7f50bc636551c8ce17c3c`  
**Release Date:** 2026-09-19  

---

## 1. Objective

This document establishes the formal, frozen scope boundary for Quantivis MVP v1.0.0. Engineering development on v1.0.0 is closed. No new features, architectural refactoring, or contract modifications may be introduced into the v1.0.0 baseline.

---

## 2. Included in v1.0.0

The following capabilities are formally verified, accepted, and released in v1.0.0:

1. **Assessment and Organisation Setup**
   - Multi-tenant organisation isolation with membership management.
   - Assessment profile definition including industry, currency, and financial thresholds.

2. **Cyber Budget & Profile Governance**
   - Authoritative annual cyber budget capture (`annual_cyber_budget`, `annual_revenue`).
   - Profile-driven budget headroom calculation.

3. **Questionnaire & Evidence Intake**
   - Structured control questionnaire covering key security domains.
   - Maturity grading (`basic`, `intermediate`, `advanced`, `not_implemented`).

4. **FAIR Calibration**
   - Knowledge-base grounded mapping of control maturity to FAIR parameters (TEF, Vulnerability, Loss Magnitude).
   - Scenario-level calibration parameter derivation.

5. **Human Review Gate**
   - Mandatory governance gate requiring human analyst/CISO sign-off before simulation execution.
   - Review audit trail including reviewer identity, decision, rationale, and timestamp.

6. **Monte Carlo Simulation Engine**
   - Authoritative Python-based FAIR Monte Carlo simulation engine (`quantivis_core` v0.1.0).
   - Inherent baseline and residual risk distributions, Expected Annual Loss (EAL), P95, and P99 metrics.

7. **Programme Value**
   - Financially grounded measurement of security programme impact: Estimated Financial Risk Reduction (EFRR).
   - Comparison of EFRR against Annualised Actual Security Investment to model Net Programme Value and Cost-Effectiveness Ratio.

8. **Control Contribution (Marginal Analysis)**
   - Leave-One-Out (LOO) marginal analysis allocating relative contribution share across implemented controls and domains.
   - Explicit preservation of unallocated programme interaction ($I_{\text{prog}}$) without claiming standalone causal attribution.

9. **Actual Security Investment Tracking**
   - First-class tracking of actual CapEx (with amortisation schedules) and OpEx spend.
   - Alignment of security investments with assessed organisation assets.

10. **Prospective What-If / Investment Analysis**
    - Unified future-state counterfactual simulation evaluating proposed control upgrades.
    - Prospective CapEx/OpEx costing, modelled net benefit, cost-effectiveness, and budget headroom analysis without database pollution.

11. **Executive Reporting**
    - Board-level executive report presenting financially interpretable risk metrics, programme value bridge, and investment decisions.
    - Print-ready and responsive web presentation.

12. **Authoritative JSON & CSV Export**
    - Multi-table structured JSON export with full analytical provenance.
    - Executive scenario-level CSV export for downstream spreadsheet analysis.

13. **Analytical Provenance & Versioning (QUAN-71 / ADR-022)**
    - Canonical state SHA-256 fingerprinting.
    - Database migration `0012` tracking `input_state_fingerprint`, `git_commit_sha`, and `contract_version`.

14. **Runtime Protection (QUAN-70 / ADR-022)**
    - Dual-dimension atomic rate limiting (user and organisation ceilings).
    - Monotonic TTL simulation concurrency locking preventing race conditions and resource exhaustion.

15. **Production Deployment & Hardening**
    - Fully containerised architecture (Nginx static frontend, FastAPI backend, PostgreSQL 16 `aeg8`, Caddy TLS reverse proxy).
    - Hardened secrets management, strict CORS, and automated daily backup verification.

---

## 3. Explicitly Post-MVP / Deferred

The following items are deliberately deferred from v1.0.0 and preserved for post-MVP consideration:

1. **QUAN-23: Advanced Interactive Charting**
   - Dynamic drill-down chart visualisations beyond standard responsive board presentation.
2. **QUAN-41: Quick-Try Demo Affordance**
   - Ephemeral sandbox/self-service guest workspace without formal user registration.
3. **Off-Host Encrypted Backup Replication**
   - S3/GCS remote bucket synchronisation with envelope encryption for off-site disaster recovery.
4. **Legacy Table Deprecation**
   - Final physical removal of unused legacy tables (`assessments_legacy`, etc.) following customer migration cycles.
5. **Additional Deliberately Deferred Linear Items**
   - Automated continuous SIEM/EDR API telemetry ingestion.
   - Net-of-insurance financial modelling and cyber insurance recovery calculations.
   - Microservice decomposition of the analytical engine.

---

## 4. Engineering Freeze Rules

1. No feature additions to v1.0.0.
2. No architecture or database schema modifications without a formal minor/major release (`v1.1.0+`).
3. No speculative refactoring of working code.
4. All customer feedback from pilot engagements must be triaged and captured in the product backlog before implementation.
