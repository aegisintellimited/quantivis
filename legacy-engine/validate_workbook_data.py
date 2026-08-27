#!/usr/bin/env python3
"""
validate_workbook_data.py — Aegis Exposure Engine (AEE)
--------------------------------
Aegis Exposure Engine — Quantified Cyber Risk, Board-Ready.
Validates all data in the workbook before running the simulation.

Validates: Scenario Inputs, Scale Factors, Cascade Rules, Defence
Failures, and Correlation Matrix (including symmetry and range checks).

Row-alignment note: Cascade Rules, Defence Failures, and Scale Factors
are all read starting at row 5 (one header row + one blank buffer row
after the title bar), matching build_workbook_structurev2.py and
cyber_loss_monte_carlo_finalv5.py exactly. If you change the row
position in one of those three scripts, change it in all three, or
this validator will pass a workbook that the simulation reads
incorrectly.

Usage:
    python validate_workbook_data.py "Cyber_Loss_Model.xlsx"

Returns:
    Exit code 0 if all checks pass (or only warnings)
    Exit code 1 if errors found
"""

import argparse
import sys
from openpyxl import load_workbook

# ----------------------------------------------------------------------
# Force UTF-8 console output. Windows terminals default to a legacy
# codepage (e.g. cp1252) that cannot render the checkmark/warning
# symbols and en/em-dashes used throughout this script's console
# output, which raises UnicodeEncodeError on print(). This reconfigures
# stdout/stderr to UTF-8 regardless of the OS default, so the script
# behaves the same on Windows, macOS, and Linux.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# ANSI colour codes. Modern Windows Terminal and PowerShell 7+ render
# these natively; legacy cmd.exe on older Windows builds may print the
# raw escape codes instead of colour. That's a cosmetic-only side
# effect (the codes don't crash anything, unlike the encoding issue
# above) — enable Windows' native ANSI support so old cmd.exe windows
# render colour correctly too, wherever possible.
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
RESET = "\033[0m"
BOLD = "\033[1m"


def print_pass(msg): print(f"  {GREEN}✓{RESET} {msg}")
def print_warn(msg): print(f"  {YELLOW}⚠{RESET} {msg}")
def print_error(msg): print(f"  {RED}✗{RESET} {msg}")
def print_info(msg): print(f"  {BLUE}i{RESET} {msg}")


def validate_scenario_inputs(ws):
    print("\n" + BOLD + "1. VALIDATING SCENARIO INPUTS" + RESET)
    errors = []
    warnings = []

    row = 6
    scenario_names = []
    while ws.cell(row=row, column=2).value not in (None, ""):
        scenario_names.append(ws.cell(row=row, column=2).value)
        row += 1

    if not scenario_names:
        print_error("No scenarios found.")
        return errors, warnings, []

    print_info(f"Found {len(scenario_names)} scenarios.")

    row = 6
    for idx, name in enumerate(scenario_names):
        tmin = ws.cell(row=row, column=3).value
        tml = ws.cell(row=row, column=4).value
        tmax = ws.cell(row=row, column=5).value
        vuln = ws.cell(row=row, column=6).value
        pmin = ws.cell(row=row, column=8).value
        pml = ws.cell(row=row, column=9).value
        pmax = ws.cell(row=row, column=10).value
        fxshare = ws.cell(row=row, column=11).value
        sprob = ws.cell(row=row, column=12).value
        smin = ws.cell(row=row, column=13).value
        sml = ws.cell(row=row, column=14).value
        smax = ws.cell(row=row, column=15).value

        if tmin is None or tml is None or tmax is None:
            errors.append(f"[{name}] TEF Min/ML/Max missing")
        elif not (tmin <= tml <= tmax):
            errors.append(f"[{name}] TEF violates Min ≤ ML ≤ Max")
        else:
            # Magnitude/plausibility check, independent of range ordering. TEF
            # represents "how many times per year does an attacker meaningfully
            # attempt this" — a distinct incident count, not a raw alert/log
            # volume. A workbook has genuinely crashed the simulation (memory
            # exhaustion building a per-trial event array) with a TEF Max in the
            # billions, traced back to a scenario note reading "SOC alert
            # volume" — i.e. someone entered alert counts, not attack attempts.
            #
            # HARD ERROR ceiling: above this, a single scenario's expected event
            # count (TEF x Vulnerability) can reach into the thousands-to-millions
            # per simulated year, which both produces meaningless loss totals and
            # risks an out-of-memory crash building the event-loss array.
            if float(tmax) > 100_000:
                errors.append(
                    f"[{name}] TEF Max ({tmax:,.0f}) is implausibly large for an annual "
                    f"attack-attempt count and can crash the simulation (memory exhaustion "
                    f"building the per-trial event array) or produce meaningless multi-"
                    f"quadrillion-Naira loss totals. TEF should represent distinct attack "
                    f"attempts per year, not SOC alert volume, log line counts, or any other "
                    f"raw security-tooling metric — if that's what was entered here, divide "
                    f"down to an actual estimated attempt count before re-running."
                )
            elif float(tmax) > 1_000:
                warnings.append(
                    f"[{name}] TEF Max ({tmax:,.0f}) is unusually high for an annual "
                    f"attack-attempt count. Confirm this represents distinct attempts, not "
                    f"a raw alert or log volume from a monitoring tool — those two are "
                    f"commonly conflated and produce very different simulation results."
                )
        if vuln is None or not (0.0 <= float(vuln) <= 1.0):
            errors.append(f"[{name}] Vulnerability must be 0-1")
        if pmin is None or pml is None or pmax is None:
            errors.append(f"[{name}] Primary Loss Min/ML/Max missing")
        elif not (pmin <= pml <= pmax):
            errors.append(f"[{name}] Primary Loss violates Min ≤ ML ≤ Max")
        if fxshare is not None and not (0.0 <= float(fxshare) <= 1.0):
            errors.append(f"[{name}] FX Share must be 0-1")
        if sprob is not None and not (0.0 <= float(sprob) <= 1.0):
            errors.append(f"[{name}] Secondary Prob must be 0-1")
        if smin is None or sml is None or smax is None:
            errors.append(f"[{name}] Secondary Loss Min/ML/Max missing")
        elif not (smin <= sml <= smax):
            errors.append(f"[{name}] Secondary Loss violates Min ≤ ML ≤ Max")
        row += 1

    if errors:
        for e in errors: print_error(e)
    if warnings:
        for w in warnings: print_warn(w)
    print_info(f"Scenarios: {len(scenario_names)} | Errors: {len(errors)} | Warnings: {len(warnings)}")
    return errors, warnings, scenario_names


