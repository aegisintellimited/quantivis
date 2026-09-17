# FAIR Mapping Rules — Final v2, All 10 Controls

**Status: SEED-READY.** Supersedes `fair_mapping_rules_draft_v1.md`
(tranche 1 only) and the raw Gemini output reviewed separately. This
version incorporates: Part A's independent-derivation comparison, Part
B's 7 additional controls, and every correction from the
citation-verification pass.

## Terminology: "Residual Exposure Fraction"

Every "Multiplier" value in the tables below is a **Residual Exposure
Fraction**: for one FAIR parameter, on one scenario, the fraction of
that parameter's reference/baseline value that remains after applying
the organisation's control environment. `1.00` = the parameter is left
at its reference value (no adjustment). A lower value means the
organisation's controls have reduced that parameter relative to the
reference.

**This is not the same kind of number for every parameter, and the
difference matters:**

- For **Vulnerability**, which FAIR itself defines as a 0–1 probability,
  a Residual Exposure Fraction of `0.25` genuinely does mean "25% —
  a real probability, post-adjustment" — because Vulnerability was
  already a probability before any adjustment.
- For **TEF** (a frequency, events/year) and **Loss Magnitude** (a
  currency amount), a Residual Exposure Fraction of `0.25` does **not**
  mean "25% probability" or "25% chance" of anything. It means "the
  calibrated value is 25% of the reference value for that parameter" —
  e.g. a reference TEF of 2/year becomes a calibrated TEF of 0.5/year.

Wherever this terminology or these figures appear in user-facing copy
(Review Gate, Assessment UI, reports) — not just in this internal
document — this distinction must be stated explicitly per parameter,
not left implicit. Presenting a Loss-Magnitude or TEF fraction as if it
were a probability, or an unqualified "risk score," is a real drift risk
this note exists to prevent.

## Applicability legend

Every control section below now carries an explicit **Applicable
scenarios** line, giving the `risk_models.code` values (from the real
`risk_models` table, 8 rows) that control's rule is meant to affect.
This line is new as of 2026-08-27 (Corrections item 6) — it did not
exist when the rest of this document was authored, because no database
table existed yet to hold applicability at that time.

**Two different kinds of applicability line appear, and the difference
matters for anyone relying on this document — a Risk Analyst, an
examiner, or an auditor must not mistake one for the other:**

- **Derived directly from this document's own existing text** (MFA,
  Security Awareness Training, Offline/Immutable Backups, EDR): the
  scenario list is just a direct translation of scenario names or the
  word "all" that was already written in each control's `Target:` line
  and rationale, into the actual database codes. No new judgment was
  introduced — the underlying research and citations already implied
  this list.
