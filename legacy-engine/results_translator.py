#!/usr/bin/env python3
"""
results_translator.py — Aegis Exposure Engine (AEE)
--------------------------------
Reads the 'Results Summary' tab of a Cyber Loss Quantification Model
workbook (the output of cyber_loss_monte_carlo_finalv5.py) and writes a
one-page, plain-language narrative explaining what the numbers mean —
no jargon, no percentiles-without-context, written the way you'd
explain it out loud to a Board member who has never heard of a Monte
Carlo simulation.

This is meant to be run every time a new simulation completes, so the
story always matches the current numbers rather than going stale.

Usage:
    python3 results_translator.py "Cyber_Loss_Model.xlsx"
    python3 results_translator.py "Cyber_Loss_Model.xlsx" --output "Board_Summary.docx"

Requirements:
    pip install openpyxl python-docx
"""

import argparse
import sys

from openpyxl import load_workbook


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def read_results_summary(wb):
    """Read every section of the 'Results Summary' tab that might be
    present. Tolerant of absence — a workbook run without --what-if,
    --stress, or a populated Capital/Insurance tab will simply be
    missing those sections, and the reader returns None/empty for them
    rather than erroring. Returns a dict of everything found."""
    if "Results Summary" not in wb.sheetnames:
        raise SystemExit("ERROR: 'Results Summary' tab not found. Run the simulation "
                          "(cyber_loss_monte_carlo_finalv5.py) before using this translator.")

    ws = wb["Results Summary"]
    data = {
        "core": {},
        "net_loss": None,
        "capital": None,
        "scenarios": [],
        "root_cause": [],
        "n_trials": None,
        "seed": None,
    }

    # Subtitle row (row 2) usually reads like: "10,000 Monte Carlo trials, seed=42. ..."
    subtitle = ws["A2"].value or ""
    import re
    m = re.search(r"([\d,]+)\s*Monte Carlo trials", subtitle)
    if m:
        data["n_trials"] = int(m.group(1).replace(",", ""))
    m2 = re.search(r"seed=(\d+)", subtitle)
    if m2:
        data["seed"] = int(m2.group(1))

    # Core metrics block: scan rows for known labels in column B, value in column C.
    core_labels = {
        "Expected Annual Loss": "mean",
        "Median Annual Loss": "median",
        "P10": "p10",
        "P90": "p90",
        "P95 Value-at-Risk": "p95",
        "P99": "p99",
        "Minimum simulated": "minimum",
        "Maximum simulated": "maximum",
        "Standard deviation": "stdev",
    }
    row = 5
    while row < 20:
        label = ws.cell(row=row, column=2).value
        val = ws.cell(row=row, column=3).value
        if label:
            for key_fragment, short_key in core_labels.items():
                if key_fragment.lower() in str(label).lower():
                    if isinstance(val, (int, float)):
                        data["core"][short_key] = float(val)
                    break
        row += 1

    # Net Loss / Insurance section — scan for the section header, then read
    # the rows immediately following it.
    net_loss_row = _find_row_containing(ws, "Net Loss (Post-Insurance)")
    if net_loss_row:
        net = {}
        r = net_loss_row + 1
        while r < net_loss_row + 12:
            label = ws.cell(row=r, column=2).value
            val = ws.cell(row=r, column=3).value
            if label is None:
                break
            if isinstance(val, (int, float)):
                label_low = str(label).lower()
                if "gross" in label_low and "mean" in label_low:
                    net["gross_mean"] = float(val)
                elif "net loss" in label_low and "mean" in label_low:
                    net["net_mean"] = float(val)
                elif "p95 gross" in label_low:
                    net["gross_p95"] = float(val)
                elif "p95 net" in label_low:
                    net["net_p95"] = float(val)
                elif "recovery value" in label_low:
                    net["recovery_value"] = float(val)
                elif "premium" in label_low:
                    net["premium"] = float(val)
                elif "roi" in label_low:
                    net["roi"] = float(val)
            r += 1
        if net:
            data["net_loss"] = net

    # Capital Impact section
    capital_row = _find_row_containing(ws, "Capital Impact")
    if capital_row:
        cap = {}
        r = capital_row + 1
        while r < capital_row + 6:
            label = ws.cell(row=r, column=2).value
            val = ws.cell(row=r, column=3).value
            if label is None:
                break
            if isinstance(val, (int, float)):
                label_low = str(label).lower()
                # Order matters: "Probability of Exceeding Threshold" contains the
                # substring "threshold" too, so that check must come FIRST or it gets
                # silently misclassified as the threshold amount itself (a real bug
                # caught by testing against an actual --correlated run's output,
                # where it produced a nonsensical "205989369780.6x" in the narrative).
                if "probability" in label_low or "exceeding" in label_low:
                    cap["prob_exceedance"] = float(val)
                elif "tax rate" in label_low:
                    cap["tax_rate"] = float(val)
                elif "risk appetite" in label_low or ("threshold" in label_low and "probability" not in label_low):
                    cap["threshold"] = float(val)
            r += 1
        if cap:
            data["capital"] = cap

    # Per-scenario breakdown table
    scen_header_row = _find_row_containing(ws, "Per-Scenario Expected Annual Loss")
    if scen_header_row:
        r = scen_header_row + 2  # skip the header row itself
        while True:
            name = ws.cell(row=r, column=2).value
            val = ws.cell(row=r, column=3).value
            if name is None or str(name).strip().upper() == "TOTAL":
                break
            if isinstance(val, (int, float)):
                data["scenarios"].append((str(name), float(val)))
            r += 1

    # Root cause breakdown (optional — only present if the simulation script
    # tagged scenarios with root causes, which it does by default)
    root_row = _find_row_containing(ws, "Expected Annual Loss by Root Cause")
    if root_row:
        r = root_row + 2
        while True:
            name = ws.cell(row=r, column=2).value
            val = ws.cell(row=r, column=3).value
            if name is None:
                break
            if isinstance(val, (int, float)):
                data["root_cause"].append((str(name), float(val)))
            r += 1

    return data