def validate_scale_factors(ws):
    print("\n" + BOLD + "10. VALIDATING SCALE FACTORS" + RESET)
    errors = []
    warnings = []

    if ws is None:
        print_info("Scale Factors tab not found – using default 1.0x.")
        return errors, warnings

    expected_factors = [
        "Users (total active)", "Digital Platforms", "Servers / Endpoints",
        "APIs", "Third-Party Integrations", "Applications / Repositories"
    ]
    valid_ratings = ["Low", "Medium", "High", "Very High"]

    factors_found = []
    total_weight = 0.0
    row = 5
    factor_count = 0

    while ws.cell(row=row, column=2).value not in (None, ""):
        name = ws.cell(row=row, column=2).value
        current_value = ws.cell(row=row, column=3).value
        rating = ws.cell(row=row, column=4).value
        weight = ws.cell(row=row, column=6).value

        if name:
            factors_found.append(name)
            factor_count += 1

            # Cosmetic only: read_scale_factors() never checks the factor NAME against
            # any expected list — an unrecognized name with a valid rating and weight is
            # still fully included in the multiplier. This doesn't change what the
            # simulation computes, so it stays a warning for a human to sanity-check.
            if name not in expected_factors:
                warnings.append(f"Unknown factor '{name}'")

            if current_value is None:
                warnings.append(f"'{name}' current value missing")
            else:
                try:
                    if float(current_value) < 0:
                        errors.append(f"'{name}' current value cannot be negative")
                except:
                    errors.append(f"'{name}' current value must be a number")

            # HARD ERROR, not a warning: read_scale_factors() in the simulation script
            # only includes a row in the weighted-average multiplier when
            # `if rating and weight is not None`. A missing Rating means this factor is
            # SILENTLY DROPPED from the Scale Multiplier calculation with no error or log
            # line at simulation time — the exact "success on a wrong answer" failure
            # mode this validator exists to catch. Do not downgrade this to a warning.
            rating_usable = False
            if rating is None:
                errors.append(f"'{name}' rating is missing — this factor will be SILENTLY "
                               f"EXCLUDED from the Scale Multiplier calculation, not treated "
                               f"as a neutral default.")
            else:
                rating_str = str(rating).strip()
                if rating_str not in valid_ratings:
                    try:
                        num_val = float(rating_str)
                        if not (0.0 <= num_val <= 1.0):
                            errors.append(f"'{name}' rating '{rating}' must be Low/Medium/High/Very High or 0-1")
                        else:
                            rating_usable = True
                    except:
                        errors.append(f"'{name}' rating '{rating}' must be Low/Medium/High/Very High")
                else:
                    rating_usable = True

            # HARD ERROR, not a warning: same silent-exclusion behaviour as a missing
            # Rating above — read_scale_factors() requires `weight is not None` for this
            # row to count at all.
            weight_usable = False
            if weight is None:
                errors.append(f"'{name}' weight is missing — this factor will be SILENTLY "
                               f"EXCLUDED from the Scale Multiplier calculation.")
            else:
                try:
                    w = float(weight)
                    if not (0.0 <= w <= 1.0):
                        errors.append(f"'{name}' weight must be between 0 and 1: {w}")
                    else:
                        weight_usable = True
                except:
                    errors.append(f"'{name}' weight must be a number")

            # Only count this row toward total_weight if the reader would actually use
            # it (valid rating AND valid weight) — matches read_scale_factors()'s
            # `if rating and weight is not None` inclusion test exactly, so the 100%
            # check below reflects what the simulation will really compute, not what
            # the raw cells happen to contain.
            if rating_usable and weight_usable:
                total_weight += float(weight)

        row += 1

    missing = [f for f in expected_factors if f not in factors_found]
    if missing:
        warnings.append(f"Missing expected factors: {missing}")

    # HARD ERROR: if the weights of every USABLE row (valid rating + valid weight) don't
    # sum to 100%, the Scale Multiplier is a weighted average over an incomplete or
    # miscalibrated set of factors — not what the analyst intended when they assigned
    # each factor its weight. This is the exact case that previously exited 0 and let
    # run_all.py report "Success" on a workbook whose Scale Multiplier was computed off
    # a wrong base.
    if abs(total_weight - 1.0) > 0.001 and factor_count > 0:
        errors.append(f"Weights of usable factors sum to {total_weight:.1%}, expected 100% — "
                       f"the Scale Multiplier will be computed as a weighted average over "
                       f"this incomplete total, not the full set of factors as intended.")

    if len(factors_found) != len(set(factors_found)):
        warnings.append("Duplicate factor names found")

    if factor_count == 0:
        print_info("Scale Factors tab empty – using default 1.0x.")
    else:
        print_pass(f"Found {factor_count} scale factors")
        print_info(f"Total weight: {total_weight:.1%} (expected 100%)")

    return errors, warnings


