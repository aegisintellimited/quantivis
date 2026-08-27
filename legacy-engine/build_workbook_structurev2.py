#!/usr/bin/env python3
"""
build_workbook_structure.py — Aegis Exposure Engine (AEE)
--------------------------------
Aegis Exposure Engine — Quantified Cyber Risk, Board-Ready.
One-time workbook scaffolding utility. Adds all required tabs with
headers, dropdown/range data validation, and standard formatting
already applied.

NEW: Creates the 'Scale Factors' tab for institutional size parameters.

Usage:
    python3 build_workbook_structure.py "Cyber_Loss_Quantification_Model.xlsx"
    python3 build_workbook_structure.py "Model.xlsx" --output "Model_v3.xlsx"

Requirements:
    pip install openpyxl
"""

import argparse
import sys
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment

# ----------------------------------------------------------------------
# Force UTF-8 console output. Windows terminals default to a legacy
# codepage (e.g. cp1252) that cannot render the Naira sign, em-dashes,
# or arrow symbols used throughout this script's console output, which
# raises UnicodeEncodeError on print(). This reconfigures stdout/stderr
# to UTF-8 regardless of the OS default, so the script behaves the same
# on Windows, macOS, and Linux.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# ----------------------------------------------------------------------
# Styling constants
# ----------------------------------------------------------------------
NAVY = "1F3864"
ACCENT = "2E75B6"
LIGHT = "D9E6F2"
WHITE = "FFFFFF"
FONT = "Arial"

thin = Side(style="thin", color="BFBFBF")
border_all = Border(left=thin, right=thin, top=thin, bottom=thin)

NGN0 = '"₦"#,##0;("₦"#,##0);"-"'
PCT1 = '0.0%'
DATE_FMT = "yyyy-mm-dd"

BLANK_ROWS_TO_PREP = 40


def load_target_workbook(path):
    try:
        wb = load_workbook(path)
    except FileNotFoundError:
        print(f"ERROR: workbook not found at '{path}'.", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"ERROR: could not open '{path}': {exc}", file=sys.stderr)
        sys.exit(1)
    return wb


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
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[row].height = 16


def style_header_row(ws, row, col_start, col_end, height=30):
    for c in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name=FONT, bold=True, color=WHITE, size=10)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = height


def style_cell(cell, bold=False, number_format=None, align="center"):
    cell.font = Font(name=FONT, bold=bold, size=10)
    cell.border = border_all
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
    if number_format:
        cell.number_format = number_format
    return cell


def set_column_widths(ws, widths):
    if isinstance(widths, dict):
        for col, w in widths.items():
            ws.column_dimensions[col].width = w
    else:
        for i, w in enumerate(widths):
            ws.column_dimensions[get_column_letter(i + 1)].width = w


