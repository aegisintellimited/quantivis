# Quantivis MVP v1.0.0 — Release Notes

**Release Identifier:** `v1.0.0`  
**Release Tag:** `v1.0.0`  
**Release Commit SHA:** `a377f9df4fdbe12d2aa7f50bc636551c8ce17c3c`  
**Release Date:** 2026-09-19  

---

## 1. Executive Summary

Quantivis MVP v1.0.0 represents the first formal commercial release of the Quantivis Cyber Risk Quantification & Investment Platform. Quantivis bridges cybersecurity posture assessments and board-level financial decision-making by calculating the financial value of a cybersecurity programme in clear, defensible monetary terms.

---

## 2. Included Capabilities

Quantivis v1.0.0 provides a complete end-to-end customer journey:
- **Tenant & Organisation Management:** Secure multi-tenant onboarding with role-based access control (CISO, Risk Analyst, Executive).
- **Assessment Profile & Cyber Budget:** Capture of organisation turnover, annual cyber budget, industry risk profile, and financial thresholds.
- **Control Intake Questionnaire:** Domain-oriented security questionnaire with standardised maturity ratings.
- **FAIR Calibration Engine:** Automated mapping of control maturity to FAIR parameters supported by the Quantivis Knowledge Base.
- **Human Review Gate:** Mandatory governance checkpoint enforcing human validation of assumptions prior to simulation.
- **Monte Carlo Risk Quantification:** 10,000-trial stochastic risk engine producing baseline and residual loss distributions (EAL, P95, P99).
- **Programme Value Analysis:** Defensible quantification of Estimated Financial Risk Reduction (EFRR) compared against actual annualised security expenditure.
- **Leave-One-Out Control Contribution:** Marginal contribution analysis attributing risk reduction share across controls while preserving non-linear programme interaction.
- **Actual Security Investment Tracking:** First-class registry of organisation CapEx (with amortisation schedules) and OpEx commitments.
- **Prospective What-If / Investment Analysis:** Interactive evaluation of proposed security control investments, prospective costing, net benefit, and remaining budget headroom.
- **Executive Board Report:** Board-ready narrative and visual summary designed for executive and audit committee presentation.
- **Authoritative Data Export:** Full multi-table structured JSON export and scenario-level CSV export.

---

## 3. Analytical Foundation

- **FAIR (Factor Analysis of Information Risk):** Strict adherence to the Open FAIR standard decomposing risk into Threat Event Frequency (TEF), Vulnerability (Susceptibility), and Loss Magnitude.
- **Monte Carlo Engine:** Authoritative, vectorised Python Monte Carlo simulation engine (`quantivis_core` v0.1.0) with deterministic seeding support.
- **Programme Value:** Clear epistemic separation between financial risk reduction (EFRR) and accounting expenditure; all loss metrics reported gross of insurance.
- **Control Contribution:** Non-causal marginal Leave-One-Out (LOO) methodology that allocates relative contribution share without claiming independent causality.
- **Prospective Investment Analysis:** Unified future-state counterfactual simulation with explicit CapEx/OpEx cost modelling and budget headroom tracking.
- **Analytical Provenance (ADR-022):** Deterministic SHA-256 canonical state fingerprinting and database schema tracking (`input_state_fingerprint`, `git_commit_sha`, `contract_version`).

---

## 4. Executive & Governance Output

- **Executive Report Page:** Print-ready, executive-optimised view synthesising baseline exposure, programme value, domain contributions, and recommended investments.
- **JSON Export (`/api/v1/assessments/{id}/export?format=json`):** Exhaustive analytical record containing assessment metadata, calibration inputs, simulation results, programme value, and provenance fingerprints.
- **CSV Export (`/api/v1/assessments/{id}/export?format=csv`):** Scenario-level risk reduction breakdown suitable for direct ingestion into executive financial spreadsheets.

---

## 5. Production & Operational Posture

- **HTTPS & TLS Termination:** Automated TLS certificate management via Caddy reverse proxy at `https://quantivis.aegisintel.ca`.
- **Static Production Frontend:** Production Nginx container serving compiled SPA assets with immutable cache-control headers and strict security policies.
- **Production Database:** Dedicated PostgreSQL 16 instance running on database `aeg8` with schema migration head `0012`.
- **Runtime Protection:** In-memory atomic token-bucket rate limiting (per-user and per-org) and monotonic TTL simulation mutex locks.
- **Automated Backup & Recovery:** Gzip-compressed automated backup harness (`scripts/backup_db.sh`) with 7-day retention and verified integrity testing.

---

## 6. Known Limitations (Accepted MVP Scope)

1. **Single Future State Analysis:** The What-If engine evaluates a single proposed control bundle per simulation run; multi-scenario side-by-side comparison is deferred.
2. **Gross of Insurance Reporting:** All financial loss values are reported gross of insurance recovery; net-of-insurance modelling is intentionally omitted from v1.0.0.
3. **Synchronous Simulation:** Simulation runs execute synchronously within HTTP timeouts (typically 2-4 seconds for 10,000 trials); background asynchronous job queues are omitted to maintain operational simplicity.
4. **Local Backup Storage:** Automated backups are stored locally on the production host; remote off-site cloud replication is scheduled for post-MVP.

---

## 7. Post-MVP Backlog (Deferred Items)

- **QUAN-23:** Advanced interactive drill-down charting.
- **QUAN-41:** Ephemeral quick-try demo affordance.
- **Off-Host Replication:** Encrypted S3/GCS backup mirroring.
- **Telemetry Ingestion:** Automated continuous EDR/SIEM API connectors.
- **Portfolio Analytics:** Multi-organisation enterprise rollup views.