def validate_cascade_rules(ws, scenario_names):
    print("\n" + BOLD + "11. VALIDATING CASCADE RULES" + RESET)
    errors = []
    warnings = []

    if ws is None:
        print_info("Cascade Rules tab not found – no cascade effects will be applied.")
        return errors, warnings

    row = 5
    rule_count = 0
    while ws.cell(row=row, column=2).value not in (None, ""):
        trigger = ws.cell(row=row, column=2).value
        affected = ws.cell(row=row, column=3).value
        uplift = ws.cell(row=row, column=4).value
        rule_count += 1

        if scenario_names:
            if trigger not in scenario_names:
                errors.append(f"Cascade Rules row {row}: Trigger '{trigger}' does not match any "
                               f"Scenario Inputs name — this row will be silently skipped by the "
                               f"simulation.")
            if affected not in scenario_names:
                errors.append(f"Cascade Rules row {row}: Affected '{affected}' does not match any "
                               f"Scenario Inputs name — this row will be silently skipped by the "
                               f"simulation.")
            if trigger == affected and trigger is not None:
                warnings.append(f"Cascade Rules row {row}: Trigger and Affected are the same "
                                 f"scenario ('{trigger}') — a scenario cascading into itself is "
                                 f"unusual; confirm this is intentional.")

        if uplift is None:
            errors.append(f"Cascade Rules row {row}: Probability Uplift is missing — this row "
                           f"will be silently skipped by the simulation.")
        else:
            try:
                u = float(uplift)
                if not (0.0 <= u <= 1.0):
                    errors.append(f"Cascade Rules row {row}: Probability Uplift must be 0-1, got {u}")
            except (TypeError, ValueError):
                errors.append(f"Cascade Rules row {row}: Probability Uplift must be a number")

        row += 1

    if rule_count == 0:
        print_info("Cascade Rules tab empty – no cascade effects will be applied.")
    else:
        print_pass(f"Found {rule_count} cascade rule(s)")

    if errors:
        for e in errors: print_error(e)
    if warnings:
        for w in warnings: print_warn(w)

    return errors, warnings