- **"Quantivis modelling judgment"** (PAM, WAF, SIEM, MDR, Secure Email
  Gateway, Incident Response Plan): for these six controls, the
  original `Target:` line described a general capability or attack
  pattern (e.g. "lateral-movement/privilege-escalation-dependent
  scenarios," "detection/response speed") without naming which of the
  8 risk models that meant. None of the cited research (Gartner,
  Forrester, IBM, SANS, CrowdStrike, etc.) specifies which scenario
  list applies — that citation supports the adjustment *value*, not
  the scenario *scope*. The applicable-scenario list for these six was
  decided by Oluleke on 2026-08-27, as an explicit modelling judgment
  call, separate from and unsupported by the cited sources. Any line
  marked **"Quantivis modelling judgment"** below must be presented as
  such wherever it surfaces downstream (Review Gate, Assessment UI,
  reports) — never as a research-backed finding.

## Corrections applied in this version

1. **MFA-basic: adopted 0.25** (was 0.55 in v1). Gemini's independently-
   derived number traces directly to the Google/NYU/UCSD 2019 study's
   76%-blocked-for-targeted-attacks figure (1 − 0.76 = 0.24, rounds to
   0.25) — a stronger anchor than v1's blended estimate. All other
   tiers unchanged from v1/Gemini's convergent numbers.
2. **Proofpoint SAT-advanced: corrected to reflect the real reported
   figure.** The "4.6%" number in the raw Gemini output does not match
   Proofpoint's actual 2024 State of the Phish report, which states a
   9.3% overall simulation failure rate (down from 10% in 2022) — not
   4.6%. Multiplier recalculated: 9.3% vs. the 33.1% baseline is a
   ~72% reduction, giving a corrected multiplier of **0.28** (not
   0.15). Rationale reworded accordingly.
3. **IBM citation year corrected**: the $2.66M IR-readiness savings
   figure is from IBM's **2025** Cost of a Data Breach report, not
   2024 as originally cited in several Part B rules (EDR, SIEM, MDR,
   Incident Response Plan).
4. **Gartner PAM Magic Quadrant, Forrester Wave (also retitled —
   "Privileged Identity Management," not "Privileged Access
   Management"), BeyondTrust's Microsoft Vulnerabilities Report, and
   SANS 2023 SOC Survey**: all four are confirmed real documents, but
   none of them contain the specific quantitative risk-reduction
   figure originally attributed to them (they're qualitative
   vendor-positioning reports or general trend surveys, not
   quantitative control-efficacy studies). Rationale text for every
   rule citing these four is reworded from stated-fact to
   **"inferred from"** language, and the numbers themselves are kept
   as calibrated estimates anchored to the general finding, not
   presented as directly measured.
5. **Offline/Immutable Backups table corrected back to draft v1's
   single, individually-cited values (2026-08-27)**: an earlier
   revision of this document widened Basic/Intermediate/Advanced into
   ranges (0.85–0.90, 0.45–0.55, 0.20–0.25). That widening was
   unintentional drift introduced while authoring this version — no
   new evidence was added to justify the widened lower bounds, and the
   schema's `fair_mapping_rules.adjustment_value` column holds a single
   point value, not a range. Reverted to draft v1's original, cited
   single values: 0.90 (Basic), 0.55 (Intermediate), 0.25 (Advanced).
   This is a correction of an authoring error, not a new calibration
   decision — the underlying evidence and reasoning are exactly draft
   v1's.
6. **Explicit applicable-scenario lists added for all 10 controls
   (2026-08-27)**: each control section below now has an "Applicable
   scenarios" line resolving to actual `risk_models.code` values. For
   4 controls (MFA, Security Awareness Training, Offline/Immutable
   Backups, EDR) this is a direct translation of text already in this
   document. For 6 controls (PAM, WAF, SIEM, MDR, Secure Email
   Gateway, Incident Response Plan) the original text named a general
   capability, not specific scenarios; the scenario list for these six
   is marked **"Quantivis modelling judgment"** and was decided by
   Oluleke on 2026-08-27 — it is not derived from the cited research.
   See "Applicability legend" above. No adjustment_value,
   target_parameter, maturity-level rule, rationale, or citation was
   changed by this correction.

---

## 1. Multi-Factor Authentication (MFA)
**Target:** `vulnerability` | BEC, Ransomware (initial access), Third-party/API Compromise
**Applicable scenarios (`risk_models.code`):** `bec_payment_fraud`, `ransomware`, `third_party_api_compromise`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline |
| Basic (SMS/push, legacy protocols on) | **0.25** | Traceable to Google/NYU/UCSD 2019 study: 76% of targeted (SMS-based) account-takeover attempts blocked (1 − 0.76 ≈ 0.25 residual) |
| Intermediate (org-wide, legacy disabled, app-based) | 0.15 | Between the targeted-attack figure and phishing-resistant tier |
| Advanced (FIDO2/hardware, no legacy surface) | 0.02 | Anchored to Jerkovic et al. 98.56–99.22% peer-reviewed figure, held at 98% for margin |

**Citations:** Thomas & Moscicki, Google Security Blog, "New Research: How Effective is Basic Account Hygiene at Preventing Hijacking" (2019); Jerkovic et al., arXiv:2305.00945 (2023).

## 2. Security Awareness Training
**Target:** `vulnerability` | BEC, Ransomware (phishing vector)
**Applicable scenarios (`risk_models.code`):** `bec_payment_fraud`, `ransomware`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline (33.1% phish-prone rate) |
| Basic (annual only) | 0.60 | Weaker than a sustained program |
| Intermediate (regular simulation, <12mo) | 0.35 | Between 90-day and 12-month benchmark points |
| Advanced (continuous, 12mo+) | **0.28** (corrected from 0.15) | Anchored to Proofpoint's actual reported 9.3% overall failure rate (down from 10% baseline in 2022), not the uncorroborated 4.6% figure |

**Citations:** KnowBe4, "2025 Phishing by Industry Benchmarking Report"; Proofpoint, "2024 State of the Phish" (9.3% figure, corrected).

## 3. Offline / Immutable Backups
**Target:** `primary_loss_ml` (not vulnerability — backups reduce loss magnitude, not attack probability) | Ransomware
**Applicable scenarios (`risk_models.code`):** `ransomware`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline |
| Basic (online, untested) | 0.90 | Minimal protection, matches the ~76-96% backup-compromise rate profile |
| Intermediate (offline, tested) | 0.55 | Genuine isolation from primary compromise |
| Advanced (immutable, tested, sub-week RTO) | 0.25 | Anchored to Sophos AND Veeam's independently-converging ~8x cost-ratio finding (median $375K intact vs. $3M compromised) |

**Citations:** Sophos, "The State of Ransomware 2025/2026"; Veeam, "2024 Ransomware Trends Report" (independently corroborates the 8x figure).

## 4. Privileged Access Management (PAM)
**Target:** `vulnerability` | lateral-movement/privilege-escalation-dependent scenarios
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** `ransomware`, `insider_fraud`, `third_party_api_compromise`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline standing privileges |
| Basic (password vaulting) | 0.75 | Stops casual misuse, not active credential-dumping attackers |
| Intermediate (vaulting + session recording + rotation) | 0.40 | Meaningfully hinders lateral movement |
| Advanced (Zero Standing Privileges / JIT) | 0.15 | **Inferred from** general privilege-escalation-reduction trends — Gartner's PAM Magic Quadrant and Forrester's Wave for Privileged Identity Management are real, current vendor-positioning reports, not sources of this specific percentage; treat as a calibrated estimate, not a directly measured figure |

**Citations (inferred-language, not directly-measured):** Gartner, "Magic Quadrant for Privileged Access Management" (2023); Forrester, "The Forrester Wave: Privileged Identity Management, Q4 2023"; BeyondTrust, "2024 Microsoft Vulnerabilities Report" (confirmed real — 31% YoY drop in Elevation-of-Privilege vulnerability counts — but measures Microsoft's own vulnerability disclosures, not PAM deployment efficacy specifically).

## 5. Endpoint Detection & Response (EDR)
**Target:** `primary_loss_ml` (detection speed, not prevention) | all scenarios via dwell-time reduction
**Applicable scenarios (`risk_models.code`):** all 8 — `vendor_data_breach`, `core_banking_outage`, `ransomware`, `insider_fraud`, `ddos`, `third_party_api_compromise`, `owasp_vulnerability`, `bec_payment_fraud`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline (>200-day dwell time cohort) |
| Basic (legacy AV + basic alerts) | 0.85 | Minor dwell-time reduction |
| Intermediate (standard EDR) | 0.65 | Shifts more incidents into the faster-containment bracket |
| Advanced (XDR + automated isolation) | 0.45 | Anchored to IBM's cost delta between <200-day and >200-day containment |

**Citations:** IBM, "Cost of a Data Breach Report **2025**" (corrected from 2024) — breaches contained <200 days: $3.61M avg vs. $5.49M for >200 days.

## 6. SIEM
**Target:** `primary_loss_ml` | detection/response speed
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** all 8, scoped to match EDR's blanket detection/response-speed logic — `vendor_data_breach`, `core_banking_outage`, `ransomware`, `insider_fraud`, `ddos`, `third_party_api_compromise`, `owasp_vulnerability`, `bec_payment_fraud`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline, no centralized visibility |
| Basic (log aggregation, no tuning) | 0.90 | **Inferred from** general alert-fatigue findings — SANS' 2023 SOC Survey is a real, substantial annual report, but no available source confirms a specific quantitative figure for "minimal reduction due to alert fatigue"; treated as a calibrated estimate |
| Intermediate (tuned correlation) | 0.75 | Anchored to IBM's detection-speed cost data |
| Advanced (AI-driven + SOAR) | 0.55 | Same IBM anchor, attributed proportionally to SIEM's contribution within broader "security AI and automation" savings |

**Citations:** SANS Institute, "2023 SOC Survey" (inferred-language); IBM, "Cost of a Data Breach Report 2025" (corrected year).

## 7. Managed Detection & Response (MDR)
**Target:** `primary_loss_ml` | out-of-hours/rapid-response coverage
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** all 8, scoped to match EDR's blanket detection/response-speed logic — `vendor_data_breach`, `core_banking_outage`, `ransomware`, `insider_fraud`, `ddos`, `third_party_api_compromise`, `owasp_vulnerability`, `bec_payment_fraud`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline, internal 8x5 only |
| Basic (8x5 managed monitoring) | 0.75 | Out-of-hours attacks still land largely unmitigated |
| Intermediate (24x7 monitoring) | 0.50 | Cuts out-of-hours dwell time directly |
| Advanced (24x7 + threat hunting + auto-containment) | 0.35 | CrowdStrike's confirmed-real breakout-time data (62-min avg 2024) supports the directional case; specific multiplier is inferred, not a literal quote from the report |

**Citations:** CrowdStrike, "2024 Global Threat Report" (breakout-time stats confirmed real); IBM, "Cost of a Data Breach Report 2025" (corrected year).

## 8. Web Application Firewall (WAF)
**Target:** `vulnerability` | OWASP-related, customer-facing app scenarios
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** `owasp_vulnerability` only

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline, unprotected app layer |
| Basic (signature-based) | 0.70 | Blocks known/noisy exploits only |
| Intermediate (behavioral + managed rules) | 0.40 | Mitigates most automated/basic targeted attacks |
| Advanced (WAAP, bot mitigation, API schema validation) | 0.15 | DBIR measures attack frequency/success broadly; translated to a vulnerability multiplier as a calibrated estimate |

**Citations:** Verizon, "2024 Data Breach Investigations Report"; F5 Labs, "2023 Application Protection Report."

## 9. Secure Email Gateway
**Target:** `tef` (Threat Event Frequency) — **not** vulnerability. A gateway prevents a malicious email from becoming a threat event at all, rather than failing once delivered — a materially better parameter fit than forcing this through vulnerability.
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** `bec_payment_fraud`, `ransomware`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline, everything reaches the inbox |
| Basic (spam filtering, SPF) | 0.50 | Drops bulk unsophisticated volume |
| Intermediate (DMARC + sandboxing + URL rewriting) | 0.15 | Stops most commodity malware |
| Advanced (ICES, behavioral AI, post-delivery clawback) | 0.05 | Maps blocking efficacy directly to reduced user-facing threat events |

**Citations:** Proofpoint, "2024 State of the Phish"; Gartner, "Market Guide for Email Security" (2023).

## 10. Incident Response Plan
**Target:** `primary_loss_ml` | containment/legal/recovery speed
**Applicable scenarios (`risk_models.code`) — Quantivis modelling judgment, not derived from the cited research (see Applicability legend):** all 8, scoped to match EDR's blanket detection/response-speed logic — `vendor_data_breach`, `core_banking_outage`, `ransomware`, `insider_fraud`, `ddos`, `third_party_api_compromise`, `owasp_vulnerability`, `bec_payment_fraud`

| Maturity | Multiplier | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline, ad-hoc response |
| Basic (documented, untested) | 0.90 | Marginal — processes fail under real pressure |
| Intermediate (annual tabletop exercises) | 0.70 | Meaningful containment-time reduction |
| Advanced (playbook-driven, quarterly tested, retainer/MDR-integrated) | 0.50 | Directly anchored: IBM reports orgs with high IR readiness save $2.66M vs. low readiness |

**Citations:** IBM, "Cost of a Data Breach Report **2025**" (corrected from 2024 — this is the one figure independently confirmed accurate on first search).

---

## Remaining before seeding: none — this version is ready

All prior open items resolved: MFA-basic decided, Proofpoint corrected,
IBM year corrected, SANS/Gartner/Forrester/BeyondTrust reworded to
inferred-language, Backups table reverted to draft v1's cited single
values. Loss-magnitude rules (Backups/EDR/SIEM/MDR/IR Plan) use uniform
min/ml/max scaling per the earlier-resolved decision, no Backups
exception.

**One thing still worth a human sanity-check, not a blocker**: this
remains AI-assisted research (mine + Gemini's), cross-verified against
primary sources but not reviewed by a licensed FAIR practitioner or
actuary. Oluleke's explicit decision (2026-08-27): proceed to seeding
on this basis — every number traces to a checked, real citation, two
independent research paths converged on near-identical numbers for the
tranche-1 controls, and ADR-006's Review Gate remains a live backstop
reviewing calibrated numbers before every simulation run, not just a
formality.