def _find_row_containing(ws, text, max_row=200):
    """Scan column B for a cell whose value contains `text`, return its
    row number or None if not found."""
    for row in range(1, max_row):
        val = ws.cell(row=row, column=2).value
        if val and text.lower() in str(val).lower():
            return row
    return None


def read_capital_tab_fallback(wb):
    """If the Results Summary has no Capital Impact section (e.g. this
    run predates the Capital tab being filled in, or was run without
    the tab populated), fall back to reading the raw Capital tab
    directly so the narrative can still mention the risk appetite
    threshold. Returns None if the Capital tab is absent or incomplete."""
    if "Capital" not in wb.sheetnames:
        return None
    ws = wb["Capital"]
    risk_appetite_pct, capital_base, tax_rate = None, None, None
    for row in range(1, ws.max_row + 1):
        label = str(ws.cell(row=row, column=2).value or "").lower()
        val = ws.cell(row=row, column=3).value
        if val is None:
            continue
        if "risk appetite" in label:
            risk_appetite_pct = float(val)
        elif "capital base" in label:
            capital_base = float(val)
        elif "tax rate" in label:
            tax_rate = float(val)
    if risk_appetite_pct is None or capital_base is None:
        return None
    return dict(risk_appetite_pct=risk_appetite_pct, capital_base=capital_base,
                tax_rate=tax_rate or 0.0, threshold=risk_appetite_pct * capital_base)


# ----------------------------------------------------------------------
# Plain-language formatting helpers
# ----------------------------------------------------------------------
def fmt_naira(amount):
    """Format a Naira amount the way a person would say it out loud:
    billions get one decimal place and a 'billion' suffix, so
    ₦60,624,527,900 becomes '₦60.6 billion' rather than a wall of
    digits nobody can parse at a glance."""
    if amount is None:
        return "n/a"
    abs_amt = abs(amount)
    sign = "-" if amount < 0 else ""
    if abs_amt >= 1_000_000_000_000:
        return f"{sign}₦{abs_amt / 1_000_000_000_000:.1f} trillion"
    if abs_amt >= 1_000_000_000:
        return f"{sign}₦{abs_amt / 1_000_000_000:.1f} billion"
    if abs_amt >= 1_000_000:
        return f"{sign}₦{abs_amt / 1_000_000:.1f} million"
    return f"{sign}₦{abs_amt:,.0f}"


def fmt_pct(fraction):
    if fraction is None:
        return "n/a"
    return f"{fraction * 100:.0f}%"


def fmt_multiple(numerator, denominator):
    if not denominator:
        return "n/a"
    return f"{numerator / denominator:.1f}x"