def validate_defence_failures(ws, scenario_names):
    print("\n" + BOLD + "12. VALIDATING DEFENCE FAILURES" + RESET)
    errors = []
    warnings = []

    if ws is None:
        print_info("Defence Failures tab not found – no defence failure effects will be applied.")
        return errors, warnings

    row = 5
    failure_count = 0
    while ws.cell(row=row, column=2).value not in (None, ""):
        affected = ws.cell(row=row, column=3).value
        base_prob = ws.cell(row=row, column=4).value
        uplift = ws.cell(row=row, column=5).value
        failure_count += 1

        if scenario_names and affected != "ALL" and affected not in scenario_names:
            errors.append(f"Defence Failures row {row}: Affected '{affected}' does not match any "
                           f"Scenario Inputs name (or 'ALL') — this row will be silently skipped "
                           f"by the simulation.")

        for label, val in [("Base Probability", base_prob), ("Vulnerability Uplift", uplift)]:
            if val is None:
                errors.append(f"Defence Failures row {row}: {label} is missing — this row will be "
                               f"silently skipped by the simulation.")
            else:
                try:
                    v = float(val)
                    if not (0.0 <= v <= 1.0):
                        errors.append(f"Defence Failures row {row}: {label} must be 0-1, got {v}")
                except (TypeError, ValueError):
                    errors.append(f"Defence Failures row {row}: {label} must be a number")

        row += 1

    if failure_count == 0:
        print_info("Defence Failures tab empty – no defence failure effects will be applied.")
    else:
        print_pass(f"Found {failure_count} defence failure(s)")

    if errors:
        for e in errors: print_error(e)
    if warnings:
        for w in warnings: print_warn(w)

    return errors, warnings


