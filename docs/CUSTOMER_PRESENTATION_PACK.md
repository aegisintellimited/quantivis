# Quantivis MVP v1.0.0 — Customer Presentation & Pilot Engagement Pack

**Document Version:** 1.0  
**Target Audience:** Prospective Customers, CISOs, Chief Risk Officers, CFOs, Board Audit Committees  
**Platform URL:** [https://quantivis.aegisintel.ca](https://quantivis.aegisintel.ca)  
**Release Baseline:** `v1.0.0` (`a377f9df4fdbe12d2aa7f50bc636551c8ce17c3c`)  

---

## 1. Quantivis One-Page Product Overview

### Executive Problem Statement
> *«Cybersecurity teams spend substantial capital every year, but executive leadership and boards often lack a financially grounded, defensible way to understand the economic return and risk reduction delivered by that investment.»*

### What Quantivis Does
Quantivis is a specialized Cyber Risk Quantification (CRQ) and Financial Decision-Support Platform. Built on the Open FAIR standard and vectorised Monte Carlo simulation, Quantivis bridges technical security posture and corporate capital allocation.

```
Technical Security Posture → Calibrated FAIR Scenarios → Monte Carlo Risk Model
                                                                   ↓
Executive Board Report   ← Prospective What-If Analysis ← Programme Value & Marginal ROI
```

### Core Value Drivers
- **Defensible Exposure in Currency:** Translates technical vulnerabilities into Expected Annual Loss (EAL), P95, and P99 metrics in the organization's reporting currency (e.g., NGN, USD, GBP).
- **Security Programme Value:** Quantifies the *Estimated Financial Risk Reduction (EFRR)* achieved by the existing security programme against annualised actual security spend.
- **Marginal Control Contribution:** Uses Leave-One-Out (LOO) marginal analysis to show which controls and security domains contribute most to risk reduction, while preserving non-linear programme interaction effects.
- **Interactive Investment Decisioning ("What-If"):** Allows leadership to evaluate prospective security proposals, estimating prospective cost, risk reduction, modelled net benefit, and remaining budget headroom *before* committing capital.
- **Epistemic Integrity & Governance:** Enforces mandatory human review gates, deterministic regression contracts, and immutable SHA-256 analytical provenance.

---

## 2. Founder-Led Demo Script (10–15 Minutes)

### Stage 1: The Business Problem (2 Minutes)
- **Speaker:** *"Good morning. Every CISO faces the same boardroom challenge: IT security presents heat maps with reds and ambers, while the CFO asks, 'We gave you ₦750M last year—what financial risk did that actually eliminate?' Quantivis was built to answer that question rigorously."*
- **Action:** Open browser to [https://quantivis.aegisintel.ca](https://quantivis.aegisintel.ca).

### Stage 2: Establish the Organisation & Budget (1.5 Minutes)
- **Log In:** `analyst@gatewaybank.demo` (or `ciso@gatewaybank.demo`).
- **Show:** Organisation workspace for **Gateway Bank Plc**.
- **Key Points:**
  - Annual Turnover: ₦500 Billion
  - Annual Cyber Budget: ₦1.2 Billion
  - Currency: NGN
- **Narrative:** *"Quantivis roots all quantification in the organization's commercial context and fiscal constraints."*

### Stage 3: Evidence, Assumptions & The Human Review Gate (2 Minutes)
- **Navigate to:** Assessment Profile & Calibration.
- **Show:**
  - Control maturity grading across security domains (Identity, Email, Application, Detection).
  - FAIR parameter mappings (Threat Event Frequency, Vulnerability, Primary Loss).
  - **Human Review Gate:** Highlight the formal sign-off block showing reviewer identity, validation timestamp, and accepted assumptions.
- **Narrative:** *"Quantivis strictly separates evidence from assumptions. We never run simulations on unverified data—every input must pass through an explicit Human Review Gate."*

### Stage 4: Stochastic Risk Quantification (2 Minutes)
- **Navigate to:** Simulation Results / Loss Distribution.
- **Show:**
  - Baseline Inherent EAL: **₦135.6 Billion** (loss distribution without controls).
  - Current Residual EAL: **₦10.4 Billion** (current operating state).
  - 10,000 Monte Carlo trials; P95 and P99 tail risk metrics.
- **Narrative:** *"Here is the stochastic reality of cyber loss. Rather than a single guess, we evaluate 10,000 probabilistic scenarios gross of insurance."*

### Stage 5: Measuring Programme Value (2.5 Minutes)
- **Navigate to:** Programme Value Bridge.
- **Show:**
  - **Estimated Financial Risk Reduction (EFRR):** ₦125.2 Billion
  - **Annualised Actual Security Investment:** ₦750.4 Million (amortised CapEx + OpEx)
  - **Modelled Net Programme Value:** ₦124.4 Billion
  - **Cost-Effectiveness Ratio:** 166.8x
- **Narrative:** *"For the first time, leadership sees the economic impact of their security investments. This is not an accounting claim of cash profit—it is the modelled financial loss avoided by maintaining the current control baseline."*

### Stage 6: Control Contribution (Leave-One-Out) (2 Minutes)
- **Navigate to:** Control Contribution drill-down.
- **Show:**
  - Identity & Access controls (MFA: 39.8% share, PAM: 31.3% share).
  - Application Security (WAF: 14.5% share).
  - Unallocated Programme Interaction ($I_{\text{prog}}$: 89.3%).
- **Narrative:** *"We perform Leave-One-Out marginal analysis. Notice we explicitly report unallocated programme interaction—because in enterprise security, controls reinforce each other and cannot be reduced to simplistic standalone claims."*

### Stage 7: Prospective "What-If" Investment Analysis (2.5 Minutes)
- **Navigate to:** Investment Analysis / What-If.
- **Show:**
  - Propose upgrading Multi-Factor Authentication to Advanced hardware tokens.
  - Enter prospective CapEx (₦25M amortised over 3 years) and OpEx (₦5M/yr).
  - Execute counterfactual simulation.
  - **Output:** Decision Readiness card, Modelled Risk Delta, Prospective Cost, Net Benefit, and Remaining Budget Headroom.
- **Narrative:** *"Before spending capital, leadership can model proposed future states. Quantivis simulates the unified counterfactual state and checks budget headroom against the cyber budget."*

### Stage 8: Executive Board Report (1.5 Minutes)
- **Navigate to:** Executive Report (`/assessments/{id}/executive-report`).
- **Show:**
  - Clean, print-optimised board artifact.
  - Complete provenance hash (`a377f9df...`) verifying model reproducibility.
  - JSON & CSV instant exports.
- **Closing Statement:** *"Quantivis connects technical cybersecurity evidence directly to board-level financial decisions. We provide defensible numbers, clear assumptions, and complete transparency."*

---

## 3. Demo Credentials & Environment Reference

| Role | Username | Password | Purpose |
| :--- | :--- | :--- | :--- |
| **CISO** | `ciso@gatewaybank.demo` | `GatewayDemo2026!` | Strategic executive overview, Review Gate sign-off |
| **Risk Analyst** | `analyst@gatewaybank.demo` | `GatewayDemo2026!` | Day-to-day questionnaire, calibration, What-If modelling |
| **Executive** | `executive@gatewaybank.demo` | `GatewayDemo2026!` | Board reporting, export, and budget monitoring |

- **Designated Demo Organisation:** `Gateway Bank Plc`
- **Assessment Profile:** Approved Baseline Assessment (Commercial Banking profile)
- **Data Integrity Guarantee:** All demonstration data is strictly synthetic and anonymised.

---

## 4. Product Architecture Overview

```
                          [ Client Browser / Executive User ]
                                         │
                                  HTTPS (TLS 1.3)
                                         ▼
                             [ Caddy Reverse Proxy ]
                            (Port 80/443 Auto-TLS)
                                    ┌────┴────┐
                       Static SPA   │         │   API Requests
                                    ▼         ▼
               [ Nginx Static Frontend ]   [ FastAPI Application Service ]
                  (Compiled React SPA)        ├─ Rate Limiter (Dual Quota)
                                              ├─ Simulation Lock (Mutex)
                                              ├─ Provenance SHA-256 Engine
                                              └─ quantivis_core (Monte Carlo)
                                                      │
                                                      ▼
                                          [ PostgreSQL 16 (aeg8) ]
                                          (Schema Migration Head: 0012)
```

---

## 5. First-Customer Pilot Structure (4-Week Programme)

A structured 4-week engagement designed to validate decision usefulness without operational disruption.

```
Week 1: Scoping & Intake ──▶ Week 2: Calibration & Review ──▶ Week 3: Simulation & Value ──▶ Week 4: Board Presentation
```

### What the Customer Provides
1. **Assessment Metadata:** Organization profile, reporting currency, turnover, and annual cyber budget envelope.
2. **Security Controls Posture:** Existing control questionnaire responses or framework mapping (ISO 27001, NIST CSF, or CIS Controls).
3. **Financial Investment Inputs:** Summary of actual annual security CapEx (major tooling/infrastructure) and OpEx (licensing, MSSP, headcount).
4. **Governance Participants:** Designated CISO/Security Lead and Senior Risk/Financial Analyst for the Review Gate.

### What Quantivis Produces
1. **Authoritative Inherent & Residual Risk Baseline:** Expected Annual Loss distribution with P95/P99 tail exposure.
2. **Quantified Programme Value:** Defensible monetary proof of risk reduction achieved by current investments.
3. **Marginal Control Attribution:** Ranking of current controls by relative contribution share.
4. **Prospective Investment Scenarios:** 1 to 3 evaluated What-If proposals with prospective cost, net benefit, and headroom calculations.
5. **Executive Board Report & Export Artifacts:** Print-ready board deck and multi-table structured datasets.

### Pilot Success Criteria
- **Analytical Usefulness:** Leadership agrees the loss distribution represents credible organizational exposures.
- **Evidence Quality:** Clear audit trail connecting control ratings to FAIR parameters.
- **Decision Utility:** Prospective What-If analysis clarifies at least one upcoming budget decision.
- **Executive Communication:** Board report is validated by C-suite stakeholders as financially interpretable.

---

## 6. Customer Feedback Capture & Boundary Governance

All customer feedback during pilot engagements is captured and categorized using a strict governance boundary:

| Feedback Category | Description | Triage Path |
| :--- | :--- | :--- |
| **Bug** | Functional regression or unexpected error in accepted v1.0.0 features | Hotfix patch branch (`v1.0.1`) |
| **Usability Issue** | Workflow friction, labeling ambiguity, or navigation difficulty | Priority triage for v1.1.0 |
| **Missing Capability** | Requests for features outside v1.0.0 (e.g., multi-scenario comparison) | Scoped into Post-MVP roadmap |
| **Analytical Requirement** | Requests for custom loss distributions or alternative calibration models | Methodological review with ADR |
| **Reporting Requirement** | Custom executive deck formats or slide exports | Scoped for v1.1.0 reporting suite |
| **Integration Requirement**| Direct connectors to ServiceNow, Jira, Tenable, Splunk, CrowdStrike | Post-MVP Enterprise Integration tier |
| **Commercial Requirement** | Deployment topology, SLA, or licensing terms | Founder/Commercial team engagement |

*Rule:* Customer feedback is captured and triaged first. No engineering modifications are applied directly to v1.0.0 without formal backlog prioritization.

---

## 7. Contact & Commercial Follow-up

- **Organisation:** Aegis Intellimited
- **Product Portal:** [https://quantivis.aegisintel.ca](https://quantivis.aegisintel.ca)
- **Primary Technical Contact:** `oluleke@aegisintel.com.ng`
- **Commercial Inquiries:** `commercial@aegisintel.com.ng`