# ----------------------------------------------------------------------
# Narrative generation
# ----------------------------------------------------------------------
def build_narrative(data, capital_fallback=None):
    """Turn the parsed Results Summary numbers into a set of
    plain-English narrative strings, organised into the sections the
    one-page translator will present. This is the actual 'translation'
    logic — every number that appears in the output document is
    computed here, in one place, so the story and the spreadsheet can
    never quietly drift apart."""
    core = data["core"]
    mean = core.get("mean")
    median = core.get("median")
    p95 = core.get("p95")
    p99 = core.get("p99")
    maximum = core.get("maximum")
    minimum = core.get("minimum")

    n = {}

    # --- Headline sentence ---
    n["headline"] = (
        f"Based on {data['n_trials']:,} simulated years" if data["n_trials"] else
        "Based on thousands of simulated years"
    ) + f", a typical bad year of cyber losses for this institution costs about {fmt_naira(mean)}."

    # --- What "typical" vs "bad" vs "very bad" means ---
    n["typical_vs_bad"] = (
        f"In half of the simulated years, total losses stayed below {fmt_naira(median)} — "
        f"that's the more common, 'normal' outcome. But because a small number of severe "
        f"incidents pull the average up, the {fmt_naira(mean)} figure is the number to plan "
        f"around, not the {fmt_naira(median)} figure."
    )

    # --- Tail risk framing ---
    if p95 and p99:
        n["tail_risk"] = (
            f"In the worst 1-in-20 years (P95), losses could reach {fmt_naira(p95)}. "
            f"In the worst 1-in-100 years (P99), losses could reach {fmt_naira(p99)}. "
            f"These are the numbers that matter most for insurance and capital planning — "
            f"they answer 'how bad could a genuinely bad year get,' not 'what should we "
            f"expect on average.'"
        )
    else:
        n["tail_risk"] = ""

    # --- Range framing ---
    if minimum and maximum:
        n["range"] = (
            f"Across every year simulated, outcomes ranged from as low as {fmt_naira(minimum)} "
            f"in a quiet year to as high as {fmt_naira(maximum)} in the worst simulated year."
        )
    else:
        n["range"] = ""

    # --- Biggest driver ---
    n["top_driver"] = ""
    if data["scenarios"]:
        total = sum(v for _, v in data["scenarios"])
        top_name, top_val = max(data["scenarios"], key=lambda x: x[1])
        share = top_val / total if total else 0
        n["top_driver"] = (
            f"The single biggest driver of expected loss is \u201c{top_name}\u201d, "
            f"responsible for {fmt_pct(share)} of the total expected annual loss "
            f"({fmt_naira(top_val)} on its own). "
        )
        if share >= 0.35:
            n["top_driver"] += (
                "That's a large enough share that this one scenario deserves priority "
                "attention in any control-investment decision — reducing it materially "
                "moves the entire institution's number."
            )
        else:
            n["top_driver"] += (
                "No single scenario dominates the picture — risk is reasonably spread "
                "across the scenario list."
            )

    # --- Root cause framing (optional) ---
    n["root_cause"] = ""
    if data["root_cause"]:
        total_rc = sum(v for _, v in data["root_cause"])
        top_cause, top_cause_val = max(data["root_cause"], key=lambda x: x[1])
        share = top_cause_val / total_rc if total_rc else 0
        n["root_cause"] = (
            f"Looked at by underlying weakness rather than by named scenario, "
            f"\u201c{top_cause}\u201d is the single largest category, accounting for "
            f"{fmt_pct(share)} of expected loss."
        )

    # --- Capital / risk appetite framing ---
    n["capital"] = ""
    n["capital_over_threshold"] = False
    cap = data["capital"] or capital_fallback
    if cap:
        threshold = cap.get("threshold")
        prob = cap.get("prob_exceedance")
        if threshold:
            if mean and mean > threshold:
                n["capital_over_threshold"] = True
                n["capital"] = (
                    f"The Board's stated risk appetite is to keep annual cyber losses under "
                    f"{fmt_naira(threshold)} ({fmt_pct(cap.get('risk_appetite_pct'))} of capital). "
                    f"The typical-bad-year figure of {fmt_naira(mean)} already exceeds that "
                    f"threshold by {fmt_multiple(mean, threshold)} — meaning the current risk "
                    f"level is above stated appetite even before accounting for a genuinely "
                    f"severe year."
                )
            else:
                n["capital"] = (
                    f"The Board's stated risk appetite is to keep annual cyber losses under "
                    f"{fmt_naira(threshold)}. The typical-bad-year figure of {fmt_naira(mean)} "
                    f"is within that threshold, though a severe (P95 or worse) year could still "
                    f"exceed it."
                )
            if prob is not None:
                n["capital"] += (
                    f" Across all simulated years, there is a {fmt_pct(prob)} chance in any "
                    f"given year that losses exceed the risk appetite threshold."
                )

    # --- Insurance framing ---
    n["insurance"] = ""
    if data["net_loss"]:
        net = data["net_loss"]
        gross = net.get("gross_mean") or mean
        net_mean = net.get("net_mean")
        recovery = net.get("recovery_value")
        if gross and net_mean:
            n["insurance"] = (
                f"Of the {fmt_naira(gross)} average annual exposure, the current insurance "
                f"policy would be expected to cover {fmt_naira(recovery or (gross - net_mean))}, "
                f"leaving the institution to actually absorb {fmt_naira(net_mean)} in a typical "
                f"bad year."
            )
            if "roi" in net:
                n["insurance"] += (
                    f" Measured against the annual premium, the policy is returning "
                    f"{fmt_pct(net['roi'])} in expected value — a useful figure for the next "
                    f"renewal conversation."
                )

    return n