def validate_correlation_matrix(ws, scenario_names):
    print("\n" + BOLD + "13. VALIDATING CORRELATION MATRIX" + RESET)
    errors = []
    warnings = []

    if ws is None:
        print_info("Correlation Matrix tab not found – scenarios treated as independent.")
        return errors, warnings

    if not scenario_names:
        # HARD ERROR, not a warning: without Scenario Inputs names to check against,
        # this validator literally cannot confirm whether the Correlation Matrix will
        # work when the simulation runs with --correlated. "Unable to verify" should
        # not report the same green Success as "verified and correct".
        errors.append("Correlation Matrix tab found but no Scenario Inputs names are available "
                       "to check headers against — cannot confirm this tab will actually apply "
                       "correlation effects when run with --correlated.")
        return errors, warnings

    header_row = {}
    for col in range(2, ws.max_column + 1):
        val = ws.cell(row=1, column=col).value
        if val in scenario_names:
            header_row[scenario_names.index(val)] = col
    header_col = {}
    for row in range(2, ws.max_row + 1):
        val = ws.cell(row=row, column=1).value
        if val in scenario_names:
            header_col[scenario_names.index(val)] = row

    if not header_row or not header_col:
        # HARD ERROR, not a warning: read_correlation_matrix() silently falls back to
        # treating every scenario as independent when headers don't match — a person
        # running --correlated would believe they got a correlated tail-risk estimate
        # and actually got the plain independent-scenarios baseline, with no indication
        # anywhere in the simulation's own output that this happened.
        errors.append("Correlation Matrix headers do not match any Scenario Inputs names — "
                       "the simulation will SILENTLY IGNORE this tab and treat every scenario "
                       "as independent, even when run with --correlated.")
        return errors, warnings

    missing_row_headers = [n for i, n in enumerate(scenario_names) if i not in header_col]
    missing_col_headers = [n for i, n in enumerate(scenario_names) if i not in header_row]
    if missing_row_headers:
        # HARD ERROR, not a warning: same silent-exclusion behaviour as above, scoped to
        # specific scenarios rather than the whole tab — these named scenarios will be
        # treated as uncorrelated with everything else, with nothing in the simulation's
        # output flagging that the matrix is incomplete.
        errors.append(f"Correlation Matrix is missing row headers for: {missing_row_headers} — "
                       f"these scenarios will be SILENTLY treated as independent "
                       f"(correlation = 0) against every other scenario.")
    if missing_col_headers:
        errors.append(f"Correlation Matrix is missing column headers for: {missing_col_headers} — "
                       f"same silent independence issue as missing row headers above.")

    # Symmetry check: matrix[i,j] should equal matrix[j,i] for a valid correlation matrix.
    asymmetric_pairs = []
    out_of_bounds = []
    checked_pairs = 0
    for i, r in header_col.items():
        for j, c in header_row.items():
            if i >= j:
                continue
            v_ij = ws.cell(row=r, column=c).value
            other_r = header_col.get(j)
            other_c = header_row.get(i)
            if other_r is None or other_c is None:
                continue
            v_ji = ws.cell(row=other_r, column=other_c).value
            checked_pairs += 1

            for v in (v_ij, v_ji):
                if v is not None:
                    try:
                        fv = float(v)
                        if not (-1.0 <= fv <= 1.0):
                            out_of_bounds.append(
                                f"{scenario_names[i]!r} x {scenario_names[j]!r} = {fv}"
                            )
                    except (TypeError, ValueError):
                        errors.append(f"Correlation Matrix: non-numeric value between "
                                      f"'{scenario_names[i]}' and '{scenario_names[j]}'")

            v_ij_f = float(v_ij) if v_ij is not None else 0.0
            v_ji_f = float(v_ji) if v_ji is not None else 0.0
            if abs(v_ij_f - v_ji_f) > 0.001:
                asymmetric_pairs.append(
                    f"'{scenario_names[i]}' x '{scenario_names[j]}': {v_ij_f} vs {v_ji_f}"
                )

    if asymmetric_pairs:
        for pair in asymmetric_pairs:
            errors.append(f"Correlation Matrix is not symmetric: {pair} — matrix[i,j] must equal "
                           f"matrix[j,i] for a valid correlation matrix.")
    if out_of_bounds:
        for pair in out_of_bounds:
            errors.append(f"Correlation Matrix value out of range (-1 to 1): {pair}")

    if checked_pairs > 0 and not asymmetric_pairs and not out_of_bounds:
        print_pass(f"Checked {checked_pairs} scenario pair(s) — symmetric and within -1 to 1.")
    elif checked_pairs == 0:
        print_info("No off-diagonal scenario pairs found to check.")

    if errors:
        for e in errors: print_error(e)
    if warnings:
        for w in warnings: print_warn(w)

    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description="Aegis Exposure Engine (AEE) — validate all data in "
                                              "the workbook before simulation.")
    ap.add_argument("workbook", help="Path to the workbook .xlsx file (Aegis Exposure Engine model)")
    args = ap.parse_args()

    print(BOLD + "\n" + "="*70)
    print("AEGIS EXPOSURE ENGINE (AEE)")
    print("Quantified Cyber Risk, Board-Ready")
    print("-"*70)
    print("DATA VALIDATION")
    print("="*70 + RESET)

    try:
        wb = load_workbook(args.workbook)
    except FileNotFoundError:
        print_error(f"Workbook not found: '{args.workbook}'")
        sys.exit(1)
    except Exception as e:
        print_error(f"Could not open workbook: {e}")
        sys.exit(1)

    print_info(f"Workbook loaded: {args.workbook}")
    print_info(f"Tabs: {', '.join(wb.sheetnames)}")

    all_errors = []
    all_warnings = []
    scenario_names = []

    if "Scenario Inputs" in wb.sheetnames:
        errors, warnings, names = validate_scenario_inputs(wb["Scenario Inputs"])
        all_errors.extend(errors); all_warnings.extend(warnings); scenario_names = names

    if "Scale Factors" in wb.sheetnames:
        errors, warnings = validate_scale_factors(wb["Scale Factors"])
        all_errors.extend(errors); all_warnings.extend(warnings)

    if "Cascade Rules" in wb.sheetnames:
        errors, warnings = validate_cascade_rules(wb["Cascade Rules"], scenario_names)
        all_errors.extend(errors); all_warnings.extend(warnings)

    if "Defence Failures" in wb.sheetnames:
        errors, warnings = validate_defence_failures(wb["Defence Failures"], scenario_names)
        all_errors.extend(errors); all_warnings.extend(warnings)

    if "Correlation Matrix" in wb.sheetnames:
        errors, warnings = validate_correlation_matrix(wb["Correlation Matrix"], scenario_names)
        all_errors.extend(errors); all_warnings.extend(warnings)

    # Summary
    print("\n" + BOLD + "="*70)
    print("VALIDATION SUMMARY")
    print("="*70 + RESET)

    if len(all_errors) == 0 and len(all_warnings) == 0:
        print_pass("ALL CHECKS PASSED! Ready for simulation.")
        sys.exit(0)

    if len(all_errors) > 0:
        print_error(f"FOUND {len(all_errors)} ERROR(S)")
        for e in all_errors: print(f"  - {e}")
        sys.exit(1)
    else:
        print_warn(f"Found {len(all_warnings)} warning(s)")
        for w in all_warnings: print(f"  - {w}")
        sys.exit(0)


if __name__ == "__main__":
    main()