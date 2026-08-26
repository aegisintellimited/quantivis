# FAIR Mapping Rules — Draft v1, Tranche 1 of 3

**Status: NOT YET SEEDED.** This is the paper review step required before
any of this becomes a database row (ADR-002, QUAN-11). Covers 3 of the
~10 controls in the original brief. The rest (PAM, EDR, SIEM, MDR, WAF,
Email Security Gateway, Incident Response Plan) are deliberately left for
a second tranche rather than guessed at with weak sourcing — see "What's
not here yet" at the end.

## How to read this

Every rule states: which control, which maturity level, which FAIR
parameter it adjusts, the adjustment, the external evidence behind it,
and — critically — **the gap between what the evidence measured and
what the FAIR parameter represents.** None of the cited studies measured
"FAIR Vulnerability" directly; they measured account compromise rates,
phishing click rates, and backup recovery costs. The adjustment values
below are calibrated *estimates* anchored to those studies, not the
studies' own numbers restated. That distinction is the whole point of
writing this down before coding it.

---

## 1. Multi-Factor Authentication (MFA)

**Target parameter:** `vulnerability` (probability a threat event
succeeds, given an attempt) — applied to credential/account-takeover-
dependent scenarios: Business Email Compromise, Ransomware (initial
access), Third-party/API Compromise.

**Evidence:**
- A peer-reviewed measurement study of Azure AD accounts (Jerkovic et al.,
  arXiv 2305.00945) found MFA reduced compromise risk by 99.22% across
  the population studied, and 98.56% even with an already-leaked
  password — the strongest available controlled measurement.
- Microsoft's own RSA 2020 presentation stated over 99.9% of compromised
  enterprise accounts did not have MFA enabled.
- Counter-evidence, taken seriously rather than discarded: Roger Grimes
  (KnowBe4) argues the real-world, all-deployments-included effectiveness
  is closer to 30–50%, because MFA fatigue attacks, SIM-swapping, and
  legacy authentication protocols (SMTP/IMAP/POP, which don't support
  MFA at all) let attackers route around weak implementations. Sophos'
  2026 State of Ransomware report attributes 79% of ransomware attacks
  to identity-based initial access — nearly double email/phishing
  combined — suggesting MFA quality, not just presence, is the
  determining factor.

**Rules:**

| Maturity | Multiplier on Vulnerability | Rationale |
|---|---|---|
| Not Implemented | 1.00 (no change) | baseline |
| Basic (SMS/push only, legacy auth protocols still enabled) | 0.55 | Reflects Grimes' lower-bound real-world estimate — legacy protocol exposure and MFA-fatigue susceptibility mean basic deployments capture only part of the measured benefit |
| Intermediate (org-wide enforcement, legacy auth disabled, authenticator app not SMS) | 0.15 | Between the conservative and peer-reviewed estimates — legacy-protocol gap is closed, but not phishing-resistant |
| Advanced (phishing-resistant: FIDO2/hardware keys/passkeys, no legacy auth surface) | 0.02 | Anchored to the 98.56–99.22% peer-reviewed figure, held slightly below it (98%) to leave margin for attack techniques not covered in the 2022 study window |

**Source citations:** Jerkovic et al., "How effective is multifactor
authentication at deterring cyberattacks?", arXiv:2305.00945 (2023);
Microsoft RSA Conference 2020 (Alex Weinert); KnowBe4/Grimes commentary,
cybersecurityventures.com (2024); Sophos State of Ransomware 2026.

---

## 2. Security Awareness Training (incl. phishing simulation)

**Target parameter:** `vulnerability` — applied to phishing/social-
engineering-dependent scenarios: Business Email Compromise, Ransomware
(phishing as initial vector).