def prep_blank_data_rows(ws, first_row, n_rows, col_start, col_end, number_formats=None):
    number_formats = number_formats or {}
    for r in range(first_row, first_row + n_rows):
        for c in range(col_start, col_end + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = border_all
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if c in number_formats:
                cell.number_format = number_formats[c]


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


def add_percentage_bounds_validation(ws, cell_range, min_val=0.0, max_val=1.0,
                                      prompt_title="Percentage", prompt_text=None):
    prompt_text = prompt_text or f"Enter a decimal between {min_val:.0%} and {max_val:.0%}."
    dv = DataValidation(
        type="decimal", operator="between",
        formula1=str(min_val), formula2=str(max_val),
        allow_blank=True, showInputMessage=True, showErrorMessage=True,
    )
    dv.promptTitle = prompt_title
    dv.prompt = prompt_text
    dv.errorTitle = "Out of range"
    dv.error = f"Value must be between {min_val:.0%} and {max_val:.0%}."
    ws.add_data_validation(dv)
    dv.add(cell_range)
    return dv


def add_positive_number_validation(ws, cell_range, prompt_title="Amount",
                                    prompt_text="Enter a value of zero or greater."):
    dv = DataValidation(
        type="decimal", operator="greaterThanOrEqual", formula1="0",
        allow_blank=True, showInputMessage=True, showErrorMessage=True,
    )
    dv.promptTitle = prompt_title
    dv.prompt = prompt_text
    dv.errorTitle = "Invalid amount"
    dv.error = "Value must be zero or greater."
    ws.add_data_validation(dv)
    dv.add(cell_range)
    return dv


def add_year_validation(ws, cell_range, min_year=2000, max_year=2100):
    dv = DataValidation(
        type="whole", operator="between",
        formula1=str(min_year), formula2=str(max_year),
        allow_blank=True, showInputMessage=True, showErrorMessage=True,
    )
    dv.promptTitle = "Year"
    dv.prompt = f"Enter a 4-digit year between {min_year} and {max_year}."
    dv.errorTitle = "Invalid year"
    dv.error = f"Year must be between {min_year} and {max_year}."
    ws.add_data_validation(dv)
    dv.add(cell_range)
    return dv


def add_header_comment(ws, cell_ref, text):
    comment = Comment(text, "build_workbook_structure.py")
    comment.width = 340
    comment.height = 160
    ws[cell_ref].comment = comment


# ----------------------------------------------------------------------
# Tab builders
# ----------------------------------------------------------------------
def build_incident_history_tab(wb):
    name = "Incident History"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 10, "B": 22, "C": 40, "D": 30})
    hdr_row = 1
    style_header_row(ws, hdr_row, 1, 4, height=20)
    headers = ["Year", "Actual Annual Loss", "Notes / Scenario Breakdown", "Data Source"]
    for i, h in enumerate(headers):
        ws.cell(row=hdr_row, column=1 + i, value=h)
    ws.cell(row=hdr_row, column=2).number_format = NGN0
    add_header_comment(ws, "A1", "Incident History — used for backtesting. One row per historical year.")
    data_start = hdr_row + 1
    prep_blank_data_rows(ws, data_start, BLANK_ROWS_TO_PREP, 1, 4, number_formats={2: NGN0})
    add_year_validation(ws, f"A{data_start}:A{data_start + BLANK_ROWS_TO_PREP - 1}")
    add_positive_number_validation(ws, f"B{data_start}:B{data_start + BLANK_ROWS_TO_PREP - 1}")
    ws.freeze_panes = f"A{data_start}"
    return ws


def build_controls_tab(wb, scenario_names=None):
    sheet_name = "Controls"
    if sheet_name in wb.sheetnames:
        del wb[sheet_name]
    ws = wb.create_sheet(sheet_name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 30, "B": 38, "C": 18, "D": 20, "E": 20, "F": 34})
    hdr_row = 1
    style_header_row(ws, hdr_row, 1, 6, height=20)
    headers = ["Control Name", "Applies To", "Cost", "Current Effectiveness", "Target Effectiveness", "Notes"]
    for i, h in enumerate(headers):
        ws.cell(row=hdr_row, column=1 + i, value=h)
    ws.cell(row=hdr_row, column=3).number_format = NGN0
    ws.cell(row=hdr_row, column=4).number_format = PCT1
    ws.cell(row=hdr_row, column=5).number_format = PCT1
    add_header_comment(ws, "A1", "Controls — used for Control ROI analysis (--what-if).")
    data_start = hdr_row + 1
    prep_blank_data_rows(ws, data_start, BLANK_ROWS_TO_PREP, 1, 6,
                          number_formats={3: NGN0, 4: PCT1, 5: PCT1})
    if scenario_names:
        add_dropdown_validation(ws, f"B{data_start}:B{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 ["ALL"] + list(scenario_names), "Applies To",
                                 "Choose 'ALL' or a specific scenario.")
    add_positive_number_validation(ws, f"C{data_start}:C{data_start + BLANK_ROWS_TO_PREP - 1}")
    add_percentage_bounds_validation(ws, f"D{data_start}:D{data_start + BLANK_ROWS_TO_PREP - 1}")
    add_percentage_bounds_validation(ws, f"E{data_start}:E{data_start + BLANK_ROWS_TO_PREP - 1}")
    ws.freeze_panes = f"A{data_start}"
    return ws


