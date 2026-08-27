#!/usr/bin/env python3
"""
populate_workbook_data.py — Aegis Exposure Engine (AEE)
--------------------------------
Aegis Exposure Engine — Quantified Cyber Risk, Board-Ready.
Populates all tabs of the workbook with realistic example data for a
mid-to-large Nigerian financial institution.

NEW:
- Scale Factors tab with reference baseline values
- Response Cost values from CyberDome DFIR commercial proposal (July 2026)

Usage:
    python populate_workbook_data.py "Cyber_Loss_Model.xlsx"

Requirements:
    pip install openpyxl
"""

import argparse
import sys
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

# ----------------------------------------------------------------------
# Force UTF-8 console output. Windows terminals default to a legacy
# codepage (e.g. cp1252) that cannot render the Naira sign, em-dashes,
# or the checkmark/warning symbols used throughout this script's
# console output, which raises UnicodeEncodeError on print(). This
# reconfigures stdout/stderr to UTF-8 regardless of the OS default, so
# the script behaves the same on Windows, macOS, and Linux. Wrapped in
# try/except since reconfigure() is only available on text streams
# with that method (Python 3.7+ on a real console); if it's ever
# unavailable, printing falls back to whatever the platform provides
# rather than crashing the whole script over a cosmetic concern.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# ----------------------------------------------------------------------
# Styling
# ----------------------------------------------------------------------
NAVY = "1F3864"
ACCENT = "2E75B6"
LIGHT = "D9E6F2"
WHITE = "FFFFFF"
thin = Side(style="thin", color="BFBFBF")
border_all = Border(left=thin, right=thin, top=thin, bottom=thin)
FONT = "Arial"

NGN0 = '"₦"#,##0;("₦"#,##0);"-"'
PCT1 = '0.0%'


def style_cell(cell, bold=False, number_format=None, align="center"):
    cell.font = Font(name=FONT, bold=bold, size=10)
    cell.border = border_all
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
    if number_format:
        cell.number_format = number_format
    return cell


def title_bar(ws, text, col_end, row=1):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=col_end)
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name=FONT, bold=True, color=WHITE, size=14)
    c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[row].height = 28


def subtitle(ws, text, row, col_end):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=col_end)
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(name=FONT, italic=True, color=ACCENT, size=10)
    ws.row_dimensions[row].height = 16


def add_dropdown_validation(ws, cell_range, options, prompt_title, prompt_text):
    formula = '"' + ",".join(options) + '"'
    dv = DataValidation(
        type="list", formula1=formula, allow_blank=True,
        showDropDown=False, showInputMessage=True, showErrorMessage=True,
    )
    dv.promptTitle = prompt_title
    dv.prompt = prompt_text
    dv.errorTitle = "Invalid entry"
    dv.error = f"Please choose one of: {', '.join(options)}."
    ws.add_data_validation(dv)
    dv.add(cell_range)
    return dv


