"""FairMappingRule.tier_description (questionnaire maturity guidance)

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-31

Adds tier_description to fair_mapping_rules: a short, reviewer-facing
description of what distinguishes each maturity tier for a control
(e.g. MFA/basic: "SMS/push-based MFA; legacy authentication protocols
still allowed."). This is NOT the same content as `rationale` --
`rationale` is the technical/citation register for a calibration
reviewer verifying defensibility (study citations, percentages,
correction history); `tier_description` is for someone answering the
Control Maturity Questionnaire who needs to know what "Basic" vs
"Advanced" actually means for this control, in plain language.

Source: docs/fair_mapping_rules_final_v2.md's own Maturity-column
parentheticals (e.g. "Basic (SMS/push, legacy protocols on)"), lightly
edited:
  - not_implemented: this document's Maturity column has no parenthetical
    for this tier (just the bare words "Not Implemented") -- the actual
    descriptive text lives in that row's Rationale column instead (e.g.
    MFA: "baseline"; EDR: "baseline (>200-day dwell time cohort)").
    Trimmed to the same short, capability-stated style as the other
    three tiers, with any calibration statistic (e.g. EDR's dwell-time
    figure) dropped -- a statistic about consequence is not a
    description of the control's state.
  - 8 acronyms unclear to a non-specialist filling out the form (RTO,
    JIT, XDR, SOAR, WAAP, SPF, DMARC, ICES) are expanded in place,
    staying accurate to what the citation actually describes -- no new
    claims introduced beyond what the source document already says.
    FIDO2 (MFA/advanced) was NOT expanded -- the source document
    already glosses it ("FIDO2/hardware keys/passkeys").
Every value below was explicitly approved, verbatim, by Oluleke before
this migration was written (see QUAN-12-guidance session report,
2026-08-31).

Added nullable, backfilled with these 40 real values (one per existing
control_code/maturity_level row -- not groupable by shared value, since
every row's text is unique, unlike migration 0004's `basis` backfill),
then tightened to NOT NULL in this same migration -- same shape as
0004's basis column, safe for the same reason: the backfill is
deterministic, exact, known data, not an external-file read at migration
time.

Nothing else on fair_mapping_rules is touched. No other table is
touched. No quantivis_core change. No adjustment_value, target_parameter,
rationale, or source_citation is modified -- this migration adds new
descriptive content only.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (control_code, maturity_level, tier_description) -- all 40 rows,
# approved verbatim in the QUAN-12-guidance migration-plan report.
TIER_DESCRIPTIONS = (
    ("mfa", "not_implemented", "No MFA in place."),
    ("mfa", "basic", "SMS/push-based MFA; legacy authentication protocols still allowed."),
    ("mfa", "intermediate", "Organisation-wide MFA, legacy protocols disabled, app-based authenticator."),
    ("mfa", "advanced", "FIDO2 hardware security keys or passkeys, no legacy fallback."),

    ("security_awareness_training", "not_implemented", "No security awareness training program."),
    ("security_awareness_training", "basic", "Annual training only."),
    ("security_awareness_training", "intermediate", "Regular phishing simulations, less than 12-month cadence."),
    ("security_awareness_training", "advanced", "Continuous phishing simulations and training, 12 months or longer."),

    ("offline_immutable_backups", "not_implemented", "No offline or immutable backups."),
    ("offline_immutable_backups", "basic", "Online backups only, restore process untested."),
    ("offline_immutable_backups", "intermediate", "Offline backups, restore process tested."),
    ("offline_immutable_backups", "advanced",
     "Immutable backups, tested restores, recoverable within about a week (sub-week RTO)."),

    ("pam", "not_implemented", "Standing privileged access, no vaulting or controls."),
    ("pam", "basic", "Passwords vaulted for privileged accounts."),
    ("pam", "intermediate", "Vaulting plus session recording and scheduled credential rotation."),
    ("pam", "advanced", "Zero Standing Privileges -- just-in-time (JIT) access only, granted per task."),

    ("edr", "not_implemented", "No endpoint detection & response in place."),
    ("edr", "basic", "Legacy antivirus with basic alerting."),
    ("edr", "intermediate", "Standard EDR deployment across endpoints."),
    ("edr", "advanced",
     "XDR (extended detection & response across endpoints, network, and cloud) with automated isolation."),

    ("siem", "not_implemented", "No centralized log visibility."),
    ("siem", "basic", "Log aggregation only, no tuning."),
    ("siem", "intermediate", "Tuned correlation rules across aggregated logs."),
    ("siem", "advanced", "AI-driven detection with SOAR (automated, orchestrated response playbooks)."),

    ("mdr", "not_implemented", "No managed detection coverage; internal team only, business hours."),
    ("mdr", "basic", "Managed monitoring during business hours (8x5)."),
    ("mdr", "intermediate", "Managed monitoring around the clock (24x7)."),
    ("mdr", "advanced", "24x7 monitoring plus active threat hunting and automatic containment."),

    ("waf", "not_implemented", "No web application firewall in place."),
    ("waf", "basic", "Signature-based rules only."),
    ("waf", "intermediate", "Behavioral detection plus managed rule sets."),
    ("waf", "advanced",
     "WAAP (extended web and API protection) with bot mitigation and API schema validation."),

    ("secure_email_gateway", "not_implemented", "No email security gateway; every message reaches the inbox."),
    ("secure_email_gateway", "basic", "Spam filtering plus SPF (sender address verification)."),
    ("secure_email_gateway", "intermediate",
     "DMARC (domain-based email authentication) plus attachment sandboxing and URL rewriting."),
    ("secure_email_gateway", "advanced",
     "ICES (integrated cloud email security) with behavioral AI and post-delivery message clawback."),

    ("incident_response_plan", "not_implemented", "No documented incident response process."),
    ("incident_response_plan", "basic", "Documented plan, never tested."),
    ("incident_response_plan", "intermediate", "Annual tabletop exercises."),
    ("incident_response_plan", "advanced",
     "Playbook-driven, tested quarterly, backed by an incident-response retainer and integrated with MDR."),
)


def upgrade() -> None:
    op.add_column("fair_mapping_rules", sa.Column("tier_description", sa.Text(), nullable=True))

    conn = op.get_bind()
    stmt = sa.text(
        "UPDATE fair_mapping_rules SET tier_description = :description "
        "WHERE control_code = :control_code AND maturity_level = :maturity_level"
    )
    for control_code, maturity_level, description in TIER_DESCRIPTIONS:
        conn.execute(
            stmt,
            {"control_code": control_code, "maturity_level": maturity_level, "description": description},
        )

    op.alter_column("fair_mapping_rules", "tier_description", nullable=False)


def downgrade() -> None:
    op.alter_column("fair_mapping_rules", "tier_description", nullable=True)
    op.drop_column("fair_mapping_rules", "tier_description")
