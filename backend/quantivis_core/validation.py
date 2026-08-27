"""
Scenario validation, ported from legacy-engine/cyber_loss_monte_carlo_finalv5.py's
validate_scenarios() (QUAN-3), plus the TEF > 100,000 hard-error / > 1,000
warning check ported forward from legacy-engine/validate_workbook_data.py
(QUAN-7) — that check lived in a separate pre-flight CLI script the new
platform won't run, so it belongs here now.

Two adaptations from the legacy version, both forced by no longer being a
CLI script, not new design decisions:
  - Raises ScenarioValidationError instead of calling `raise SystemExit(...)`
    — SystemExit would kill the whole process if this ever runs inside a
    long-lived API worker.
  - The "field is missing" checks from the legacy validator are gone: with
    Scenario's fields typed as `float` rather than `Optional[float]`, a
    missing value is a construction-time TypeError, not a validation-time
    finding — the type system enforces this now instead of a runtime check.

Also enforces the ordering contract (QUAN-5) directly: scenarios must
already be sorted ascending by sequence_number before validation passes.
The legacy engine never checked this — it just trusted list order — but
since the contract is "every read feeding quantivis_core must ORDER BY
sequence_number," this is the natural place to catch a caller that forgot.
"""
from __future__ import annotations

from quantivis_core.types import Scenario


class ScenarioValidationError(ValueError):
    """Raised with every validation error found, not just the first."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def validate_scenarios(scenarios: list[Scenario]) -> list[str]:
    """Validate a list of Scenarios. Returns a list of warning strings if
    validation passes. Raises ScenarioValidationError (with every error
    found, not just the first) if any hard errors exist.
    """
    errors: list[str] = []
    warnings_out: list[str] = []

    for i in range(len(scenarios) - 1):
        if scenarios[i].sequence_number > scenarios[i + 1].sequence_number:
            errors.append(
                f"Scenarios are not sorted by sequence_number: "
                f"'{scenarios[i].name}' (seq {scenarios[i].sequence_number}) comes before "
                f"'{scenarios[i + 1].name}' (seq {scenarios[i + 1].sequence_number}). "
                f"Every read feeding quantivis_core must ORDER BY sequence_number "
                f"(QUAN-5) — the caller must sort before constructing this list."
            )

    for s in scenarios:
        if not (s.tef_min <= s.tef_ml <= s.tef_max):
            errors.append(
                f"[{s.name}] Threat Event Frequency violates Min <= ML <= Max "
                f"(got Min={s.tef_min}, ML={s.tef_ml}, Max={s.tef_max})."
            )

        # HARD ERROR ceiling, ported from legacy-engine/validate_workbook_data.py
        # (QUAN-7): above this, expected event count (TEF x Vulnerability) can
        # reach into the thousands-to-millions per simulated year, producing
        # meaningless loss totals or an out-of-memory crash building the
        # per-trial event array. TEF represents distinct attack attempts per
        # year, not SOC alert volume or log line counts.
        if s.tef_max > 100_000:
            errors.append(
                f"[{s.name}] TEF Max ({s.tef_max:,.0f}) is implausibly large for an "
                f"annual attack-attempt count and can crash the simulation or produce "
                f"meaningless loss totals. TEF should represent distinct attack "
                f"attempts per year, not SOC alert volume or log line counts."
            )
        elif s.tef_max > 1_000:
            warnings_out.append(
                f"[{s.name}] TEF Max ({s.tef_max:,.0f}) is unusually high for an "
                f"annual attack-attempt count. Confirm this represents distinct "
                f"attempts, not a raw alert or log volume."
            )

        if not (0.0 <= s.vulnerability <= 1.0):
            errors.append(f"[{s.name}] Vulnerability must be between 0 and 1 (got {s.vulnerability}).")

        if not (s.primary_loss_min <= s.primary_loss_ml <= s.primary_loss_max):
            errors.append(
                f"[{s.name}] Primary Loss Magnitude violates Min <= ML <= Max "
                f"(got Min={s.primary_loss_min}, ML={s.primary_loss_ml}, Max={s.primary_loss_max})."
            )

        if not (0.0 <= s.fx_share <= 1.0):
            errors.append(f"[{s.name}] FX-Exposed Share must be between 0 and 1 (got {s.fx_share}).")

        if not (0.0 <= s.secondary_probability <= 1.0):
            errors.append(
                f"[{s.name}] Secondary Loss Probability must be between 0 and 1 "
                f"(got {s.secondary_probability})."
            )

        if not (s.secondary_loss_min <= s.secondary_loss_ml <= s.secondary_loss_max):
            errors.append(
                f"[{s.name}] Secondary Loss Magnitude violates Min <= ML <= Max "
                f"(got Min={s.secondary_loss_min}, ML={s.secondary_loss_ml}, Max={s.secondary_loss_max})."
            )

        confidence = (s.confidence or "").strip().lower()
        if confidence == "low":
            span_ratio = (s.primary_loss_max - s.primary_loss_min) / max(s.primary_loss_ml, 1e-9)
            if span_ratio < 1.0:
                warnings_out.append(
                    f"[{s.name}] Data Confidence = Low but Primary Loss range is narrow."
                )

    if errors:
        raise ScenarioValidationError(errors)

    return warnings_out