**Evidence:** KnowBe4's 2025 Phishing by Industry Benchmarking Report
(67.7M simulated phishing emails, 14.5M users, 62,400 organisations —
one of the largest datasets of its kind) measured a global baseline
"Phish-prone Percentage" of 33.1% before training, falling 40% within 90
days, and 86% after 12 months of continuous training (to ~4.1%). This is
an industry-vendor study, not independently peer-reviewed, but the
sample size is large and the year-over-year consistency (32–33%
baseline across 2021–2025 reports) supports treating the direction and
rough magnitude as reliable even if the exact figure is vendor-measured.

**Rules:**

| Maturity | Multiplier on Vulnerability | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline |
| Basic (annual training only, no ongoing simulated phishing) | 0.60 | Below the measured 90-day figure — one-off annual training without repeated simulation is a materially weaker program than what KnowBe4's benchmark measures |
| Intermediate (regular simulated phishing + training, under 12 months mature) | 0.35 | Between the 90-day (-40%) and 12-month (-86%) benchmark points |
| Advanced (mature, continuous program, 12+ months) | 0.14 | Anchored to the 86% reduction figure, held slightly conservative |

**Source citations:** KnowBe4, "Phishing by Industry Benchmarking Report
2025" (businesswire.com, May 2025); KnowBe4 2022/2023 Benchmarking
Reports (for baseline consistency across years).

---

## 3. Offline / Immutable Backups

**Target parameter:** `primary_loss_max` and `primary_loss_ml`
(NOT `vulnerability` — backups don't prevent an attack succeeding, they
reduce the cost once it has). Applied to Ransomware primarily; a smaller
secondary effect on Core Banking Outage where outage stems from a
ransomware event.

**Evidence:** Sophos' 2025/2026 State of Ransomware research and related
analysis (cnicsolutions.com aggregating Sophos/IBM/Veeam/Coveware data)
found organisations with compromised backups face recovery costs roughly
8x higher than those with intact backups. Backup repositories are
targeted in 96% of ransomware attacks and successfully compromised 76%
of the time when backups are network-reachable rather than genuinely
offline/immutable. Recovery-within-one-week rates improved from 35%
(2024) to 53% (2025) industry-wide as backup practices matured.

**Rules:**

| Maturity | Multiplier on Primary Loss (min/ml/max) | Rationale |
|---|---|---|
| Not Implemented | 1.00 | baseline |
| Basic (backups exist, online/network-attached, untested) | 0.90 | Minimal protection — this is exactly the profile the 76% compromise rate describes |
| Intermediate (offline/immutable backups, periodically tested) | 0.55 | Meaningfully below the 8x-cost-ratio's implied floor, reflecting genuine isolation from the primary compromise |
| Advanced (offline/immutable, regularly tested, documented recovery runbook, demonstrated sub-week RTO) | 0.25 | Anchored to the sub-week recovery cohort's dramatically better outcomes |

**Source citations:** Sophos, "The State of Ransomware 2025" and "2026"
whitepapers; CNiC Solutions, "Ransomware Recovery Statistics 2026"
(aggregating Sophos/IBM/Veeam/Coveware/FBI data, May 2026).

---

## What's not here yet

PAM, EDR, SIEM, MDR, WAF, Email Security Gateway, and Incident Response
Plan still need the same treatment — real search, real citations, the
same honest gap-between-evidence-and-parameter discussion. Two of these
(EDR, SIEM/MDR) are the ones most directly tied to the IBM Cost of a
Data Breach detection-speed data already surfaced in this research pass
(breaches contained under 200 days cost $3.61M vs. $5.49M over) — that's
a real lead for the second tranche, not starting from zero.

## Open question before this goes further

The multipliers above are *my* calibrated estimates anchored to cited
external benchmarks — not numbers any cited source states directly for
a FAIR Vulnerability or Loss Magnitude parameter. That's disclosed
throughout, but worth confirming explicitly: are you comfortable with
this "reasoned estimate, transparently derived, clearly not a direct
quotation" standard as the bar for `fair_mapping_rules`, or do you want
a second opinion (e.g. an actual actuary or FAIR practitioner) on these
three before they're seeded — given this is the single highest-risk
piece of the whole platform?