def build_insurance_tab(wb):
    name = "Insurance"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 3, "B": 40, "C": 22, "D": 3, "E": 44})
    title_bar(ws, "Insurance — Cyber Policy Terms", 5)
    subtitle(ws, "Used to calculate Net Loss and Insurance ROI.", 2, 5)

    r = 4
    style_header_row(ws, r, 2, 3, height=20)
    ws.cell(row=r, column=2, value="Parameter")
    ws.cell(row=r, column=3, value="Value")
    r += 1

    deductible_row = r
    ws.cell(row=r, column=2, value="Deductible (aggregate, per policy year)")
    style_cell(ws.cell(row=r, column=3), bold=True, number_format=NGN0)
    ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=LIGHT)
    r += 1

    limit_row = r
    ws.cell(row=r, column=2, value="Limit (aggregate, per policy year)")
    style_cell(ws.cell(row=r, column=3), bold=True, number_format=NGN0)
    ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=LIGHT)
    r += 1

    coinsurance_row = r
    ws.cell(row=r, column=2, value="Co-insurance / Retention %")
    style_cell(ws.cell(row=r, column=3), bold=True, number_format=PCT1)
    ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=LIGHT)
    r += 1

    premium_row = r
    ws.cell(row=r, column=2, value="Premium (annual, for Insurance ROI)")
    style_cell(ws.cell(row=r, column=3), bold=True, number_format=NGN0)
    ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=LIGHT)
    r += 2

    note = ws.cell(row=r, column=2, value="Deductible and Limit required for Net Loss. "
                   "Co-insurance defaults to 0% if blank. Premium is optional.")
    note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=2, end_row=r + 1, end_column=5)

    add_positive_number_validation(ws, f"C{deductible_row}")
    add_positive_number_validation(ws, f"C{limit_row}")
    add_percentage_bounds_validation(ws, f"C{coinsurance_row}")
    add_positive_number_validation(ws, f"C{premium_row}")
    return ws


def build_capital_tab(wb):
    name = "Capital"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 3, "B": 42, "C": 20, "D": 3, "E": 44})
    title_bar(ws, "Capital — Risk Appetite, Tax & Discounting", 5)
    subtitle(ws, "Used for Capital Impact and discounting Secondary Loss cashflows.", 2, 5)

    r = 4
    style_header_row(ws, r, 2, 3, height=20)
    ws.cell(row=r, column=2, value="Parameter")
    ws.cell(row=r, column=3, value="Value")
    r += 1

    rows_spec = [
        ("Risk Appetite Threshold (% of Capital Base)", PCT1),
        ("Capital Base (₦)", NGN0),
        ("Tax Rate (%)", PCT1),
        ("Discount Rate (%)", PCT1),
    ]

    for label, fmt in rows_spec:
        ws.cell(row=r, column=2, value=label)
        style_cell(ws.cell(row=r, column=3), bold=True, number_format=fmt)
        ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=LIGHT)
        r += 1

    r += 1
    note = ws.cell(row=r, column=2, value="Risk Appetite and Tax Rate as decimals (e.g. 0.05 = 5%). "
                   "Capital Base in ₦. Leave blank to skip corresponding section.")
    note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=2, end_row=r + 1, end_column=5)

    # Data validation will be applied via the populator script
    return ws


def build_near_miss_tab(wb, scenario_names=None):
    name = "Near Miss"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 42, "B": 14, "C": 16, "D": 40})
    hdr_row = 1
    style_header_row(ws, hdr_row, 1, 4, height=20)
    headers = ["Scenario", "Date", "Severity Confidence", "Notes"]
    for i, h in enumerate(headers):
        ws.cell(row=hdr_row, column=1 + i, value=h)
    add_header_comment(ws, "A1", "Near Miss — leading indicator for Vulnerability adjustment.")
    data_start = hdr_row + 1
    prep_blank_data_rows(ws, data_start, BLANK_ROWS_TO_PREP, 1, 4, number_formats={2: DATE_FMT})
    if scenario_names:
        add_dropdown_validation(ws, f"A{data_start}:A{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 list(scenario_names), "Scenario",
                                 "Select the scenario this near miss relates to.")
    add_dropdown_validation(ws, f"C{data_start}:C{data_start + BLANK_ROWS_TO_PREP - 1}",
                             ["High", "Medium", "Low"], "Severity Confidence",
                             "How confident this would have caused a loss?")
    ws.freeze_panes = f"A{data_start}"
    return ws