def main():
    ap = argparse.ArgumentParser(
        description="Aegis Exposure Engine (AEE) — populate workbook with realistic example data."
    )
    ap.add_argument("workbook", help="Path to the workbook .xlsx file (Aegis Exposure Engine model)")
    ap.add_argument("--output", default=None, help="Path to save the populated workbook")
    ap.add_argument("--force", action="store_true",
                     help="Overwrite tabs that already contain data. Without this flag, any "
                          "tab whose first data cell already has a value is left untouched and "
                          "skipped, so re-running this script never silently clobbers real data "
                          "you (or an earlier run) already entered. Tabs that are empty or "
                          "don't exist yet are always populated regardless of this flag.")
    args = ap.parse_args()

    print("=" * 70)
    print("AEGIS EXPOSURE ENGINE (AEE)")
    print("Quantified Cyber Risk, Board-Ready")
    print("=" * 70)
    print(f"Loading {args.workbook} ...")
    try:
        wb = load_workbook(args.workbook)
    except FileNotFoundError:
        print(f"ERROR: workbook not found at '{args.workbook}'.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: could not open workbook: {e}", file=sys.stderr)
        sys.exit(1)

    def should_populate(sheet_name, first_data_row, data_col=2, label=None):
        """Return True if `sheet_name` should be (re)written: either it
        doesn't exist yet / is empty, or --force was passed. Prints a
        skip message and returns False if the tab already has a value
        in its first data cell and --force was not given — this is
        what stops a routine re-run from silently overwriting real
        data with placeholder example values. `label` overrides the
        name used in the skip message, for cases (like BI columns on
        Scenario Inputs) where the check applies to only part of a
        tab that always exists."""
        label = label or sheet_name
        if args.force:
            return True
        if sheet_name not in wb.sheetnames:
            return True
        ws = wb[sheet_name]
        has_data = ws.cell(row=first_data_row, column=data_col).value not in (None, "")
        if has_data:
            print(f"  \u23ed\ufe0f  Skipping '{label}' — already contains data. "
                  f"Re-run with --force to overwrite.")
            return False
        return True

    # ------------------------------------------------------------------
    # Scale Factors Tab
    # ------------------------------------------------------------------
    def _populate_scale_factors():
        print("  Creating/Updating Scale Factors tab...")
        print("    ⚠️  WARNING: Current Value and Weight columns below are ILLUSTRATIVE")
        print("       PLACEHOLDERS for a hypothetical institution, not this workbook's real")
        print("       figures. Replace with actual counts and reviewed weights before use —")
        print("       see the amber cells and comment.")
        if "Scale Factors" not in wb.sheetnames:
            ws = wb.create_sheet("Scale Factors")
            ws.sheet_view.showGridLines = False
            print("    ✓ Created Scale Factors tab")
        else:
            ws = wb["Scale Factors"]
            print("    ✓ Updating Scale Factors tab")

        ws.column_dimensions["A"].width = 5
        ws.column_dimensions["B"].width = 35
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions["D"].width = 20
        ws.column_dimensions["E"].width = 30
        ws.column_dimensions["F"].width = 20

        title_bar(ws, "Scale Factors — Institution Size & Complexity", 6)
        subtitle(ws, "Defines the scale of the institution to adjust loss ranges. "
                     "Each factor maps to a multiplier (Low=1.0, Medium=1.5, High=2.5, Very High=4.0).",
                 2, 6)

        r = 4
        for i, h in enumerate(["Factor", "Current Value", "Multiplier Rating", "Description", "Weight (%)"]):
            cell = ws.cell(row=r, column=2 + i, value=h)
            cell.font = Font(name=FONT, bold=True, color=WHITE, size=10)
            cell.fill = PatternFill("solid", fgColor=NAVY)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border_all
        ws.row_dimensions[r].height = 30
        r += 1

        scale_factors = [
            ["Users (total active)", 5000000, "Medium", "Total number of active users/customers", 20],
            ["Digital Platforms", 8, "Medium", "Number of digital platforms (mobile apps, web, USSD, etc.)", 15],
            ["Servers / Endpoints", 800, "High", "Total servers, VMs, containers, endpoints", 20],
            ["APIs", 150, "High", "Number of public/internal APIs", 15],
            ["Third-Party Integrations", 40, "Medium", "Number of third-party vendors, APIs, services", 15],
            ["Applications / Repositories", 120, "High", "Number of applications, microservices, repos", 15],
        ]

        # PLACEHOLDER VALUES — "Users", "Digital Platforms", etc. below are illustrative
        # example counts for a hypothetical mid-to-large institution, not this institution's
        # real figures. The Weight (%) column is a judgment call about how much each factor
        # should influence the overall Scale Multiplier and is just as much a placeholder as
        # the counts — it must be reviewed and agreed by a risk owner, not left as shipped.
        PLACEHOLDER_FILL = "FFE699"  # amber — visually distinct from other data cells
        from openpyxl.comments import Comment

        row_refs = {}
        for factor, value, rating, description, weight in scale_factors:
            row_refs[factor] = r
            ws.cell(row=r, column=2, value=factor)
            ws.cell(row=r, column=3, value=value)
            ws.cell(row=r, column=4, value=rating)
            ws.cell(row=r, column=5, value=description)
            ws.cell(row=r, column=6, value=weight / 100)

            style_cell(ws.cell(row=r, column=2), align="left")
            style_cell(ws.cell(row=r, column=3), align="center")
            style_cell(ws.cell(row=r, column=4), bold=True, align="center", number_format=PCT1)
            style_cell(ws.cell(row=r, column=5), align="left")
            style_cell(ws.cell(row=r, column=6), align="center", number_format=PCT1)
            ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=PLACEHOLDER_FILL)
            ws.cell(row=r, column=6).fill = PatternFill("solid", fgColor=PLACEHOLDER_FILL)
            r += 1

        placeholder_note = Comment(
            "PLACEHOLDER VALUES — NOT THIS INSTITUTION'S REAL DATA.\n\n"
            "The amber 'Current Value' cells are illustrative example counts for a "
            "hypothetical mid-to-large institution. Replace each with this institution's "
            "actual figure (real user count, real server count, etc.) before use.\n\n"
            "The amber 'Weight (%)' cells reflect a judgment call about how much each factor "
            "should influence the overall Scale Multiplier. This is not a neutral default — "
            "it must be reviewed and agreed by a risk owner, since it directly changes the "
            "multiplier applied to every Primary and Secondary Loss range in the model.",
            "populate_workbook_data.py"
        )
        placeholder_note.width = 380
        placeholder_note.height = 180
        ws["B" + str(4)].comment = placeholder_note

        add_dropdown_validation(ws, f"D{row_refs['Users (total active)']}:D{row_refs['Applications / Repositories']}",
                                 ["Low", "Medium", "High", "Very High"],
                                 "Multiplier Rating", "Select based on institution size.")

        r += 1
        note = ws.cell(row=r, column=2, value="The Scale Multiplier is calculated as the weighted average. "
                       "Applied to all Primary and Secondary Loss ranges. Amber cells above are "
                       "placeholders — see cell comment on the header row.")
        note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
        note.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=2, end_row=r + 1, end_column=6)
        print("    ✓ Scale Factors tab added (PLACEHOLDER — see amber cells)")

    if should_populate("Scale Factors", first_data_row=5, data_col=2):
        _populate_scale_factors()

    # ------------------------------------------------------------------
    # Insurance Tab
    # ------------------------------------------------------------------
    if "Insurance" in wb.sheetnames and should_populate("Insurance", first_data_row=5, data_col=3):
        ws = wb["Insurance"]
        print("  Populating Insurance tab...")
        ws.cell(row=5, column=3, value=500000000)
        ws.cell(row=6, column=3, value=50000000000)
        ws.cell(row=7, column=3, value=0)
        ws.cell(row=8, column=3, value=2500000000)
        for row in [5, 6, 7, 8]:
            style_cell(ws.cell(row=row, column=3), bold=True, number_format=NGN0 if row != 7 else PCT1)
            ws.cell(row=row, column=3).fill = PatternFill("solid", fgColor=LIGHT)
        print("    ✓ Insurance data added")

    # ------------------------------------------------------------------
    # Capital Tab
    # ------------------------------------------------------------------
    if "Capital" in wb.sheetnames and should_populate("Capital", first_data_row=5, data_col=3):
        ws = wb["Capital"]
        print("  Populating Capital tab...")
        ws.cell(row=5, column=3, value=0.05)
        ws.cell(row=6, column=3, value=600000000000)
        ws.cell(row=7, column=3, value=0.30)
        ws.cell(row=8, column=3, value=0.10)
        for row in [5, 6, 7, 8]:
            fmt = NGN0 if row == 6 else PCT1 if row in [5, 7, 8] else None
            style_cell(ws.cell(row=row, column=3), bold=True, number_format=fmt)
            ws.cell(row=row, column=3).fill = PatternFill("solid", fgColor=LIGHT)
        print("    ✓ Capital data added")

    # ------------------------------------------------------------------
    # Controls Tab
    # ------------------------------------------------------------------
    if "Controls" in wb.sheetnames and should_populate("Controls", first_data_row=2, data_col=1):
        ws = wb["Controls"]
        print("  Populating Controls tab...")
        controls = [
            ["Next-Gen EDR", "ALL", 350000000, 0.25, 0.55],
            ["MFA Enforcement", "Business email compromise / payment fraud", 150000000, 0.30, 0.70],
            ["Immutable Backups", "Ransomware / destructive malware", 200000000, 0.20, 0.60],
            ["SIEM & SOC Enhancement", "ALL", 400000000, 0.40, 0.65],
            ["Vendor Risk Management", "Critical vendor data breach (customer PII)", 180000000, 0.15, 0.50],
            ["DDoS Mitigation", "DDoS against digital/USSD channels", 250000000, 0.35, 0.70],
        ]
        row = 2
        for ctrl in controls:
            ws.cell(row=row, column=1, value=ctrl[0])
            ws.cell(row=row, column=2, value=ctrl[1])
            ws.cell(row=row, column=3, value=ctrl[2])
            ws.cell(row=row, column=4, value=ctrl[3])
            ws.cell(row=row, column=5, value=ctrl[4])
            style_cell(ws.cell(row=row, column=1), align="left")
            style_cell(ws.cell(row=row, column=2), align="left")
            style_cell(ws.cell(row=row, column=3), bold=True, number_format=NGN0)
            style_cell(ws.cell(row=row, column=4), number_format=PCT1)
            style_cell(ws.cell(row=row, column=5), number_format=PCT1)
            row += 1
        print(f"    ✓ {len(controls)} controls added")

    # ------------------------------------------------------------------
    # Incident History
    # ------------------------------------------------------------------
    if "Incident History" in wb.sheetnames and should_populate("Incident History", first_data_row=2, data_col=1):
        ws = wb["Incident History"]
        print("  Populating Incident History tab...")
        history = [
            [2022, 12500000000, "DDoS + minor vendor incident", "Internal records"],
            [2023, 8200000000, "BEC fraud; limited recovery", "Internal records"],
            [2024, 47500000000, "Major ransomware + outage combination", "Internal records"],
            [2025, 22300000000, "Core banking outage (3 days) + regulatory fine", "Internal records"],
        ]
        row = 2
        for entry in history:
            ws.cell(row=row, column=1, value=entry[0])
            ws.cell(row=row, column=2, value=entry[1])
            ws.cell(row=row, column=3, value=entry[2])
            ws.cell(row=row, column=4, value=entry[3])
            style_cell(ws.cell(row=row, column=1), align="center")
            style_cell(ws.cell(row=row, column=2), bold=True, number_format=NGN0)
            style_cell(ws.cell(row=row, column=3), align="left")
            style_cell(ws.cell(row=row, column=4), align="left")
            row += 1
        print(f"    ✓ {len(history)} incident records added")

    # ------------------------------------------------------------------
    # Near Miss
    # ------------------------------------------------------------------
    if "Near Miss" in wb.sheetnames and should_populate("Near Miss", first_data_row=2, data_col=1):
        ws = wb["Near Miss"]
        print("  Populating Near Miss tab...")
        near_misses = [
            ["Ransomware / destructive malware", "2026-03-15", "High", "Ransomware detected in test environment"],
            ["Core banking system outage", "2026-02-10", "Medium", "Minor service degradation"],
            ["Business email compromise / payment fraud", "2026-01-22", "High", "Phishing attempt caught by SOC"],
            ["Third-party/API compromise", "2025-12-05", "Medium", "Suspicious API calls blocked"],
            ["DDoS against digital/USSD channels", "2025-11-18", "Low", "Minor DDoS attempt mitigated"],
        ]
        row = 2
        for nm in near_misses:
            ws.cell(row=row, column=1, value=nm[0])
            ws.cell(row=row, column=2, value=nm[1])
            ws.cell(row=row, column=3, value=nm[2])
            ws.cell(row=row, column=4, value=nm[3])
            style_cell(ws.cell(row=row, column=1), align="left")
            style_cell(ws.cell(row=row, column=2), align="center")
            style_cell(ws.cell(row=row, column=3), align="center")
            style_cell(ws.cell(row=row, column=4), align="left")
            row += 1
        print(f"    ✓ {len(near_misses)} near-miss records added")

    # ------------------------------------------------------------------
    # Cascade Rules
    # ------------------------------------------------------------------
    if "Cascade Rules" in wb.sheetnames and should_populate("Cascade Rules", first_data_row=5, data_col=2):
        ws = wb["Cascade Rules"]
        print("  Populating Cascade Rules tab...")
        cascades = [
            ["Ransomware / destructive malware", "Core banking system outage (availability)", 0.40],
            ["Critical vendor data breach (customer PII)", "Third-party/API compromise (open banking)", 0.35],
            ["Core banking system outage (availability)", "DDoS against digital/USSD channels", 0.15],
            ["Exploitation of Unidentified OWASP Vulnerability on Critical Customer-Facing Applications", "Critical vendor data breach (customer PII)", 0.25],
        ]
        row = 5
        for c in cascades:
            ws.cell(row=row, column=2, value=c[0])
            ws.cell(row=row, column=3, value=c[1])
            ws.cell(row=row, column=4, value=c[2])
            style_cell(ws.cell(row=row, column=2), align="left")
            style_cell(ws.cell(row=row, column=3), align="left")
            style_cell(ws.cell(row=row, column=4), number_format=PCT1)
            row += 1
        print(f"    ✓ {len(cascades)} cascade rules added")

    # ------------------------------------------------------------------
    # Defence Failures
    # ------------------------------------------------------------------
    if "Defence Failures" in wb.sheetnames and should_populate("Defence Failures", first_data_row=5, data_col=2):
        ws = wb["Defence Failures"]
        print("  Populating Defence Failures tab...")
        failures = [
            ["MFA Failure", "Business email compromise / payment fraud", 0.15, 0.25],
            ["Phishing Filter Failure", "Business email compromise / payment fraud", 0.20, 0.30],
            ["Backup Failure", "Ransomware / destructive malware", 0.12, 0.35],
            ["Patch Management Failure", "Exploitation of Unidentified OWASP Vulnerability on Critical Customer-Facing Applications", 0.18, 0.25],
            ["SOC Alert Fatigue", "ALL", 0.10, 0.15],
        ]
        row = 5
        for f in failures:
            ws.cell(row=row, column=2, value=f[0])
            ws.cell(row=row, column=3, value=f[1])
            ws.cell(row=row, column=4, value=f[2])
            ws.cell(row=row, column=5, value=f[3])
            style_cell(ws.cell(row=row, column=2), align="left")
            style_cell(ws.cell(row=row, column=3), align="left")
            style_cell(ws.cell(row=row, column=4), number_format=PCT1)
            style_cell(ws.cell(row=row, column=5), number_format=PCT1)
            row += 1
        print(f"    ✓ {len(failures)} defence failure records added")

    # ------------------------------------------------------------------
    # Correlation Matrix
    # ------------------------------------------------------------------
    def _populate_correlation_matrix():
        print("  Populating Correlation Matrix tab...")
        print("    ⚠️  WARNING: coefficients below are ILLUSTRATIVE PLACEHOLDERS, not calibrated")
        print("       values. They must be reviewed and replaced by a risk owner before this")
        print("       tab is used for any real decision — see the amber cells and comment.")
        if "Correlation Matrix" not in wb.sheetnames:
            ws = wb.create_sheet("Correlation Matrix")
            ws.sheet_view.showGridLines = False
            print("    ✓ Created Correlation Matrix tab")
        else:
            ws = wb["Correlation Matrix"]

        scenarios = [
            "Critical vendor data breach (customer PII)",
            "Core banking system outage (availability)",
            "Ransomware / destructive malware",
            "Insider-enabled fraud / data misuse",
            "DDoS against digital/USSD channels",
            "Third-party/API compromise (open banking)",
            "Exploitation of Unidentified OWASP Vulnerability on Critical Customer-Facing Applications",
            "Business email compromise / payment fraud",
        ]

        PLACEHOLDER_FILL = "FFE699"  # amber — visually distinct from the navy headers / light-blue data cells
        from openpyxl.comments import Comment

        for i, name in enumerate(scenarios):
            ws.cell(row=1, column=2 + i, value=name)
            style_cell(ws.cell(row=1, column=2 + i), bold=True, align="center")
            ws.cell(row=1, column=2 + i).fill = PatternFill("solid", fgColor=NAVY)
            ws.cell(row=1, column=2 + i).font = Font(name=FONT, bold=True, color=WHITE, size=10)

        for i, name in enumerate(scenarios):
            ws.cell(row=2 + i, column=1, value=name)
            style_cell(ws.cell(row=2 + i, column=1), bold=True, align="center")
            ws.cell(row=2 + i, column=1).fill = PatternFill("solid", fgColor=NAVY)
            ws.cell(row=2 + i, column=1).font = Font(name=FONT, bold=True, color=WHITE, size=10)

        # PLACEHOLDER VALUES — illustrative only, not derived from any actual incident history,
        # threat intelligence, or statistical estimation. A risk owner must review every
        # off-diagonal coefficient against real scenario relationships (see Methodology
        # Appendix H) before this tab is used for a live simulation. The amber fill and cell
        # comment below are deliberate — do not remove them without replacing the underlying
        # numbers with genuinely calibrated values first.
        matrix = [
            [1.00, 0.15, 0.20, 0.05, 0.10, 0.45, 0.10, 0.10],
            [0.15, 1.00, 0.55, 0.05, 0.30, 0.10, 0.15, 0.05],
            [0.20, 0.55, 1.00, 0.10, 0.15, 0.20, 0.20, 0.05],
            [0.05, 0.05, 0.10, 1.00, 0.05, 0.10, 0.05, 0.05],
            [0.10, 0.30, 0.15, 0.05, 1.00, 0.10, 0.10, 0.05],
            [0.45, 0.10, 0.20, 0.10, 0.10, 1.00, 0.15, 0.10],
            [0.10, 0.15, 0.20, 0.05, 0.10, 0.15, 1.00, 0.10],
            [0.10, 0.05, 0.05, 0.05, 0.05, 0.10, 0.10, 1.00],
        ]
        for i, row_data in enumerate(matrix):
            for j, val in enumerate(row_data):
                cell = ws.cell(row=2 + i, column=2 + j, value=val)
                style_cell(cell, number_format="0.00", align="center")
                if i != j:
                    cell.fill = PatternFill("solid", fgColor=PLACEHOLDER_FILL)

        placeholder_note = Comment(
            "PLACEHOLDER VALUES — NOT CALIBRATED.\n\n"
            "Every amber off-diagonal coefficient in this matrix is an illustrative example, "
            "not a value derived from this institution's incident history, threat intelligence, "
            "or statistical estimation. Before this tab is used for a live simulation whose "
            "output informs a real decision, a risk owner must review each coefficient and "
            "either replace it with a genuinely calibrated value or set it to 0 (independent) "
            "if no real relationship is known.\n\n"
            "An undocumented correlation coefficient is exactly the kind of falsely precise "
            "number the Methodology (Appendix H) warns against — treat these amber cells as "
            "a starting layout to overwrite, not a finished input.",
            "populate_workbook_data.py"
        )
        placeholder_note.width = 380
        placeholder_note.height = 180
        ws["A1"].comment = placeholder_note

        ws.column_dimensions["A"].width = 55
        for col in range(2, 10):
            ws.column_dimensions[get_column_letter(col)].width = 14
        print(f"    ✓ {len(scenarios)}x{len(scenarios)} correlation matrix added (PLACEHOLDER — see amber cells)")

    if should_populate("Correlation Matrix", first_data_row=2, data_col=2):
        _populate_correlation_matrix()

    # ------------------------------------------------------------------
    # BI Columns
    # ------------------------------------------------------------------
    if "Scenario Inputs" in wb.sheetnames and should_populate("Scenario Inputs", first_data_row=6, data_col=19, label="Business Interruption columns (S-AA)"):
        ws = wb["Scenario Inputs"]
        print("  Populating BI columns on Scenario Inputs tab...")
        print("    ℹ️  Response Cost (columns S-U) from CyberDome DFIR proposal (July 2026) —")
        print("       sourced, but applied uniformly across all scenarios. Consider")
        print("       differentiating by scenario complexity before relying on it.")
        print("    ⚠️  Daily BI Rate and Recovery Days (columns V-AA) are ILLUSTRATIVE")
        print("       PLACEHOLDERS per scenario, not this institution's real figures.")

        # Response Cost (cols 19-21 / S-U): Min=28.35M, ML=37.17M, Max=60M, sourced from the
        # CyberDome DFIR commercial proposal (July 2026) — same figure applied to every
        # scenario below. This is a real external source, but applying one uniform response
        # cost regardless of scenario complexity is a simplification; differentiate by
        # scenario if better data becomes available.
        #
        # Daily BI Rate (cols 22-24 / V-X) and Recovery Days (cols 25-27 / Y-AA) are NOT
        # sourced from CyberDome or any external reference — they are illustrative
        # placeholders reflecting a plausible relative ordering across scenario severity,
        # and must be reviewed and replaced with this institution's own estimates.
        bi_data = [
            [28350000, 37170000, 60000000, 5000000, 15000000, 40000000, 3, 7, 21],
            [28350000, 37170000, 60000000, 20000000, 50000000, 120000000, 1, 3, 7],
            [28350000, 37170000, 60000000, 10000000, 30000000, 80000000, 2, 5, 14],
            [28350000, 37170000, 60000000, 2000000, 8000000, 25000000, 1, 2, 5],
            [28350000, 37170000, 60000000, 15000000, 40000000, 100000000, 0.5, 1, 3],
            [28350000, 37170000, 60000000, 0, 0, 0, 0, 0, 0],
            [28350000, 37170000, 60000000, 10000000, 25000000, 60000000, 1, 3, 10],
            [28350000, 37170000, 60000000, 0, 0, 0, 0, 0, 0],
        ]

        PLACEHOLDER_FILL = "FFE699"  # amber — Daily BI Rate / Recovery Days (not sourced)
        SOURCED_FILL = LIGHT         # existing light-blue — Response Cost (sourced, see note above)
        from openpyxl.comments import Comment

        # CRITICAL: read_business_interruption() in cyber_loss_monte_carlo_finalv5.py detects
        # the expanded 9-column Min/ML/Max layout (vs. the simple 3-column point-estimate
        # layout) by checking whether row 4, column 19 (S4) is populated. Without this header
        # row, the reader falls back to the simple layout and misreads column 21 (Response
        # Cost Max) as "Recovery Days" — turning a currency figure into a days figure and
        # inflating Business Interruption cost by several orders of magnitude. This header
        # row is a functional requirement, not decoration — do not remove it.
        bi_headers = ["Response Cost Min", "Response Cost ML", "Response Cost Max",
                      "Daily BI Rate Min", "Daily BI Rate ML", "Daily BI Rate Max",
                      "Recovery Days Min", "Recovery Days ML", "Recovery Days Max"]
        for col_offset, header in enumerate(bi_headers):
            cell = ws.cell(row=4, column=19 + col_offset, value=header)
            cell.font = Font(name=FONT, bold=True, color=WHITE, size=9)
            cell.fill = PatternFill("solid", fgColor=NAVY)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border_all

        row = 6
        for data in bi_data:
            for col_offset, val in enumerate(data):
                cell = ws.cell(row=row, column=19 + col_offset, value=val)
                style_cell(cell, number_format=NGN0 if col_offset < 6 else "0.0", align="center")
                # col_offset 0-2 = Response Cost (sourced); 3-8 = Daily BI Rate / Recovery Days (placeholder)
                cell.fill = PatternFill("solid", fgColor=SOURCED_FILL if col_offset < 3 else PLACEHOLDER_FILL)
            row += 1

        bi_note = Comment(
            "Response Cost (this column group) is sourced from the CyberDome DFIR "
            "commercial proposal (July 2026) but applied UNIFORMLY across every scenario — "
            "consider differentiating by scenario complexity.\n\n"
            "Daily BI Rate and Recovery Days (amber columns to the right) are ILLUSTRATIVE "
            "PLACEHOLDERS, not sourced from CyberDome or any external reference. They must "
            "be reviewed and replaced with this institution's own estimates before use.",
            "populate_workbook_data.py"
        )
        bi_note.width = 340
        bi_note.height = 160
        ws.cell(row=6, column=19).comment = bi_note

        print(f"    ✓ BI data added for {len(bi_data)} scenarios (amber = placeholder, see comment on S6)")

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    output_path = args.output or args.workbook
    wb.save(output_path)
    print(f"\n✅ All data populated successfully!")
    print(f"   Workbook saved to: {output_path}")
    print("\n⚠️  REMINDER: this script fills every tab with illustrative EXAMPLE data so the")
    print("   workbook is runnable end-to-end for testing. Amber-highlighted cells (Scale")
    print("   Factors Current Value/Weight, Correlation Matrix off-diagonal, BI Daily")
    print("   Rate/Recovery Days) are placeholders that must be reviewed and replaced by a")
    print("   risk owner before this workbook is used for any real reporting decision.")
    print("📌 Scale Factors: illustrative baseline values loaded — see amber cells.")
    print("📌 Response Cost: ₦28.35M (Min) / ₦37.17M (ML) / ₦60M (Max), CyberDome DFIR proposal.")


if __name__ == "__main__":
    main()