# ----------------------------------------------------------------------
# Word document writer
# ----------------------------------------------------------------------
def write_one_pager(narrative, data, workbook_name, output_path):
    """Write the one-page plain-language translation as a .docx,
    matching the Aegis Exposure Engine (AEE) brand — navy/steel-blue/
    gold, Arial throughout. Designed to fit on a single printed page:
    short paragraphs, a headline number up top, no percentile jargon
    without an immediate plain-English gloss next to it."""
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    NAVY = RGBColor(0x1F, 0x38, 0x64)
    STEEL = RGBColor(0x18, 0x5F, 0xA5)
    GOLD = RGBColor(0xB8, 0x97, 0x2A)
    DARK_RED = RGBColor(0xC0, 0x00, 0x00)
    GREY = RGBColor(0x59, 0x59, 0x59)

    doc = Document()

    # Tight page margins so this genuinely fits on one page.
    section = doc.sections[0]
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)
    section.left_margin = Inches(0.6)
    section.right_margin = Inches(0.6)

    # Base font
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(10)

    def set_cell_shading(cell, hex_color):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), hex_color)
        cell._tc.get_or_add_tcPr().append(shd)

    def add_para(text, size=10, bold=False, italic=False, color=None, space_after=4, space_before=0):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.space_before = Pt(space_before)
        run = p.add_run(text)
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        if color:
            run.font.color.rgb = color
        return p

    # --- Header ---
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(0)
    title_run = title_p.add_run("Aegis Exposure Engine (AEE)")
    title_run.font.size = Pt(16)
    title_run.font.bold = True
    title_run.font.color.rgb = STEEL

    tagline_p = doc.add_paragraph()
    tagline_p.paragraph_format.space_after = Pt(10)
    tagline_run = tagline_p.add_run("Quantified Cyber Risk, Board-Ready")
    tagline_run.font.size = Pt(9)
    tagline_run.font.italic = True
    tagline_run.font.color.rgb = GOLD

    add_para("What This Report Means — Plain-Language Summary", size=13, bold=True, color=NAVY, space_after=2)
    trials_note = f"{data['n_trials']:,} simulated years" if data["n_trials"] else "thousands of simulated years"
    add_para(f"Based on {trials_note} of this institution's calibrated cyber risk scenarios.",
              size=9, italic=True, color=GREY, space_after=10)

    # --- Headline number box (table used as a shaded callout) ---
    core = data["core"]
    mean = core.get("mean")
    callout = doc.add_table(rows=1, cols=1)
    callout.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = callout.rows[0].cells[0]
    set_cell_shading(cell, "1F3864")
    cell.width = Inches(6.8)
    cp = cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_before = Pt(8)
    cp.paragraph_format.space_after = Pt(2)
    r1 = cp.add_run("In a typical bad year, this institution could lose")
    r1.font.size = Pt(10)
    r1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    cp2 = cell.add_paragraph()
    cp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp2.paragraph_format.space_after = Pt(8)
    r2 = cp2.add_run(fmt_naira(mean) + " to cyber incidents")
    r2.font.size = Pt(20)
    r2.font.bold = True
    r2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # --- Narrative sections ---
    add_para("What \u201ctypical\u201d actually means", size=11, bold=True, color=NAVY, space_before=6, space_after=2)
    add_para(narrative["typical_vs_bad"], space_after=6)

    if narrative["tail_risk"]:
        add_para("How bad could a genuinely bad year get?", size=11, bold=True, color=NAVY, space_after=2)
        add_para(narrative["tail_risk"], space_after=6)

    if narrative["top_driver"]:
        add_para("What's driving this number", size=11, bold=True, color=NAVY, space_after=2)
        add_para(narrative["top_driver"], space_after=6)

    if narrative["capital"]:
        add_para("Are we within our risk appetite?", size=11, bold=True, color=NAVY, space_after=2)
        add_para(narrative["capital"], space_after=6,
                 color=DARK_RED if narrative.get("capital_over_threshold") else None)

    if narrative["insurance"]:
        add_para("What insurance is actually covering", size=11, bold=True, color=NAVY, space_after=2)
        add_para(narrative["insurance"], space_after=6)

    # --- Quick reference table ---
    add_para("Quick Reference", size=11, bold=True, color=NAVY, space_before=4, space_after=3)
    ref_rows = [
        ("Typical bad year (average)", fmt_naira(core.get("mean")), "Plan budgets and controls around this number"),
        ("More common outcome (median)", fmt_naira(core.get("median")), "What actually happens more often than not"),
        ("Severe year (1-in-20)", fmt_naira(core.get("p95")), "Use for insurance limit and capital stress checks"),
        ("Extreme year (1-in-100)", fmt_naira(core.get("p99")), "The board's 'worst realistic case' figure"),
    ]
    table = doc.add_table(rows=1, cols=3)
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    for i, h in enumerate(["What it means", "Amount", "How to use it"]):
        hdr[i].text = h
        for p in hdr[i].paragraphs:
            for r in p.runs:
                r.font.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_shading(hdr[i], "1F3864")
    for label, amount, use in ref_rows:
        row_cells = table.add_row().cells
        row_cells[0].text = label
        row_cells[1].text = amount
        row_cells[2].text = use
        for c in row_cells:
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                for r in p.runs:
                    r.font.size = Pt(9)

    # --- Footer note ---
    foot = doc.add_paragraph()
    foot.paragraph_format.space_before = Pt(10)
    fr = foot.add_run(
        f"Generated by results_translator.py from {workbook_name}'s Results Summary tab. "
        f"Re-run after every new simulation so this summary always matches the current numbers."
    )
    fr.font.size = Pt(7.5)
    fr.font.italic = True
    fr.font.color.rgb = GREY

    doc.save(output_path)
    return output_path


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        description="Aegis Exposure Engine (AEE) — translate a Results Summary tab into a "
                     "one-page, plain-language narrative for Board / non-technical audiences."
    )
    ap.add_argument("workbook", help="Path to the workbook .xlsx file with a populated Results Summary tab")
    ap.add_argument("--output", default=None, help="Path to save the .docx summary (default: "
                                                     "<workbook name>_Plain_Language_Summary.docx)")
    args = ap.parse_args()

    print(f"Loading {args.workbook} ...")
    try:
        wb = load_workbook(args.workbook, data_only=True)
    except FileNotFoundError:
        print(f"ERROR: workbook not found at '{args.workbook}'.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: could not open workbook: {e}", file=sys.stderr)
        sys.exit(1)

    data = read_results_summary(wb)
    if not data["core"].get("mean"):
        print("ERROR: Could not find an 'Expected Annual Loss' figure in the Results Summary "
              "tab. Has the simulation been run yet?", file=sys.stderr)
        sys.exit(1)

    # The Results Summary's Capital Impact section (if present) never carries the
    # Risk Appetite % figure itself, only the already-computed ₦ threshold — so
    # always cross-reference the raw Capital tab for that percentage and merge it
    # in, rather than only using the Capital tab as an all-or-nothing fallback.
    capital_tab_data = read_capital_tab_fallback(wb)
    if data["capital"] and capital_tab_data:
        data["capital"].setdefault("risk_appetite_pct", capital_tab_data.get("risk_appetite_pct"))
    capital_fallback = capital_tab_data if not data["capital"] else None

    narrative = build_narrative(data, capital_fallback=capital_fallback)

    import os
    output_path = args.output or (os.path.splitext(args.workbook)[0] + "_Plain_Language_Summary.docx")
    write_one_pager(narrative, data, os.path.basename(args.workbook), output_path)

    print(f"Done. Plain-language summary written to {output_path}")


if __name__ == "__main__":
    main()