def build_cascade_rules_tab(wb, scenario_names=None):
    name = "Cascade Rules"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 38, "B": 38, "C": 20, "D": 3, "E": 44})
    title_bar(ws, "Cascade Rules — Trigger → Affected → Uplift", 5)
    subtitle(ws, "If Trigger fires, Affected LEF is uplifted by the percentage. Used with --correlated.", 2, 5)

    r = 4
    style_header_row(ws, r, 2, 4, height=20)
    ws.cell(row=r, column=2, value="Trigger Scenario")
    ws.cell(row=r, column=3, value="Affected Scenario")
    ws.cell(row=r, column=4, value="Probability Uplift")
    r += 1
    data_start = r
    prep_blank_data_rows(ws, data_start, BLANK_ROWS_TO_PREP, 2, 4, number_formats={4: PCT1})

    if scenario_names:
        add_dropdown_validation(ws, f"B{data_start}:B{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 list(scenario_names), "Trigger Scenario", "Scenario that fires.")
        add_dropdown_validation(ws, f"C{data_start}:C{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 list(scenario_names), "Affected Scenario", "Scenario whose LEF is uplifted.")
    add_percentage_bounds_validation(ws, f"D{data_start}:D{data_start + BLANK_ROWS_TO_PREP - 1}")

    note_row = data_start + BLANK_ROWS_TO_PREP + 1
    note = ws.cell(row=note_row, column=2, value="Cascade rules are applied sequentially per trial. Leave empty to disable.")
    note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=note_row, start_column=2, end_row=note_row + 1, end_column=5)
    return ws


def build_defence_failures_tab(wb, scenario_names=None):
    name = "Defence Failures"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 28, "B": 38, "C": 20, "D": 20, "E": 3, "F": 44})
    title_bar(ws, "Defence Failures — Control-Failure Combinations", 6)
    subtitle(ws, "Each row defines a control failure that increases Vulnerability for the affected scenario.", 2, 6)

    r = 4
    style_header_row(ws, r, 2, 5, height=20)
    ws.cell(row=r, column=2, value="Failure Scenario")
    ws.cell(row=r, column=3, value="Affected Scenario")
    ws.cell(row=r, column=4, value="Base Probability")
    ws.cell(row=r, column=5, value="Vulnerability Uplift")
    r += 1
    data_start = r
    prep_blank_data_rows(ws, data_start, BLANK_ROWS_TO_PREP, 2, 5, number_formats={4: PCT1, 5: PCT1})

    if scenario_names:
        add_dropdown_validation(ws, f"B{data_start}:B{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 list(scenario_names), "Failure Scenario", "Name of the failure.")
        add_dropdown_validation(ws, f"C{data_start}:C{data_start + BLANK_ROWS_TO_PREP - 1}",
                                 list(scenario_names), "Affected Scenario", "Scenario whose Vulnerability increases.")
    add_percentage_bounds_validation(ws, f"D{data_start}:D{data_start + BLANK_ROWS_TO_PREP - 1}")
    add_percentage_bounds_validation(ws, f"E{data_start}:E{data_start + BLANK_ROWS_TO_PREP - 1}")

    note_row = data_start + BLANK_ROWS_TO_PREP + 1
    note = ws.cell(row=note_row, column=2, value="Failures stack additively on the same scenario. "
                   "Vulnerability is capped at 1.0.")
    note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=note_row, start_column=2, end_row=note_row + 1, end_column=6)
    return ws


# ----------------------------------------------------------------------
# NEW: Scale Factors tab
# ----------------------------------------------------------------------
def build_scale_factors_tab(wb):
    name = "Scale Factors"
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    set_column_widths(ws, {"A": 5, "B": 35, "C": 18, "D": 20, "E": 30, "F": 20})

    title_bar(ws, "Scale Factors — Institution Size & Complexity", 6)
    subtitle(ws, "Defines institutional size. Each factor maps to a multiplier "
                 "(Low=1.0, Medium=1.5, High=2.5, Very High=4.0). "
                 "The weighted average produces a Scale Multiplier applied to all loss ranges.",
             2, 6)

    r = 4
    style_header_row(ws, r, 2, 6, height=20)
    for i, h in enumerate(["Factor", "Current Value", "Multiplier Rating", "Description", "Weight (%)"]):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    scale_factors = [
        ["Users (total active)", 5000000, "Medium", "Total number of active users/customers", 20],
        ["Digital Platforms", 8, "Medium", "Number of digital platforms (mobile apps, web, USSD, etc.)", 15],
        ["Servers / Endpoints", 800, "High", "Total servers, VMs, containers, endpoints", 20],
        ["APIs", 150, "High", "Number of public/internal APIs", 15],
        ["Third-Party Integrations", 40, "Medium", "Number of third-party vendors, APIs, services", 15],
        ["Applications / Repositories", 120, "High", "Number of applications, microservices, repos", 15],
    ]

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
        r += 1

    add_dropdown_validation(
        ws, f"D{row_refs['Users (total active)']}:D{row_refs['Applications / Repositories']}",
        ["Low", "Medium", "High", "Very High"],
        "Multiplier Rating",
        "Select Low, Medium, High, or Very High based on your institution's size."
    )

    r += 1
    note = ws.cell(row=r, column=2, value="The Scale Multiplier is the weighted average of all factor multipliers. "
                   "Applied to all Primary and Secondary Loss ranges.")
    note.font = Font(name=FONT, size=9, italic=True, color=ACCENT)
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=2, end_row=r + 1, end_column=6)
    return ws


def build_correlation_matrix_tab(wb, scenario_names=None):
    """Build the 'Correlation Matrix' tab.

    read_correlation_matrix() in cyber_loss_monte_carlo_finalv5.py reads
    this tab at FIXED positions (no title bar):
        Row 1, starting at column B: scenario names (column headers)
        Column A, starting at row 2: scenario names (row headers)
        The grid cell where a row's scenario meets a column's scenario:
            a pairwise correlation coefficient between -1 and 1.

    The diagonal (a scenario against itself) is pre-filled with 1.0.
    Used only when the simulation is run with --correlated. If
    `scenario_names` is not supplied, the tab is not built at all — a
    correlation grid with no real scenario names to anchor it would be
    meaningless and unreadable by the simulation script.
    """
    name = "Correlation Matrix"
    if name in wb.sheetnames:
        del wb[name]

    if not scenario_names:
        print("WARNING: No scenarios found on 'Scenario Inputs' — skipping 'Correlation "
              "Matrix' tab (nothing to build it against).")
        return None

    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False

    n = len(scenario_names)
    set_column_widths(ws, {"A": 42})
    for i in range(n):
        ws.column_dimensions[get_column_letter(2 + i)].width = 16

    corner = ws.cell(row=1, column=1, value="Scenario")
    corner.font = Font(name=FONT, bold=True, color=WHITE, size=9)
    corner.fill = PatternFill("solid", fgColor=NAVY)
    corner.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    corner.border = border_all

    for i, sname in enumerate(scenario_names):
        col_header = ws.cell(row=1, column=2 + i, value=sname)
        col_header.font = Font(name=FONT, bold=True, color=WHITE, size=8)
        col_header.fill = PatternFill("solid", fgColor=NAVY)
        col_header.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        col_header.border = border_all
    ws.row_dimensions[1].height = 60

    for i, sname in enumerate(scenario_names):
        r = 2 + i
        row_header = ws.cell(row=r, column=1, value=sname)
        row_header.font = Font(name=FONT, bold=True, color=WHITE, size=9)
        row_header.fill = PatternFill("solid", fgColor=NAVY)
        row_header.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        row_header.border = border_all

        for j in range(n):
            c = 2 + j
            cell = ws.cell(row=r, column=c)
            cell.border = border_all
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if i == j:
                cell.value = 1.0
                cell.font = Font(name=FONT, size=10, bold=True, color="808080")
                cell.fill = PatternFill("solid", fgColor=LIGHT)
            else:
                cell.fill = PatternFill("solid", fgColor=WHITE)

    add_header_comment(
        ws, "A1",
        "Correlation Matrix — optional. Only read when the simulation is run with "
        "--correlated. Enter a pairwise correlation coefficient (-1 to 1) between any two "
        "scenarios: positive means they tend to be worse (or quieter) together in the same "
        "simulated year; negative means one tends to be worse when the other is quieter. "
        "Leave off-diagonal cells at 0 (or blank) for scenarios you believe are genuinely "
        "independent — most pairs should be. The diagonal (a scenario against itself) should "
        "stay at 1.0. IMPORTANT: row and column headers must match the scenario names on "
        "'Scenario Inputs' exactly, or the reader will ignore this tab and treat every "
        "scenario as independent."
    )

    if n > 0:
        last_col_letter = get_column_letter(1 + n)
        grid_range = f"B2:{last_col_letter}{1 + n}"
        add_percentage_bounds_validation(
            ws, grid_range, -1.0, 1.0, prompt_title="Correlation Coefficient",
            prompt_text="Enter a decimal between -1.00 and 1.00 (e.g. 0.30 = a moderate "
                        "positive correlation). Leave at 0 for independent scenarios. The "
                        "diagonal should stay at 1.00 — a scenario is always perfectly "
                        "correlated with itself."
        )

    ws.freeze_panes = "B2"
    return ws


def build_bi_columns(wb):
    """Add the expanded Business Interruption header row (S4:AA4) to the
    'Scenario Inputs' tab, and light validation on the data rows below it.

    CRITICAL: read_business_interruption() in cyber_loss_monte_carlo_finalv5.py
    detects the expanded 9-column Min/ML/Max BI layout (vs. the simpler
    3-column point-estimate layout) by checking whether row 4, column 19
    (S4) is populated. Without this header row present, the reader falls
    back to the simple layout and will misinterpret column 21 (Response
    Cost Max) as "Recovery Days" — turning a currency figure into a days
    figure and inflating Business Interruption cost by several orders of
    magnitude. This header row is a functional requirement for any
    workbook using the 9-column layout, not decoration — always call this
    before writing 9-column BI data with populate_workbook_data.py or by
    hand.

    Columns S-U: Response Cost Min/ML/Max
    Columns V-X: Daily BI Rate Min/ML/Max
    Columns Y-AA: Recovery Days Min/ML/Max
    """
    if "Scenario Inputs" not in wb.sheetnames:
        return
    ws = wb["Scenario Inputs"]

    headers = ["Response Cost Min", "Response Cost ML", "Response Cost Max",
               "Daily BI Rate Min", "Daily BI Rate ML", "Daily BI Rate Max",
               "Recovery Days Min", "Recovery Days ML", "Recovery Days Max"]
    for col_offset, header in enumerate(headers):
        col = 19 + col_offset
        cell = ws.cell(row=4, column=col, value=header)
        cell.font = Font(name=FONT, bold=True, color=WHITE, size=9)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border_all
        ws.column_dimensions[get_column_letter(col)].width = 14

    # Light validation and formatting on up to BLANK_ROWS_TO_PREP scenario rows below
    # the header, so the columns look ready-to-fill even before any scenario rows exist.
    last_row = 5
    row = 6
    while ws.cell(row=row, column=2).value not in (None, ""):
        last_row = row
        row += 1
    data_end = max(last_row, 6 + BLANK_ROWS_TO_PREP - 1)

    for col_offset in range(9):
        col = 19 + col_offset
        is_days_col = col_offset >= 6
        number_format = "0.0" if is_days_col else NGN0
        for r in range(6, data_end + 1):
            cell = ws.cell(row=r, column=col)
            if cell.value is None:
                cell.number_format = number_format
                cell.border = border_all
        col_letter = get_column_letter(col)
        col_header_text = headers[col_offset]
        if is_days_col:
            add_positive_number_validation(
                ws, f"{col_letter}6:{col_letter}{data_end}", prompt_title="Recovery Days",
                prompt_text="Estimated recovery time in days for this point of the range "
                            "(zero or greater)."
            )
        else:
            add_positive_number_validation(
                ws, f"{col_letter}6:{col_letter}{data_end}", prompt_title=col_header_text,
                prompt_text="Enter an amount in ₦ (zero or greater)."
            )

    return ws


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def read_existing_scenario_names(wb):
    if "Scenario Inputs" not in wb.sheetnames:
        return []
    ws = wb["Scenario Inputs"]
    names = []
    row = 6
    while ws.cell(row=row, column=2).value not in (None, ""):
        names.append(ws.cell(row=row, column=2).value)
        row += 1
    return names


def apply_confidence_dropdown_to_scenario_inputs(wb):
    if "Scenario Inputs" not in wb.sheetnames:
        return
    ws = wb["Scenario Inputs"]
    last_row = 5
    row = 6
    while ws.cell(row=row, column=2).value not in (None, ""):
        last_row = row
        row += 1
    if last_row <= 5:
        return
    add_dropdown_validation(ws, f"P6:P{last_row}", ["High", "Medium", "Low"],
                             "Data Confidence", "Rate calibration confidence.")


def brand_instructions_tab(wb):
    """Stamp the Instructions tab (A1/A2) with the Aegis Exposure Engine (AEE)
    brand, without disturbing the rest of the tab's existing content — the
    methodology explanation, tab guide, and colour convention rows are left
    exactly as they are. Safe to call on a workbook that doesn't have an
    Instructions tab (does nothing in that case)."""
    if "Instructions" not in wb.sheetnames:
        return
    ws = wb["Instructions"]

    title_cell = ws["A1"]
    if title_cell.value:
        title_cell.value = "Aegis Exposure Engine (AEE)"
    subtitle_cell = ws["A2"]
    if subtitle_cell.value:
        subtitle_cell.value = ("Quantified Cyber Risk, Board-Ready. " + str(subtitle_cell.value))


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
NEW_TAB_ORDER = [
    "Incident History",
    "Controls",
    "Insurance",
    "Capital",
    "Near Miss",
    "Cascade Rules",
    "Defence Failures",
    "Scale Factors",
    "Correlation Matrix",
]


def main():
    ap = argparse.ArgumentParser(description="Aegis Exposure Engine (AEE) — workbook scaffolding "
                                              "utility. Scaffolds all optional tabs and BI columns.")
    ap.add_argument("workbook", help="Path to the existing workbook .xlsx file")
    ap.add_argument("--output", default=None, help="Path to save the scaffolded workbook.")
    args = ap.parse_args()

    print("=" * 70)
    print("AEGIS EXPOSURE ENGINE (AEE)")
    print("Quantified Cyber Risk, Board-Ready")
    print("=" * 70)
    print(f"Loading {args.workbook} ...")
    wb = load_target_workbook(args.workbook)

    scenario_names = read_existing_scenario_names(wb)
    if scenario_names:
        print(f"Found {len(scenario_names)} scenario(s).")
    else:
        print("No scenarios found; dropdowns will be free-text.")

    print("Building 'Incident History' tab ...")
    build_incident_history_tab(wb)

    print("Building 'Controls' tab ...")
    build_controls_tab(wb, scenario_names=scenario_names)

    print("Building 'Insurance' tab ...")
    build_insurance_tab(wb)

    print("Building 'Capital' tab ...")
    build_capital_tab(wb)

    print("Building 'Near Miss' tab ...")
    build_near_miss_tab(wb, scenario_names=scenario_names)

    print("Building 'Cascade Rules' tab ...")
    build_cascade_rules_tab(wb, scenario_names=scenario_names)

    print("Building 'Defence Failures' tab ...")
    build_defence_failures_tab(wb, scenario_names=scenario_names)

    print("Building 'Scale Factors' tab ...")
    build_scale_factors_tab(wb)

    print("Adding Business Interruption columns (S-AA) to 'Scenario Inputs' ...")
    build_bi_columns(wb)

    print("Building 'Correlation Matrix' tab ...")
    correlation_ws = build_correlation_matrix_tab(wb, scenario_names=scenario_names)
    if correlation_ws is None:
        print("  Skipped — no scenarios found on 'Scenario Inputs' to build the grid against.")

    print("Applying Data Confidence dropdown to existing 'Scenario Inputs' tab ...")
    apply_confidence_dropdown_to_scenario_inputs(wb)

    print("Branding 'Instructions' tab as Aegis Exposure Engine (AEE) ...")
    brand_instructions_tab(wb)

    # Reorder sheets
    existing_order = [n for n in wb.sheetnames if n not in NEW_TAB_ORDER]
    core_first = [n for n in existing_order if n in ("Instructions", "FX Assumptions", "Scenario Inputs")]
    rest = [n for n in existing_order if n not in core_first]
    ordered_names = core_first + NEW_TAB_ORDER + rest
    wb._sheets = [wb[n] for n in ordered_names if n in wb.sheetnames]

    output_path = args.output or args.workbook
    wb.save(output_path)
    print(f"Done. Workbook structure saved to {output_path}")
    print("Aegis Exposure Engine (AEE) — scaffolding complete.")
    print(f"New tabs added: {', '.join(NEW_TAB_ORDER)}")


if __name__ == "__main__":
    main()