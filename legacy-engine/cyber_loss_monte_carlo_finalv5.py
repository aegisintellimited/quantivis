#!/usr/bin/env python3
"""
cyber_loss_monte_carlo.py
--------------------------------
Cyber Loss Quantification — Monte Carlo simulation engine (v4.0).

NEW in v4.0:
- Scale Factors tab: adjusts all loss ranges based on institutional size
  (Users, Platforms, Servers, APIs, Third-Parties, Applications)
- Weighted scale multiplier computed automatically from the Scale Factors tab
- All Primary and Secondary Loss ranges are scaled accordingly
- Response Cost values updated from CyberDome DFIR commercial proposal (July 2026)
- Correlation / Cascade Rules / Defence Failures are now READ BY DEFAULT (no
  flag needed) — pass --no-correlated to force the old independent-scenario
  baseline. See the --correlated / --no-correlated help text for details.

Reads FAIR-calibrated scenario inputs, currency (FX) assumptions, and an
extended set of optional workbook tabs from an Excel workbook, runs a
Monte Carlo annual loss simulation in numpy, and writes results back
into the workbook.

Usage:
    python3 cyber_loss_monte_carlo.py "Model.xlsx" [--trials 10000] [--seed 42]
    python3 cyber_loss_monte_carlo.py "Model.xlsx" --validate-only
    python3 cyber_loss_monte_carlo.py "Model.xlsx" --sensitivity
    python3 cyber_loss_monte_carlo.py "Model.xlsx" --no-correlated
    python3 cyber_loss_monte_carlo.py "Model.xlsx" --stress
    python3 cyber_loss_monte_carlo.py "Model.xlsx" --what-if

Requirements:
    pip install openpyxl numpy matplotlib
"""

import argparse
import logging
import sys
from datetime import datetime, date

import numpy as np
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, LineChart, Reference

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except ImportError:
    HAS_MPL = False

# ----------------------------------------------------------------------
# Styling constants
# ----------------------------------------------------------------------
NAVY = "1F3864"
ACCENT = "2E75B6"
LIGHT = "D9E6F2"
GREY = "F2F2F2"
WHITE = "FFFFFF"
AMBER = "FFE699"
RED = "F8CBAD"
GREEN = "C6E0B4"
FONT = "Arial"
thin = Side(style="thin", color="BFBFBF")
border_all = Border(left=thin, right=thin, top=thin, bottom=thin)

NGN0 = '"₦"#,##0;("₦"#,##0);"-"'
PCT1 = '0.0%'
PCT2 = '0.00%'

# ----------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------
logger = logging.getLogger("cyber_mc")


def setup_logging(verbose=False):
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    fh = logging.FileHandler("run.log", mode="a", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.DEBUG if verbose else logging.INFO)
    ch.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(ch)
    logger.info("=" * 70)
    logger.info(f"Run started {datetime.now().isoformat(timespec='seconds')}")


def run_timestamp():
    """Return a single, timezone-aware timestamp string for this run,
    e.g. '2026-07-24 09:15:32 UTC+0100'. Every tab written by this run
    should call this once (via main()'s shared `ts` variable) and stamp
    it into that tab's subtitle line — tabs that are only rewritten
    conditionally (Sensitivity Analysis, Control ROI, Stress Test, each
    gated behind their own --flag) otherwise go stale silently: the
    numbers on those tabs stop matching Results Summary the moment a
    later run uses different flags, with nothing on the tab itself
    indicating it's from an older pass. Comparing each tab's stamped
    timestamp is the fix — if they don't match, that tab is stale.
    Uses the local system timezone with its UTC offset (not a fixed
    zone), so a run in Lagos reads WAT/UTC+1 and a run in Calgary reads
    MST/MDT correctly, without any manual configuration.
    """
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z%z")


# ----------------------------------------------------------------------
# Core sampling
# ----------------------------------------------------------------------
def pert_sample(rng, mn, ml, mx, size):
    mn = np.asarray(mn, dtype=float)
    ml = np.asarray(ml, dtype=float)
    mx = np.asarray(mx, dtype=float)
    span = mx - mn
    if np.isscalar(span):
        span = np.array(span)
    if float(span) <= 0:
        return np.full(size, float(mn))
    alpha = 1 + 4 * (ml - mn) / span
    beta = 1 + 4 * (mx - ml) / span
    alpha = max(alpha, 1e-3)
    beta = max(beta, 1e-3)
    draws = rng.beta(alpha, beta, size=size)
    return mn + draws * span


def nearest_valid_correlation_matrix(matrix, min_eigenvalue=1e-8):
    """Repair a symmetric matrix that isn't quite a valid (positive
    semi-definite) correlation matrix into the nearest one that is.

    Hand-entered pairwise correlations from a workshop can easily be
    mutually inconsistent for 3+ scenarios (e.g. A-B=0.9, A-C=0.9,
    B-C=-0.9 is not jointly achievable — no real dataset could produce
    all three), which makes the matrix mathematically invalid for the
    Cholesky decomposition a proper multivariate draw needs. Rather
    than crash or silently ignore the matrix, this clips any negative
    eigenvalues to a small positive floor and reconstructs — the
    standard "nearest correlation matrix" repair — then renormalises
    the diagonal back to exactly 1.0. The repaired matrix preserves the
    *relative* pattern of what was entered (which pairs are strongly
    vs. weakly linked) rather than discarding it.

    Returns (repaired_matrix, was_modified: bool).
    """
    eigenvalues, eigenvectors = np.linalg.eigh(matrix)
    was_modified = bool(np.any(eigenvalues < -1e-8))
    if not was_modified:
        return matrix, False
    clipped = np.clip(eigenvalues, min_eigenvalue, None)
    repaired = eigenvectors @ np.diag(clipped) @ eigenvectors.T
    d = np.sqrt(np.diag(repaired))
    repaired = repaired / np.outer(d, d)
    np.fill_diagonal(repaired, 1.0)
    return repaired, True


def draw_correlated_shocks(rng, correlation_matrix, n_trials, n_scen):
    """Draw per-scenario, per-trial 'shock multiplier' arrays that are
    genuinely pairwise-correlated according to `correlation_matrix`,
    using a Gaussian copula: draw correlated standard-normal variables
    via Cholesky decomposition, then map each scenario's normal draw
    to a multiplier in the same [0.2, 3.0] range and with the same
    interpretation the model has always used (1.0 = no effect; higher
    = a worse-than-typical year for that scenario; lower = better).

    This replaces an earlier implementation that collapsed the whole
    matrix to a single average correlation applied uniformly to every
    scenario — mathematically valid but blind to *which* pairs of
    scenarios move together. A matrix where Ransomware and Core
    Banking Outage are tightly linked (0.55) while Insider Fraud and
    DDoS are not (0.05) now actually produces that difference in the
    simulation, rather than both pairs experiencing the same blended
    average correlation.

    Falls back to `nearest_valid_correlation_matrix` if the matrix
    isn't positive semi-definite (see that function's docstring), and
    logs when it does so — this is the only case where the simulated
    correlation structure won't exactly match the numbers on the
    Correlation Matrix tab as entered.
    """
    repaired, was_modified = nearest_valid_correlation_matrix(correlation_matrix)
    if was_modified:
        logger.warning(
            "Correlation Matrix contains mutually inconsistent pairwise values "
            "(mathematically impossible for 3+ scenarios at once — e.g. two strong "
            "positive links and one strong negative link between the same three "
            "scenarios cannot all be simultaneously true). Repaired to the nearest "
            "valid correlation matrix, preserving the overall pattern of strong vs. "
            "weak links. Review the Correlation Matrix tab if the exact entered "
            "values matter for reporting."
        )

    L = np.linalg.cholesky(repaired)
    independent_normals = rng.standard_normal((n_trials, n_scen))
    correlated_normals = independent_normals @ L.T

    # Map each scenario's correlated standard-normal draw to the same
    # [0.2, 3.0] multiplier range and 1.0-centred interpretation the
    # model has always used, so this is a drop-in replacement for the
    # old uniform-average shock — only the correlation STRUCTURE changes.
    shock_multipliers = np.clip(1.0 + 0.25 * correlated_normals, 0.2, 3.0)
    return shock_multipliers


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------
def validate_scenarios(scenarios):
    errors = []
    warnings_out = []
    for s in scenarios:
        name = s["name"]

        def check_order(mn, ml, mx, label):
            if mn is None or ml is None or mx is None:
                errors.append(f"[{name}] {label}: Min/ML/Max must all be populated.")
                return
            if not (mn <= ml <= mx):
                errors.append(f"[{name}] {label}: violates Min <= ML <= Max (got Min={mn}, ML={ml}, Max={mx}).")

        check_order(s["tmin"], s["tml"], s["tmax"], "Threat Event Frequency")
        check_order(s["pmin"], s["pml"], s["pmax"], "Primary Loss Magnitude")
        check_order(s["smin"], s["sml"], s["smax"], "Secondary Loss Magnitude")

        if s["vuln"] is None or not (0.0 <= float(s["vuln"]) <= 1.0):
            errors.append(f"[{name}] Vulnerability must be between 0 and 1 (got {s['vuln']}).")
        if s["sprob"] is None or not (0.0 <= float(s["sprob"]) <= 1.0):
            errors.append(f"[{name}] Secondary Loss Probability must be between 0 and 1 (got {s['sprob']}).")
        if s.get("fxshare") is not None and not (0.0 <= float(s["fxshare"]) <= 1.0):
            errors.append(f"[{name}] FX-Exposed Share must be between 0 and 1 (got {s['fxshare']}).")

        confidence = str(s.get("confidence") or "").strip().lower()
        if confidence == "low" and s["pmax"] and s["pmin"] is not None:
            try:
                span_ratio = (float(s["pmax"]) - float(s["pmin"])) / max(float(s["pml"]), 1e-9)
                if span_ratio < 1.0:
                    warnings_out.append(f"[{name}] Data Confidence = Low but Primary Loss range is narrow.")
            except:
                pass

    for w in warnings_out:
        logger.warning(w)
    if errors:
        for e in errors:
            logger.error(e)
        raise SystemExit(f"VALIDATION FAILED - {len(errors)} error(s). Aborting.")
    logger.info(f"Validation passed for {len(scenarios)} scenarios ({len(warnings_out)} warnings).")
    return warnings_out


# ----------------------------------------------------------------------
# NEW: Scale Factors reader
# ----------------------------------------------------------------------
def read_scale_factors(wb):
    if "Scale Factors" not in wb.sheetnames:
        logger.info("No 'Scale Factors' tab found – using default multiplier of 1.0x.")
        return 1.0

    ws = wb["Scale Factors"]
    multiplier_map = {"Low": 1.0, "Medium": 1.5, "High": 2.5, "Very High": 4.0}

    total_weight = 0.0
    weighted_sum = 0.0
    factor_count = 0

    row = 5
    while ws.cell(row=row, column=2).value not in (None, ""):
        rating = ws.cell(row=row, column=4).value
        weight = ws.cell(row=row, column=6).value

        if rating and weight is not None:
            rating_str = str(rating).strip()
            multiplier = multiplier_map.get(rating_str, 1.0)

            # If rating is numeric (0-1), treat as direct multiplier
            if isinstance(rating, (int, float)) and 0.0 <= rating <= 1.0:
                multiplier = float(rating)

            weighted_sum += multiplier * float(weight)
            total_weight += float(weight)
            factor_count += 1
            logger.debug(f"Scale Factor '{ws.cell(row=row, column=2).value}': "
                         f"rating={rating_str}, multiplier={multiplier:.2f}x, weight={float(weight):.1%}")

        row += 1

    if total_weight == 0:
        logger.warning("Scale Factors tab weights sum to zero – using default 1.0x.")
        return 1.0

    scale_multiplier = weighted_sum / total_weight
    logger.info(f"Computed Scale Multiplier: {scale_multiplier:.2f}x (based on {factor_count} factors)")
    return scale_multiplier


# ----------------------------------------------------------------------
# Workbook readers
# ----------------------------------------------------------------------
ROOT_CAUSE_KEYWORDS = [
    ("phishing", "Phishing"), ("bec", "Phishing"), ("ransomware", "Ransomware"),
    ("malware", "Ransomware"), ("vendor", "Third-Party / Vendor"),
    ("third-party", "Third-Party / Vendor"), ("api", "Third-Party / Vendor"),
    ("open banking", "Third-Party / Vendor"), ("insider", "Insider"),
    ("fraud", "Insider"), ("ddos", "Availability / DDoS"), ("outage", "Availability / DDoS"),
    ("owasp", "Unpatched / Vulnerable Software"), ("vulnerab", "Unpatched / Vulnerable Software"),
    ("breach", "Data Breach"),
]


def infer_root_cause(scenario_name):
    lname = scenario_name.lower()
    for kw, cause in ROOT_CAUSE_KEYWORDS:
        if kw in lname:
            return cause
    return "Other / Unclassified"


def read_scenarios(ws):
    scenarios = []
    row = 6
    has_root_cause_col = ws.cell(row=4, column=18).value not in (None, "")
    while ws.cell(row=row, column=2).value not in (None, ""):
        name = ws.cell(row=row, column=2).value
        tmin, tml, tmax = (ws.cell(row=row, column=c).value for c in (3, 4, 5))
        vuln = ws.cell(row=row, column=6).value
        pmin, pml, pmax = (ws.cell(row=row, column=c).value for c in (8, 9, 10))
        fxshare = ws.cell(row=row, column=11).value
        sprob = ws.cell(row=row, column=12).value
        smin, sml, smax = (ws.cell(row=row, column=c).value for c in (13, 14, 15))
        confidence = ws.cell(row=row, column=16).value
        lef = float(tml) * float(vuln)

        root_cause = None
        if has_root_cause_col:
            root_cause = ws.cell(row=row, column=18).value
        if not root_cause:
            root_cause = infer_root_cause(name)

        scenarios.append(dict(
            name=name, tmin=tmin, tml=tml, tmax=tmax, vuln=vuln, lef=lef,
            pmin=pmin, pml=pml, pmax=pmax, fxshare=fxshare,
            sprob=sprob, smin=smin, sml=sml, smax=smax, confidence=confidence,
            root_cause=root_cause, row=row,
        ))
        row += 1
    return scenarios


def read_fx(ws):
    fx_min = ws.cell(row=5, column=3).value
    fx_ml = ws.cell(row=5, column=4).value
    fx_max = ws.cell(row=5, column=5).value
    base_fx = ws.cell(row=7, column=3).value

    reg_multiplier = 1.0
    for row in range(1, ws.max_row + 1):
        label = ws.cell(row=row, column=2).value
        if label and "regulatory" in str(label).lower() and "climate" in str(label).lower():
            val = ws.cell(row=row, column=3).value
            if val is not None:
                try:
                    reg_multiplier = float(val)
                    reg_multiplier = min(max(reg_multiplier, 0.5), 2.0)
                except:
                    pass
            break

    return fx_min, fx_ml, fx_max, base_fx, reg_multiplier


def read_correlation_matrix(wb, scenario_names):
    if "Correlation Matrix" not in wb.sheetnames:
        logger.info("No 'Correlation Matrix' tab – scenarios treated as independent.")
        return None

    ws = wb["Correlation Matrix"]
    n = len(scenario_names)
    matrix = np.eye(n)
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
        logger.warning("Correlation Matrix headers do not match Scenario Inputs – ignoring.")
        return None

    for i, r in header_col.items():
        for j, c in header_row.items():
            v = ws.cell(row=r, column=c).value
            if v is not None:
                try:
                    matrix[i, j] = float(v)
                except:
                    pass

    logger.info(f"Loaded {n}x{n} correlation matrix.")
    return matrix


def read_cascade_rules(wb, scenario_names):
    if "Cascade Rules" not in wb.sheetnames:
        logger.info("No 'Cascade Rules' tab – no cascade effects.")
        return []

    ws = wb["Cascade Rules"]
    rules = []
    row = 5
    while ws.cell(row=row, column=2).value not in (None, ""):
        trigger = ws.cell(row=row, column=2).value
        affected = ws.cell(row=row, column=3).value
        uplift = ws.cell(row=row, column=4).value
        if trigger in scenario_names and affected in scenario_names and uplift is not None:
            rules.append(dict(trigger=trigger, affected=affected, uplift=float(uplift)))
        row += 1

    logger.info(f"Loaded {len(rules)} cascade rules.")
    return rules


def read_defence_failures(wb, scenario_names):
    if "Defence Failures" not in wb.sheetnames:
        logger.info("No 'Defence Failures' tab – no defence failure effects.")
        return []

    ws = wb["Defence Failures"]
    failures = []
    row = 5
    while ws.cell(row=row, column=2).value not in (None, ""):
        failure_name = ws.cell(row=row, column=2).value
        affected = ws.cell(row=row, column=3).value
        base_prob = ws.cell(row=row, column=4).value
        uplift = ws.cell(row=row, column=5).value
        if (affected == "ALL" or affected in scenario_names) and base_prob is not None and uplift is not None:
            failures.append(dict(
                name=failure_name,
                affected=affected,
                base_prob=float(base_prob),
                uplift=float(uplift)
            ))
        row += 1

    logger.info(f"Loaded {len(failures)} defence failures.")
    return failures


def read_insurance(wb):
    if "Insurance" not in wb.sheetnames:
        logger.info("No 'Insurance' tab – Net Loss not calculated.")
        return None, None, 0.0, None

    ws = wb["Insurance"]
    deductible, limit, coinsurance_pct, premium = None, None, 0.0, None
    for row in range(1, ws.max_row + 1):
        label = str(ws.cell(row=row, column=2).value or "").lower()
        val = ws.cell(row=row, column=3).value
        if val is None:
            continue
        if "deductible" in label:
            deductible = float(val)
        elif "limit" in label:
            limit = float(val)
        elif "co-insurance" in label or "coinsurance" in label or "retention" in label:
            coinsurance_pct = float(val)
            coinsurance_pct = min(max(coinsurance_pct, 0.0), 1.0)
        elif "premium" in label:
            premium = float(val)

    if deductible is None or limit is None:
        logger.warning("Insurance tab missing Deductible or Limit – Net Loss not calculated.")
        return None, None, 0.0, premium

    logger.info(f"Insurance: Deductible={deductible:,.0f}, Limit={limit:,.0f}, "
                f"Co-insurance={coinsurance_pct:.1%}, Premium={premium if premium is not None else 'N/A'}")
    return deductible, limit, coinsurance_pct, premium


def apply_insurance(gross_loss, deductible, limit, coinsurance_pct=0.0):
    gross_loss = np.asarray(gross_loss, dtype=float)
    if deductible is None or limit is None:
        return gross_loss.copy()
    recoverable = np.minimum(np.maximum(gross_loss - deductible, 0.0), limit)
    insurer_payout = recoverable * (1 - coinsurance_pct)
    return gross_loss - insurer_payout


def read_capital_params(wb):
    defaults = dict(risk_appetite_pct=None, capital_base=None, tax_rate=0.0, discount_rate=0.0)
    if "Capital" not in wb.sheetnames:
        logger.info("No 'Capital' tab – capital impact & discounting skipped.")
        return defaults

    ws = wb["Capital"]
    out = dict(defaults)
    for row in range(1, ws.max_row + 1):
        label = str(ws.cell(row=row, column=2).value or "").lower()
        val = ws.cell(row=row, column=3).value
        if val is None:
            continue
        if "risk appetite" in label:
            out["risk_appetite_pct"] = float(val)
        elif "capital base" in label:
            out["capital_base"] = float(val)
        elif "tax rate" in label:
            out["tax_rate"] = float(val)
        elif "discount rate" in label:
            out["discount_rate"] = float(val)

    logger.info(f"Capital params: {out}")
    return out


def read_incident_history(wb):
    if "Incident History" not in wb.sheetnames:
        logger.info("No 'Incident History' – backtesting skipped.")
        return []

    ws = wb["Incident History"]
    history = []
    row = 2
    while ws.cell(row=row, column=1).value not in (None, ""):
        year = ws.cell(row=row, column=1).value
        loss = ws.cell(row=row, column=2).value
        if loss is not None:
            history.append((year, float(loss)))
        row += 1

    logger.info(f"Loaded {len(history)} incident history years.")
    return history


def read_near_misses(wb):
    if "Near Miss" not in wb.sheetnames:
        logger.info("No 'Near Miss' – near-miss adjustment skipped.")
        return {}

    ws = wb["Near Miss"]
    cutoff = date.today().replace(year=date.today().year - 1)
    counts = {}
    row = 2
    while ws.cell(row=row, column=1).value not in (None, ""):
        scenario = ws.cell(row=row, column=1).value
        raw_date = ws.cell(row=row, column=2).value
        event_date = None
        if isinstance(raw_date, datetime):
            event_date = raw_date.date()
        elif isinstance(raw_date, date):
            event_date = raw_date
        if event_date is None or event_date >= cutoff:
            counts[scenario] = counts.get(scenario, 0) + 1
        row += 1

    logger.info(f"Loaded near-miss counts for {len(counts)} scenarios.")
    return counts


def apply_near_miss_adjustment(scenarios, near_miss_counts, threshold=3, uplift=0.10):
    if not near_miss_counts:
        return scenarios, []

    adjusted = []
    changes = []
    for s in scenarios:
        s2 = dict(s)
        count = near_miss_counts.get(s["name"], 0)
        if count >= threshold:
            old_vuln = float(s["vuln"])
            new_vuln = min(old_vuln * (1 + uplift), 1.0)
            s2["vuln"] = new_vuln
            s2["lef"] = float(s["tml"]) * new_vuln
            changes.append((s["name"], count, old_vuln, new_vuln))
        adjusted.append(s2)

    for name, count, old_v, new_v in changes:
        logger.info(f"Near-miss adjustment: '{name}' -> Vulnerability {old_v:.2%} -> {new_v:.2%}.")
    return adjusted, changes


def read_controls(wb):
    if "Controls" not in wb.sheetnames:
        logger.info("No 'Controls' – Control ROI skipped.")
        return []

    ws = wb["Controls"]
    controls = []
    row = 2
    while ws.cell(row=row, column=1).value not in (None, ""):
        controls.append(dict(
            name=ws.cell(row=row, column=1).value,
            applies_to=ws.cell(row=row, column=2).value or "ALL",
            cost=float(ws.cell(row=row, column=3).value or 0.0),
            current_eff=float(ws.cell(row=row, column=4).value or 0.0),
            target_eff=float(ws.cell(row=row, column=5).value or 0.0),
        ))
        row += 1

    logger.info(f"Loaded {len(controls)} controls.")
    return controls


def read_business_interruption(ws_scenarios):
    bi = {}
    row = 6
    while ws_scenarios.cell(row=row, column=2).value not in (None, ""):
        has_expanded = ws_scenarios.cell(row=4, column=19).value is not None

        if has_expanded:
            resp_min = ws_scenarios.cell(row=row, column=19).value
            resp_ml = ws_scenarios.cell(row=row, column=20).value
            resp_max = ws_scenarios.cell(row=row, column=21).value
            daily_min = ws_scenarios.cell(row=row, column=22).value
            daily_ml = ws_scenarios.cell(row=row, column=23).value
            daily_max = ws_scenarios.cell(row=row, column=24).value
            days_min = ws_scenarios.cell(row=row, column=25).value
            days_ml = ws_scenarios.cell(row=row, column=26).value
            days_max = ws_scenarios.cell(row=row, column=27).value

            if any(v is not None for v in [resp_min, resp_ml, resp_max, daily_min, daily_ml,
                                            daily_max, days_min, days_ml, days_max]):
                bi[row] = dict(
                    resp_min=float(resp_min) if resp_min is not None else None,
                    resp_ml=float(resp_ml) if resp_ml is not None else None,
                    resp_max=float(resp_max) if resp_max is not None else None,
                    daily_min=float(daily_min) if daily_min is not None else None,
                    daily_ml=float(daily_ml) if daily_ml is not None else None,
                    daily_max=float(daily_max) if daily_max is not None else None,
                    days_min=float(days_min) if days_min is not None else None,
                    days_ml=float(days_ml) if days_ml is not None else None,
                    days_max=float(days_max) if days_max is not None else None,
                    _expanded=True,
                )
        else:
            response_cost = ws_scenarios.cell(row=row, column=19).value
            daily_bi_rate = ws_scenarios.cell(row=row, column=20).value
            recovery_days = ws_scenarios.cell(row=row, column=21).value
            if any(v is not None for v in [response_cost, daily_bi_rate, recovery_days]):
                bi[row] = dict(
                    resp_ml=float(response_cost) if response_cost is not None else 0.0,
                    daily_ml=float(daily_bi_rate) if daily_bi_rate is not None else 0.0,
                    days_ml=float(recovery_days) if recovery_days is not None else 0.0,
                    _expanded=False,
                )
        row += 1

    if bi:
        logger.info(f"Loaded Business Interruption data for {len(bi)} scenarios.")
    else:
        logger.info("No Business Interruption data found.")
    return bi


# ----------------------------------------------------------------------
# Core simulation engine
# ----------------------------------------------------------------------
def run_simulation(scenarios, fx_min, fx_ml, fx_max, base_fx, n_trials, seed,
                    reg_multiplier=1.0, correlation_matrix=None, cascade_rules=None,
                    bi_params=None, stress_multiplier=1.0, defence_failures=None,
                    rng=None):
    if rng is None:
        rng = np.random.default_rng(seed)
    cascade_rules = cascade_rules or []
    defence_failures = defence_failures or []
    bi_params = bi_params or {}

    fx_draws = pert_sample(rng, fx_min, fx_ml, fx_max, n_trials)
    fx_base_multiplier = fx_draws / base_fx

    n_scen = len(scenarios)

    shock_multipliers = np.ones((n_trials, n_scen))
    if correlation_matrix is not None and n_scen > 1:
        shock_multipliers = draw_correlated_shocks(rng, correlation_matrix, n_trials, n_scen)

    events_by_scenario = np.zeros((n_trials, n_scen), dtype=int)
    for i, s in enumerate(scenarios):
        lam = max(s["lef"], 0.0) * stress_multiplier * shock_multipliers[:, i]
        events_by_scenario[:, i] = rng.poisson(lam=np.maximum(lam, 0.0))

    if cascade_rules:
        name_to_idx = {s["name"]: i for i, s in enumerate(scenarios)}
        for rule in cascade_rules:
            trig_idx = name_to_idx.get(rule["trigger"])
            aff_idx = name_to_idx.get(rule["affected"])
            if trig_idx is None or aff_idx is None:
                continue
            triggered = events_by_scenario[:, trig_idx] > 0
            if not np.any(triggered):
                continue
            base_lam = max(scenarios[aff_idx]["lef"], 0.0) * stress_multiplier
            extra_lam = base_lam * rule["uplift"]
            extra_events = rng.poisson(lam=max(extra_lam, 0.0), size=n_trials)
            events_by_scenario[:, aff_idx] += np.where(triggered, extra_events, 0)

    failure_effects = {}
    if defence_failures:
        for failure in defence_failures:
            prob = failure["base_prob"]
            occurs = rng.random(n_trials) < prob
            affected = failure["affected"]
            uplift = failure["uplift"]
            if affected == "ALL":
                # Matches Control.applies_to's "ALL" convention: a systemic
                # defence failure (e.g. SOC Alert Fatigue) affects every
                # scenario, not just one named row. The same occurs draw is
                # applied uniformly, since this is one failure event per
                # trial, not an independent coin-flip per scenario.
                for idx in range(len(scenarios)):
                    if idx not in failure_effects:
                        failure_effects[idx] = np.zeros(n_trials)
                    failure_effects[idx] += np.where(occurs, uplift, 0.0)
            else:
                for idx, s in enumerate(scenarios):
                    if s["name"] == affected:
                        if idx not in failure_effects:
                            failure_effects[idx] = np.zeros(n_trials)
                        failure_effects[idx] += np.where(occurs, uplift, 0.0)
                        break

    per_scenario_losses = {}
    per_scenario_secondary = {}
    for i, s in enumerate(scenarios):
        events = events_by_scenario[:, i]
        max_events = int(events.max()) if n_trials > 0 else 0
        scenario_loss = np.zeros(n_trials)
        secondary_only = np.zeros(n_trials)

        vuln_uplift = failure_effects.get(i, np.zeros(n_trials))

        if max_events > 0:
            primary_draws = pert_sample(rng, s["pmin"], s["pml"], s["pmax"],
                                         (n_trials, max_events)) * stress_multiplier

            if np.any(vuln_uplift > 0):
                uplift_factor = 1.0 + vuln_uplift[:, np.newaxis]
                primary_draws = primary_draws * uplift_factor

            bi = bi_params.get(s["row"])
            if bi:
                expanded = bi.get("_expanded", False)
                if expanded:
                    resp_sample = pert_sample(
                        rng, bi.get("resp_min", 0), bi.get("resp_ml", 0), bi.get("resp_max", 0),
                        (n_trials, max_events)
                    )
                    daily_sample = pert_sample(
                        rng, bi.get("daily_min", 0), bi.get("daily_ml", 0), bi.get("daily_max", 0),
                        (n_trials, max_events)
                    )
                    days_sample = pert_sample(
                        rng, bi.get("days_min", 0), bi.get("days_ml", 0), bi.get("days_max", 0),
                        (n_trials, max_events)
                    )
                    total_primary_component = resp_sample + daily_sample * days_sample + primary_draws
                else:
                    resp = bi.get("resp_ml", 0.0)
                    daily = bi.get("daily_ml", 0.0)
                    days = bi.get("days_ml", 0.0)
                    total_primary_component = resp + daily * days + primary_draws
            else:
                total_primary_component = primary_draws

            p50_primary = float(np.median(total_primary_component)) if total_primary_component.size else 1.0
            p50_primary = max(p50_primary, 1e-9)
            severity_scalar = np.clip(total_primary_component / p50_primary, 0.0, 3.0)
            base_fxshare = float(s["fxshare"])
            adjusted_fxshare = np.minimum(base_fxshare * (1 + (severity_scalar - 1) * 0.5), 0.95)
            adjusted_fxshare = np.maximum(adjusted_fxshare, 0.0)

            fx_exposed = total_primary_component * adjusted_fxshare
            fx_non_exposed = total_primary_component * (1 - adjusted_fxshare)
            adjusted_primary = fx_non_exposed + fx_exposed * fx_base_multiplier[:, None]

            event_mask = np.arange(max_events)[None, :] < events[:, None]
            primary_total = np.where(event_mask, adjusted_primary, 0.0).sum(axis=1)

            secondary_trigger = rng.random((n_trials, max_events)) < s["sprob"]
            secondary_draws = pert_sample(rng, s["smin"], s["sml"], s["smax"],
                                           (n_trials, max_events)) * stress_multiplier * reg_multiplier
            secondary_total = np.where(event_mask & secondary_trigger, secondary_draws, 0.0).sum(axis=1)

            # Apply the correlated shock as a SEVERITY multiplier too, not just
            # an event-FREQUENCY effect (which is all it did previously). At the
            # LEF magnitudes typical of this model (mostly well under 1 expected
            # event/year), the large majority of trials produce zero events for
            # any given scenario; with so many trials landing on exactly zero,
            # there's very little variance left for a frequency-only correlation
            # to express itself in — verified empirically: scenarios correlated
            # at 0.55 in the input matrix showed ~0.00 correlation in simulated
            # annual losses under the frequency-only version. A systemic bad
            # year plausibly means both "more incidents" AND "the incidents that
            # do happen are worse" — the severity channel captures the second
            # half of that, and dominates at these event rates. Dampened to
            # half-strength (rather than the full [0.2, 3.0] shock) since it's
            # layered on top of the frequency effect already present in
            # `events`, not a replacement for it. Applied to primary and
            # secondary totals SEPARATELY, before combining, so
            # per_scenario_secondary (used for discounting) stays internally
            # consistent with total_loss rather than silently disagreeing in scale.
            if correlation_matrix is not None and n_scen > 1:
                severity_shock = np.clip(1.0 + 0.5 * (shock_multipliers[:, i] - 1.0), 0.1, 2.5)
                primary_total = primary_total * severity_shock
                secondary_total = secondary_total * severity_shock

            scenario_loss = primary_total + secondary_total
            secondary_only = secondary_total

        per_scenario_losses[s["name"]] = scenario_loss
        per_scenario_secondary[s["name"]] = secondary_only

    total_loss = np.sum(list(per_scenario_losses.values()), axis=0) if per_scenario_losses else np.zeros(n_trials)

    return dict(
        per_scenario_losses=per_scenario_losses,
        per_scenario_secondary=per_scenario_secondary,
        total_loss=total_loss,
        fx_draws=fx_draws,
        events_by_scenario=events_by_scenario,
    )


# ----------------------------------------------------------------------
# Sensitivity, Convergence, Backtest, Control ROI, Discounting, Capital
# ----------------------------------------------------------------------
SENSITIVITY_PARAMS = [
    ("tml", "Threat Event Frequency", "tmin", "tmax"),
    ("vuln", "Vulnerability", None, None),
    ("pml", "Primary Loss Magnitude", "pmin", "pmax"),
    ("sml", "Secondary Loss Magnitude", "smin", "smax"),
    ("sprob", "Secondary Loss Probability", None, None),
]


def run_sensitivity_analysis(scenarios, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=1.0):
    logger.info("Running OAT sensitivity analysis...")

    def ml_only_scenarios():
        return [dict(s) for s in scenarios]

    baseline = run_simulation(ml_only_scenarios(), fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
    baseline_stats = dict(
        mean=float(np.mean(baseline["total_loss"])),
        p95=float(np.percentile(baseline["total_loss"], 95)),
        p99=float(np.percentile(baseline["total_loss"], 99)),
    )

    results = []
    for s_idx, s in enumerate(scenarios):
        for key, label, min_key, max_key in SENSITIVITY_PARAMS:
            if key in ("vuln", "sprob"):
                low_val, high_val = 0.0, 1.0
            else:
                low_val, high_val = s.get(min_key), s.get(max_key)
            if low_val is None or high_val is None:
                continue

            def build(val):
                variant = ml_only_scenarios()
                variant[s_idx][key] = val
                if key == "tml":
                    variant[s_idx]["lef"] = float(val) * float(variant[s_idx]["vuln"])
                elif key == "vuln":
                    variant[s_idx]["lef"] = float(variant[s_idx]["tml"]) * float(val)
                return variant

            low_run = run_simulation(build(low_val), fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
            high_run = run_simulation(build(high_val), fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)

            mean_low = float(np.mean(low_run["total_loss"]))
            mean_high = float(np.mean(high_run["total_loss"]))
            p95_low = float(np.percentile(low_run["total_loss"], 95))
            p95_high = float(np.percentile(high_run["total_loss"], 95))
            p99_low = float(np.percentile(low_run["total_loss"], 99))
            p99_high = float(np.percentile(high_run["total_loss"], 99))

            results.append(dict(
                scenario=s["name"], parameter=label,
                mean_low=mean_low, mean_high=mean_high,
                p95_low=p95_low, p95_high=p95_high,
                p99_low=p99_low, p99_high=p99_high,
                mean_swing=abs(mean_high - mean_low),
            ))

    results.sort(key=lambda r: r["mean_swing"], reverse=True)
    logger.info(f"Sensitivity analysis complete: {len(results)} sweeps.")
    return baseline_stats, results


def plot_tornado_chart(results, baseline_mean, out_path="tornado_chart.png", top_n=15):
    if not HAS_MPL:
        logger.warning("matplotlib not available – skipping tornado chart.")
        return None
    if not results:
        return None

    top = results[:top_n]
    labels = [f"{r['scenario'][:28]} — {r['parameter']}" for r in top][::-1]
    lows = [r["mean_low"] - baseline_mean for r in top][::-1]
    highs = [r["mean_high"] - baseline_mean for r in top][::-1]

    fig, ax = plt.subplots(figsize=(10, max(4, 0.35 * len(top))))
    y_pos = np.arange(len(top))
    for y, lo, hi in zip(y_pos, lows, highs):
        left = min(lo, hi)
        width = abs(hi - lo)
        ax.barh(y, width, left=left, color="#2E75B6", edgecolor="none")
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("Change in Mean Annual Loss vs. baseline")
    ax.set_title("Sensitivity — Tornado Chart")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    logger.info(f"Tornado chart written to {out_path}")
    return out_path


def run_convergence_check(scenarios, fx_min, fx_ml, fx_max, base_fx, seed, reg_multiplier=1.0, batch_sizes=(1000, 2000, 5000, 10000)):
    logger.info(f"Running convergence check across batch sizes {batch_sizes}...")
    records = []
    for n in batch_sizes:
        run = run_simulation(scenarios, fx_min, fx_ml, fx_max, base_fx, n, seed, reg_multiplier=reg_multiplier)
        tl = run["total_loss"]
        records.append(dict(trials=n, mean=float(np.mean(tl)), p95=float(np.percentile(tl, 95)), p99=float(np.percentile(tl, 99))))
        logger.info(f"  n={n:>6,}: mean={records[-1]['mean']:,.0f}  P95={records[-1]['p95']:,.0f}  P99={records[-1]['p99']:,.0f}")

    five_k = next((r for r in records if r["trials"] == 5000), None)
    ten_k = next((r for r in records if r["trials"] == 10000), None)
    if five_k and ten_k and five_k["p95"] > 0:
        variance_pct = abs(ten_k["p95"] - five_k["p95"]) / five_k["p95"]
        if variance_pct > 0.10:
            logger.warning(f"CONVERGENCE WARNING: P95 varies by {variance_pct:.1%} between 5k and 10k (>10%).")
        else:
            logger.info(f"Convergence OK: P95 variance between 5k and 10k is {variance_pct:.1%} (within 10%).")
    return records


def run_backtest(total_loss, incident_history):
    if not incident_history:
        return None

    p5 = float(np.percentile(total_loss, 5))
    p95 = float(np.percentile(total_loss, 95))
    rows = []
    inside_count = 0
    for year, actual in incident_history:
        rank = float((total_loss < actual).mean()) * 100.0
        inside_ci = p5 <= actual <= p95
        if inside_ci:
            inside_count += 1
        rows.append(dict(year=year, actual=actual, percentile_rank=rank, inside_90_ci=inside_ci, ci_low=p5, ci_high=p95))

    calibration_accuracy = inside_count / len(incident_history)
    logger.info(f"Backtest: {inside_count}/{len(incident_history)} inside 90% CI (Accuracy = {calibration_accuracy:.1%}).")
    for r in rows:
        if not r["inside_90_ci"]:
            logger.warning(f"Backtest flag: {r['year']} actual {r['actual']:,.0f} outside CI, rank {r['percentile_rank']:.1f}.")
    return dict(rows=rows, calibration_accuracy=calibration_accuracy)


def run_control_roi(scenarios, controls, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=1.0):
    """Baseline-vs-controlled Control ROI, accounting for a control's
    Current Effectiveness — how much of its benefit is already
    reflected in the calibrated Scenario Inputs Vulnerability — versus
    its Target Effectiveness once fully deployed/matured.

    Scenario Inputs' Vulnerability is explicitly defined (Methodology
    Section 6) as "given your CURRENT controls, how likely is an
    attempt to succeed" — i.e. today's real control environment is
    already priced into that number. A control with Current
    Effectiveness > 0 (e.g. Immutable Backups already partially in
    place) is therefore ALREADY reducing the Baseline Vulnerability;
    naively re-applying its full Target Effectiveness on top would
    double-count that existing benefit and overstate the incremental
    ROI of finishing the rollout.

    The correct comparison is therefore:
      - Baseline = today's Vulnerability, exactly as calibrated on
        Scenario Inputs (current_eff plays no further role here — it's
        already embedded in that number, per how Vulnerability is
        defined).
      - Controlled = Vulnerability with the REMAINING gap between
        Current and Target Effectiveness closed, not the full Target
        applied from zero. A control with Current=0.0 (genuinely not
        in place at all — e.g. a brand-new control being proposed)
        closes the full gap up to Target, same as before. A control
        with Current=0.2, Target=0.6 (partially deployed, like
        Immutable Backups on this workbook) only gets credit for the
        REMAINING 0.4 of headroom, not the full 0.6 — reflecting that
        some of that benefit is already showing up in the Baseline.

    This makes "a control we don't currently have" (Current
    Effectiveness = 0) and "a control we've partially rolled out"
    (Current Effectiveness > 0) produce genuinely different ROI
    figures, rather than identical ones.
    """
    if not controls:
        return None, []

    baseline_run = run_simulation(scenarios, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
    baseline_mean = float(np.mean(baseline_run["total_loss"]))

    results = []
    for control in controls:
        current_eff = control.get("current_eff", 0.0)
        target_eff = control["target_eff"]

        if target_eff < current_eff:
            logger.warning(
                f"Control '{control['name']}': Target Effectiveness ({target_eff:.0%}) is lower "
                f"than Current Effectiveness ({current_eff:.0%}) — treating remaining headroom "
                f"as 0 (no further improvement modelled) rather than a negative uplift."
            )

        # Remaining headroom: how much MORE effective this control becomes
        # versus what's already reflected in today's calibrated Vulnerability.
        # Expressed as a fraction of the vulnerability that still exists
        # after Current Effectiveness's (already-priced-in) reduction —
        # NOT as a fraction of the original, uncontrolled vulnerability.
        remaining_vuln_after_current = max(1.0 - current_eff, 1e-9)
        remaining_vuln_after_target = max(1.0 - target_eff, 0.0)
        incremental_reduction_fraction = 1.0 - (remaining_vuln_after_target / remaining_vuln_after_current)
        incremental_reduction_fraction = min(max(incremental_reduction_fraction, 0.0), 1.0)

        variant = []
        for s in scenarios:
            s2 = dict(s)
            applies = control["applies_to"] == "ALL" or control["applies_to"] == s["name"]
            if applies:
                new_vuln = float(s["vuln"]) * (1 - incremental_reduction_fraction)
                new_vuln = max(new_vuln, 0.0)
                s2["vuln"] = new_vuln
                s2["lef"] = float(s["tml"]) * new_vuln
            variant.append(s2)

        controlled_run = run_simulation(variant, fx_min, fx_ml, fx_max, base_fx, n_trials, seed, reg_multiplier=reg_multiplier)
        controlled_mean = float(np.mean(controlled_run["total_loss"]))
        risk_reduction = baseline_mean - controlled_mean
        cost = control["cost"] if control["cost"] > 0 else 1e-9
        roi = (risk_reduction - control["cost"]) / cost

        results.append(dict(
            name=control["name"], applies_to=control["applies_to"], cost=control["cost"],
            baseline_mean=baseline_mean, controlled_mean=controlled_mean,
            risk_reduction=risk_reduction, roi=roi,
            current_eff=current_eff, target_eff=target_eff,
            incremental_reduction_fraction=incremental_reduction_fraction,
        ))
        logger.info(f"Control ROI: '{control['name']}' (Current={current_eff:.0%} -> "
                    f"Target={target_eff:.0%}, incremental headroom closed={incremental_reduction_fraction:.0%}) "
                    f"-> ROI {roi:.1%}")

    results.sort(key=lambda r: r["roi"], reverse=True)
    return baseline_mean, results


def apply_discounting(per_scenario_secondary, discount_rate, years=(0, 1, 2, 3)):
    undiscounted_total = np.sum(list(per_scenario_secondary.values()), axis=0) if per_scenario_secondary else np.zeros(0)
    if not discount_rate:
        return undiscounted_total, undiscounted_total.copy()

    n_years = len(years)
    share_per_year = 1.0 / n_years
    discount_factors = [1.0 / ((1 + discount_rate) ** y) for y in years]
    blended_factor = sum(share_per_year * df for df in discount_factors)
    discounted_total = undiscounted_total * blended_factor
    return undiscounted_total, discounted_total


def run_capital_impact(net_loss, capital_params):
    if capital_params.get("risk_appetite_pct") is None or capital_params.get("capital_base") is None:
        return None

    tax_rate = capital_params.get("tax_rate") or 0.0
    after_tax_loss = net_loss * (1 - tax_rate)
    threshold = capital_params["risk_appetite_pct"] * capital_params["capital_base"]
    prob_exceedance = float((after_tax_loss > threshold).mean())

    logger.info(f"Capital impact: Threshold = {threshold:,.0f}, Exceedance = {prob_exceedance:.1%}.")
    if prob_exceedance > 0.05:
        logger.warning(f"CAPITAL FLAG: exceedance {prob_exceedance:.1%} above 5% tolerance.")
    return dict(threshold=threshold, tax_rate=tax_rate, prob_exceedance=prob_exceedance, after_tax_loss=after_tax_loss)


def aggregate_by_root_cause(scenarios, per_scenario_losses):
    totals = {}
    for s in scenarios:
        cause = s.get("root_cause", "Other / Unclassified")
        mean_loss = float(np.mean(per_scenario_losses[s["name"]]))
        totals[cause] = totals.get(cause, 0.0) + mean_loss
    return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))


# ----------------------------------------------------------------------
# Excel styling helpers
# ----------------------------------------------------------------------
def style_header(ws, row, col_start, col_end, height=20):
    for c in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name=FONT, bold=True, color=WHITE, size=10)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border_all
    ws.row_dimensions[row].height = height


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


def label_cell(ws, row, col, value, bold=False, size=10, wrap=False, fill=None, align="left"):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name=FONT, bold=bold, size=size)
    c.border = border_all
    c.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    return c


def section_title(ws, row, col_start, col_end, text, fill=LIGHT):
    label_cell(ws, row, col_start, text, bold=True, fill=fill, align="left")
    ws.merge_cells(start_row=row, start_column=col_start, end_row=row, end_column=col_end)
    return row + 1


def write_metric_row(ws, row, label, value, number_format=NGN0, bold=True):
    label_cell(ws, row, 2, label, align="left")
    c = ws.cell(row=row, column=3, value=round(value, 2) if isinstance(value, float) else value)
    c.number_format = number_format
    c.font = Font(name=FONT, bold=bold, size=10)
    c.border = border_all
    c.alignment = Alignment(horizontal="center")
    return row + 1


# ----------------------------------------------------------------------
# Workbook writers
# ----------------------------------------------------------------------
def write_simulation_output(wb, scenarios, per_scenario_losses, total_loss, fx_draws, n_trials, ts=None):
    if "Simulation Output" in wb.sheetnames:
        del wb["Simulation Output"]
    ws = wb.create_sheet("Simulation Output")
    ws.sheet_view.showGridLines = False
    n_scen = len(scenarios)
    total_col = 3 + n_scen

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 12
    for i in range(n_scen):
        col_letter = chr(ord('C') + i) if i < 24 else f"A{chr(ord('A') + i - 24)}"
        ws.column_dimensions[col_letter].width = 16

    title_bar(ws, f"Simulation Output — {n_trials:,} Trials", total_col + 1)
    ts_suffix = f" | Run: {ts}" if ts else ""
    subtitle(ws, f"Written by cyber_loss_monte_carlo.py. Do not hand-edit — re-run to refresh.{ts_suffix}",
             2, total_col + 1)

    hdr_row = 4
    label_cell(ws, hdr_row, 1, "Trial", bold=True, fill=NAVY)
    ws.cell(row=hdr_row, column=1).font = Font(name=FONT, bold=True, color=WHITE, size=9)
    label_cell(ws, hdr_row, 2, "FX Rate (₦/$)", bold=True, fill=NAVY)
    ws.cell(row=hdr_row, column=2).font = Font(name=FONT, bold=True, color=WHITE, size=9)
    for i, s in enumerate(scenarios):
        label_cell(ws, hdr_row, 3 + i, s["name"], bold=True, fill=NAVY, wrap=True)
        ws.cell(row=hdr_row, column=3 + i).font = Font(name=FONT, bold=True, color=WHITE, size=8)
    label_cell(ws, hdr_row, total_col, "TOTAL ANNUAL LOSS (₦)", bold=True, fill=ACCENT)
    ws.cell(row=hdr_row, column=total_col).font = Font(name=FONT, bold=True, color=WHITE, size=9)
    ws.row_dimensions[hdr_row].height = 30

    trial_start = hdr_row + 1
    scen_names = [s["name"] for s in scenarios]
    for t in range(n_trials):
        row = trial_start + t
        ws.cell(row=row, column=1, value=t + 1).font = Font(name=FONT, size=8)
        ws.cell(row=row, column=2, value=round(float(fx_draws[t]), 2)).number_format = '#,##0.00'
        ws.cell(row=row, column=2).font = Font(name=FONT, size=8)
        for i, name in enumerate(scen_names):
            v = float(per_scenario_losses[name][t])
            c = ws.cell(row=row, column=3 + i, value=round(v, 0))
            c.number_format = NGN0
            c.font = Font(name=FONT, size=8)
        c = ws.cell(row=row, column=total_col, value=round(float(total_loss[t]), 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=8, bold=True, color=NAVY)

    ws.freeze_panes = f"C{trial_start}"
    return trial_start, trial_start + n_trials - 1, total_col


def write_results_summary(wb, scenarios, per_scenario_losses, total_loss, n_trials, sim_meta, seed, extra=None, ts=None):
    extra = extra or {}
    if "Results Summary" in wb.sheetnames:
        del wb["Results Summary"]
    ws = wb.create_sheet("Results Summary")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEF", [3, 42, 18, 18, 18, 18]):
        ws.column_dimensions[col].width = w

    title_bar(ws, "Results Summary — Simulated Annual Cyber Loss Exposure (₦)", 6)
    ts_suffix = f" | Run: {ts}" if ts else ""
    subtitle(ws, f"{n_trials:,} Monte Carlo trials, seed={seed}. Written by cyber_loss_monte_carlo.py.{ts_suffix}", 2, 6)

    r = 4
    style_header(ws, r, 2, 3)
    ws.cell(row=r, column=2, value="Metric")
    ws.cell(row=r, column=3, value="Value")
    r += 1
    exp_loss_row = r

    pct = lambda p: float(np.percentile(total_loss, p))
    metrics = [
        ("Expected Annual Loss - Gross (mean)", float(np.mean(total_loss))),
        ("Median Annual Loss - Gross (P50)", pct(50)),
        ("P10 - Low-case annual loss", pct(10)),
        ("P90 - High-case annual loss", pct(90)),
        ("P95 Value-at-Risk (95% VaR)", pct(95)),
        ("P99 - Tail/extreme scenario", pct(99)),
        ("Minimum simulated annual loss", float(np.min(total_loss))),
        ("Maximum simulated annual loss", float(np.max(total_loss))),
        ("Standard deviation", float(np.std(total_loss))),
    ]
    for name, val in metrics:
        r = write_metric_row(ws, r, name, val)

    # Net Loss
    if "net_loss" in extra:
        net_loss = extra["net_loss"]
        r += 1
        r = section_title(ws, r, 2, 4, "Net Loss (Post-Insurance)")
        r = write_metric_row(ws, r, "Expected Annual Net Loss (mean)", float(np.mean(net_loss)))
        r = write_metric_row(ws, r, "P95 Net Loss", float(np.percentile(net_loss, 95)))
        r = write_metric_row(ws, r, "P99 Net Loss", float(np.percentile(net_loss, 99)))
        recovery = float(np.mean(total_loss) - np.mean(net_loss))
        r = write_metric_row(ws, r, "Insurance Recovery Value (mean)", recovery)
        if "insurance_roi" in extra:
            r = write_metric_row(ws, r, "Insurance Premium", extra.get("insurance_premium", 0))
            r = write_metric_row(ws, r, "Insurance ROI", extra["insurance_roi"], number_format=PCT1)

    # Discounting
    if "undiscounted_eal" in extra and "discounted_eal" in extra:
        r += 1
        r = section_title(ws, r, 2, 4, "Discounting - Secondary Loss EAL")
        r = write_metric_row(ws, r, "Undiscounted Secondary Loss EAL", float(np.mean(extra["undiscounted_eal"])))
        r = write_metric_row(ws, r, "Discounted Secondary Loss EAL", float(np.mean(extra["discounted_eal"])))

    # Capital Impact
    if extra.get("capital_result"):
        cap = extra["capital_result"]
        r += 1
        r = section_title(ws, r, 2, 4, "Capital Impact")
        r = write_metric_row(ws, r, "Risk Appetite Threshold (₦)", cap["threshold"])
        r = write_metric_row(ws, r, "Tax Rate Applied", cap["tax_rate"], number_format=PCT1)
        r = write_metric_row(ws, r, "Probability of Exceeding Threshold", cap["prob_exceedance"], number_format=PCT1)

    # ALE note
    r += 1
    note = ws.cell(row=r, column=2, value="No ALE fallback shown. Low-confidence scenarios contribute wide uncertainty intentionally.")
    note.font = Font(name=FONT, size=9, italic=True, color="C00000")
    note.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=2, end_row=r + 1, end_column=6)
    r += 3

    # Per-scenario
    label_cell(ws, r, 2, "Per-Scenario Expected Annual Loss (mean)", bold=True, fill=LIGHT, align="left")
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
    r += 1
    style_header(ws, r, 2, 4)
    ws.cell(row=r, column=2, value="Scenario")
    ws.cell(row=r, column=3, value="Mean Annual Loss (₦)")
    ws.cell(row=r, column=4, value="% of Total")
    r += 1
    scen_summary_start = r
    for s in scenarios:
        vals = per_scenario_losses[s["name"]]
        mean_v = float(np.mean(vals))
        label_cell(ws, r, 2, s["name"], align="left")
        c = ws.cell(row=r, column=3, value=round(mean_v, 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        d = ws.cell(row=r, column=4, value=f"=C{r}/$C${exp_loss_row}")
        d.number_format = PCT1
        d.font = Font(name=FONT, size=10)
        d.border = border_all
        d.alignment = Alignment(horizontal="center")
        r += 1
    scen_summary_end = r - 1

    label_cell(ws, r, 2, "TOTAL", bold=True, fill=GREY, align="left")
    c = ws.cell(row=r, column=3, value=f"=SUM(C{scen_summary_start}:C{scen_summary_end})")
    c.number_format = NGN0
    c.font = Font(name=FONT, bold=True, size=10)
    c.border = border_all
    c.alignment = Alignment(horizontal="center")
    d = ws.cell(row=r, column=4, value=f"=SUM(D{scen_summary_start}:D{scen_summary_end})")
    d.number_format = PCT1
    d.font = Font(name=FONT, bold=True, size=10)
    d.border = border_all
    d.alignment = Alignment(horizontal="center")
    total_row = r
    r += 1

    # Chart
    chart = BarChart()
    chart.title = "Expected Annual Loss by Scenario (₦)"
    chart.y_axis.title = "NGN"
    chart.x_axis.title = "Scenario"
    chart.style = 10
    data = Reference(ws, min_col=3, min_row=scen_summary_start - 1, max_row=scen_summary_end)
    cats = Reference(ws, min_col=2, min_row=scen_summary_start, max_row=scen_summary_end)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.width = 22
    chart.height = 11
    ws.add_chart(chart, "F4")

    # Ladder
    r2 = total_row + 3
    label_cell(ws, r2, 2, "Loss Distribution Ladder", bold=True, fill=LIGHT, align="left")
    ws.merge_cells(start_row=r2, start_column=2, end_row=r2, end_column=3)
    r2 += 1
    style_header(ws, r2, 2, 3)
    ws.cell(row=r2, column=2, value="Percentile")
    ws.cell(row=r2, column=3, value="Annual Loss (₦)")
    r2 += 1
    ladder_start = r2
    for p in [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 99]:
        label_cell(ws, r2, 2, f"P{p}", align="left")
        c = ws.cell(row=r2, column=3, value=round(pct(p), 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        r2 += 1
    ladder_end = r2 - 1

    # Ladder chart
    line = LineChart()
    line.title = "Simulated Annual Loss Distribution (Percentile Ladder)"
    line.y_axis.title = "NGN"
    line.x_axis.title = "Percentile"
    ldata = Reference(ws, min_col=3, min_row=ladder_start - 1, max_row=ladder_end)
    lcats = Reference(ws, min_col=2, min_row=ladder_start, max_row=ladder_end)
    line.add_data(ldata, titles_from_data=True)
    line.set_categories(lcats)
    line.width = 22
    line.height = 11
    ws.add_chart(line, "F26")

    # FX check
    r3 = ladder_end + 3
    label_cell(ws, r3, 2, "FX stress check", bold=True, fill=LIGHT, align="left")
    ws.merge_cells(start_row=r3, start_column=2, end_row=r3, end_column=3)
    r3 += 1
    label_cell(ws, r3, 2, "Mean simulated FX rate (₦/$)", align="left")
    c = ws.cell(row=r3, column=3, value=round(float(np.mean(sim_meta["fx_draws"])), 2))
    c.number_format = '"₦"#,##0.00'
    c.font = Font(name=FONT, size=10)
    c.border = border_all
    c.alignment = Alignment(horizontal="center")
    r3 += 1
    label_cell(ws, r3, 2, "P95 simulated FX rate (₦/$)", align="left")
    c = ws.cell(row=r3, column=3, value=round(float(np.percentile(sim_meta["fx_draws"], 95)), 2))
    c.number_format = '"₦"#,##0.00'
    c.font = Font(name=FONT, size=10)
    c.border = border_all
    c.alignment = Alignment(horizontal="center")
    r3 += 2

    # Root cause
    if "root_cause_totals" in extra:
        r3 = section_title(ws, r3, 2, 4, "Expected Annual Loss by Root Cause")
        style_header(ws, r3, 2, 3)
        ws.cell(row=r3, column=2, value="Root Cause")
        ws.cell(row=r3, column=3, value="Mean Annual Loss (₦)")
        r3 += 1
        for cause, val in extra["root_cause_totals"].items():
            label_cell(ws, r3, 2, cause, align="left")
            c = ws.cell(row=r3, column=3, value=round(val, 0))
            c.number_format = NGN0
            c.font = Font(name=FONT, size=10)
            c.border = border_all
            c.alignment = Alignment(horizontal="center")
            r3 += 1

    # Near miss
    if extra.get("near_miss_changes"):
        r3 = section_title(ws, r3, 2, 5, "Near-Miss Vulnerability Adjustments")
        style_header(ws, r3, 2, 5)
        for i, h in enumerate(["Scenario", "Near Misses (12mo)", "Base Vuln.", "Adjusted Vuln."]):
            ws.cell(row=r3, column=2 + i, value=h)
        r3 += 1
        for name, count, old_v, new_v in extra["near_miss_changes"]:
            label_cell(ws, r3, 2, name, align="left")
            label_cell(ws, r3, 3, count, align="center")
            c = ws.cell(row=r3, column=4, value=old_v)
            c.number_format = PCT1
            c.font = Font(name=FONT, size=10)
            c.border = border_all
            c.alignment = Alignment(horizontal="center")
            c = ws.cell(row=r3, column=5, value=new_v)
            c.number_format = PCT1
            c.font = Font(name=FONT, size=10)
            c.border = border_all
            c.alignment = Alignment(horizontal="center")
            r3 += 1

    logger.info("Results Summary written.")


def write_backtest_sheet(wb, backtest_result, ts=None):
    if backtest_result is None:
        return
    if "Backtest" in wb.sheetnames:
        del wb["Backtest"]
    ws = wb.create_sheet("Backtest")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEF", [3, 14, 20, 18, 18, 18]):
        ws.column_dimensions[col].width = w

    title_bar(ws, "Backtest - Actual Incident History vs. Simulated Distribution", 6)
    ts_suffix = f" | Run: {ts}" if ts else ""
    subtitle(ws, f"Calibration Accuracy = {backtest_result['calibration_accuracy']:.1%}{ts_suffix}", 2, 6)

    r = 4
    style_header(ws, r, 2, 6)
    for i, h in enumerate(["Year", "Actual Loss (₦)", "Percentile Rank", "90% CI Low", "90% CI High", "Inside 90% CI?"]):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    for row_data in backtest_result["rows"]:
        label_cell(ws, r, 2, row_data["year"], align="center")
        c = ws.cell(row=r, column=3, value=round(row_data["actual"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=4, value=round(row_data["percentile_rank"], 1))
        c.number_format = '0.0"%"'
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=5, value=round(row_data["ci_low"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=6, value=round(row_data["ci_high"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        flag_col = ws.cell(row=r, column=7, value="Yes" if row_data["inside_90_ci"] else "FLAG - OUTSIDE CI")
        flag_col.font = Font(name=FONT, size=10, bold=not row_data["inside_90_ci"],
                              color="C00000" if not row_data["inside_90_ci"] else "000000")
        flag_col.border = border_all
        flag_col.alignment = Alignment(horizontal="center")
        r += 1

    logger.info("Backtest tab written.")


def write_convergence_sheet(wb, convergence_records, ts=None):
    if not convergence_records:
        return
    if "Convergence" in wb.sheetnames:
        del wb["Convergence"]
    ws = wb.create_sheet("Convergence")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDE", [3, 14, 18, 18, 18]):
        ws.column_dimensions[col].width = w

    title_bar(ws, "Convergence Diagnostics - Batch Size Sweep", 5)
    if ts:
        subtitle(ws, f"Run: {ts}", 2, 5)
    r = 4
    style_header(ws, r, 2, 5)
    for i, h in enumerate(["Trials", "Mean", "P95", "P99"]):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    for rec in convergence_records:
        label_cell(ws, r, 2, rec["trials"], align="center")
        for i, key in enumerate(["mean", "p95", "p99"]):
            c = ws.cell(row=r, column=3 + i, value=round(rec[key], 0))
            c.number_format = NGN0
            c.font = Font(name=FONT, size=10)
            c.border = border_all
            c.alignment = Alignment(horizontal="center")
        r += 1

    five_k = next((rec for rec in convergence_records if rec["trials"] == 5000), None)
    ten_k = next((rec for rec in convergence_records if rec["trials"] == 10000), None)
    if five_k and ten_k and five_k["p95"] > 0:
        variance_pct = abs(ten_k["p95"] - five_k["p95"]) / five_k["p95"]
        r += 1
        flagged = variance_pct > 0.10
        note = ws.cell(row=r, column=2,
                        value=f"P95 variance between 5,000 and 10,000 trials: {variance_pct:.1%} "
                              f"({'EXCEEDS' if flagged else 'within'} the 10% threshold).")
        note.font = Font(name=FONT, size=10, bold=True, color="C00000" if flagged else "375623")
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)

    logger.info("Convergence tab written.")


def write_sensitivity_sheet(wb, baseline_stats, results, ts=None):
    if "Sensitivity Analysis" in wb.sheetnames:
        del wb["Sensitivity Analysis"]
    ws = wb.create_sheet("Sensitivity Analysis")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEFGHI", [3, 36, 26, 18, 18, 18, 18, 18, 18]):
        ws.column_dimensions[col].width = w

    title_bar(ws, "Sensitivity Analysis - One-At-a-Time (OAT) Parameter Sweep", 9)
    ts_suffix = f" | Run: {ts}" if ts else ""
    subtitle(ws, f"Baseline (all-ML) Mean={baseline_stats['mean']:,.0f}  "
                 f"P95={baseline_stats['p95']:,.0f}  P99={baseline_stats['p99']:,.0f}.{ts_suffix}", 2, 9)

    r = 4
    style_header(ws, r, 2, 9)
    headers = ["Scenario", "Parameter", "Mean @Low", "Mean @High", "P95 @Low", "P95 @High",
               "P99 @Low", "P99 @High"]
    for i, h in enumerate(headers):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    for res in results:
        label_cell(ws, r, 2, res["scenario"], align="left")
        label_cell(ws, r, 3, res["parameter"], align="left")
        for i, key in enumerate(["mean_low", "mean_high", "p95_low", "p95_high", "p99_low", "p99_high"]):
            c = ws.cell(row=r, column=4 + i, value=round(res[key], 0))
            c.number_format = NGN0
            c.font = Font(name=FONT, size=9)
            c.border = border_all
            c.alignment = Alignment(horizontal="center")
        r += 1

    logger.info("Sensitivity Analysis tab written.")


def write_control_roi_sheet(wb, baseline_mean, roi_results, ts=None):
    if not roi_results:
        return
    if "Control ROI" in wb.sheetnames:
        del wb["Control ROI"]
    ws = wb.create_sheet("Control ROI")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDEFGHI", [3, 30, 20, 18, 18, 18, 16, 16, 14]):
        ws.column_dimensions[col].width = w

    title_bar(ws, "Control ROI - Baseline vs. Controlled Simulation", 9)
    ts_suffix = f" | Run: {ts}" if ts else ""
    subtitle(ws, f"Baseline Mean = {baseline_mean:,.0f}. 'Current Effectiveness' reflects how much "
                 f"of this control's benefit is already priced into today's calibrated "
                 f"Vulnerability; ROI reflects only the REMAINING headroom to Target — a control "
                 f"with Current=0% (not yet in place at all) gets full credit for its Target "
                 f"Effectiveness, while a partially-deployed control is credited only for closing "
                 f"the remaining gap.{ts_suffix}", 2, 9)

    r = 4
    style_header(ws, r, 2, 9)
    for i, h in enumerate(["Control", "Applies To", "Cost (₦)", "Controlled Mean Loss (₦)",
                            "Risk Reduction (₦)", "Current Eff.", "Target Eff.", "ROI"]):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    for res in roi_results:
        label_cell(ws, r, 2, res["name"], align="left")
        label_cell(ws, r, 3, res["applies_to"], align="left")
        c = ws.cell(row=r, column=4, value=round(res["cost"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=5, value=round(res["controlled_mean"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=6, value=round(res["risk_reduction"], 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=7, value=round(res.get("current_eff", 0.0), 4))
        c.number_format = PCT1
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=8, value=round(res.get("target_eff", 0.0), 4))
        c.number_format = PCT1
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=9, value=round(res["roi"], 4))
        c.number_format = PCT1
        c.font = Font(name=FONT, size=10, bold=True)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        r += 1

    logger.info("Control ROI tab written.")


def write_stress_sheet(wb, stress_total, base_total, stress_multiplier, ts=None):
    if "Stress Test" in wb.sheetnames:
        del wb["Stress Test"]
    ws = wb.create_sheet("Stress Test")
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCD", [3, 36, 20, 20]):
        ws.column_dimensions[col].width = w

    title_bar(ws, f"Stress Test - Global Multiplier x{stress_multiplier:g}", 4)
    if ts:
        subtitle(ws, f"Run: {ts}", 2, 4)
    r = 4
    style_header(ws, r, 2, 4)
    for i, h in enumerate(["Metric", "Baseline", "Stressed"]):
        ws.cell(row=r, column=2 + i, value=h)
    r += 1

    pct_base = lambda p: float(np.percentile(base_total, p))
    pct_stress = lambda p: float(np.percentile(stress_total, p))
    rows = [
        ("Expected Annual Loss (Mean)", float(np.mean(base_total)), float(np.mean(stress_total))),
        ("P95 VaR", pct_base(95), pct_stress(95)),
        ("P99", pct_base(99), pct_stress(99)),
        ("Maximum simulated loss", float(np.max(base_total)), float(np.max(stress_total))),
    ]

    for label, base_v, stress_v in rows:
        label_cell(ws, r, 2, label, align="left")
        c = ws.cell(row=r, column=3, value=round(base_v, 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        c = ws.cell(row=r, column=4, value=round(stress_v, 0))
        c.number_format = NGN0
        c.font = Font(name=FONT, bold=True, size=10)
        c.border = border_all
        c.alignment = Alignment(horizontal="center")
        r += 1

    logger.info("Stress Test tab written.")


# ----------------------------------------------------------------------
# MAIN
# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        description=(
            "Cyber Loss Monte Carlo simulation engine (v4.0 - with Scale Factors).\n\n"
            "Every run reads: Scenario Inputs, FX Assumptions (required); Scale Factors, "
            "Near Miss, Insurance, Capital, Incident History, Correlation Matrix, Cascade "
            "Rules, Defence Failures (optional, used if present — Correlation Matrix / "
            "Cascade Rules / Defence Failures are read BY DEFAULT as of this version; pass "
            "--no-correlated to skip them and reproduce the old independent-scenario "
            "baseline).\n"
            "Every run writes: Simulation Output, Results Summary, Backtest, Convergence.\n\n"
            "Optional flags below each read/write additional sheets ON TOP of the above — "
            "see each flag's help text for exactly which. A sheet a flag needs but that's "
            "missing or empty from the workbook is skipped gracefully (logged, not fatal), "
            "except where noted as required."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("workbook", help="Path to the Cyber Loss Quantification Model .xlsx file")
    ap.add_argument("--trials", type=int, default=10000,
                     help="Number of Monte Carlo trials (default 10,000; minimum recommended for "
                          "board-reported figures). Does not affect which sheets are read/written.")
    ap.add_argument("--seed", type=int, default=42,
                     help="Random seed for reproducibility (default 42).")
    ap.add_argument("--validate-only", action="store_true",
                     help="READS: Scenario Inputs, FX Assumptions, Scale Factors. WRITES: nothing "
                          "— validates inputs and exits before any simulation or sheet-writing runs. "
                          "Use this to check a workbook is ready before spending time on a full run.")
    ap.add_argument("--sensitivity", action="store_true",
                     help="WRITES: Sensitivity Analysis (plus tornado_chart.png on disk). Runs a "
                          "One-At-a-Time parameter sweep across every scenario's calibrated inputs. "
                          "No additional sheets required beyond the baseline set.")
    ap.add_argument("--correlated", action="store_true", default=True,
                     help="ON BY DEFAULT as of this version. READS (in addition to baseline): "
                          "Correlation Matrix, Cascade Rules, Defence Failures — each optional; "
                          "any that are missing/empty are skipped individually (independent-"
                          "scenario behaviour, unchanged from before). Feeds into the main "
                          "simulation (Simulation Output / Results Summary) rather than writing "
                          "a sheet of its own. Widens the simulated tail (P95/P99) when real "
                          "correlation/cascade data is present; leaves the mean roughly "
                          "unchanged. Use --no-correlated to force the old independent-scenario "
                          "baseline even if those sheets are populated.")
    ap.add_argument("--no-correlated", dest="correlated", action="store_false",
                     help="Force independent-scenario simulation, ignoring Correlation Matrix / "
                          "Cascade Rules / Defence Failures even if populated. Use this to "
                          "reproduce the old (pre-default-on) baseline, or for a quick "
                          "sensitivity check on how much correlation is contributing to the "
                          "current tail estimate.")
    ap.add_argument("--stress", action="store_true",
                     help="WRITES: Stress Test. Re-runs the simulation with a global multiplier "
                          "applied to loss magnitude and event frequency. No additional sheets "
                          "required beyond the baseline set.")
    ap.add_argument("--stress-multiplier", type=float, default=2.0,
                     help="Multiplier applied to losses/frequency under --stress (default 2.0x). "
                          "Has no effect unless --stress is also passed.")
    ap.add_argument("--what-if", action="store_true",
                     help="READS (in addition to baseline): Controls — required for this flag to "
                          "produce anything; if Controls is missing/empty, no Control ROI results "
                          "are generated. WRITES: Control ROI. Runs baseline-vs-controlled "
                          "simulations for every row on the Controls sheet.")
    ap.add_argument("--verbose", action="store_true", help="Verbose console/log output.")
    args = ap.parse_args()

    setup_logging(verbose=args.verbose)

    if args.trials < 10000:
        logger.warning(f"{args.trials} trials requested – minimum 10,000 for board reporting.")

    logger.info(f"Loading {args.workbook} ...")
    wb = load_workbook(args.workbook)

    scenarios = read_scenarios(wb["Scenario Inputs"])
    fx_min, fx_ml, fx_max, base_fx, reg_multiplier = read_fx(wb["FX Assumptions"])
    logger.info(f"Loaded {len(scenarios)} scenarios. FX range {fx_min:,.0f}/{fx_ml:,.0f}/{fx_max:,.0f} "
                f"per $, base {base_fx:,.0f}/$. Regulatory climate = {reg_multiplier:.2f}.")

    # --- Scale Factors ---
    scale_multiplier = read_scale_factors(wb)

    if scale_multiplier != 1.0:
        logger.info(f"Applying Scale Multiplier of {scale_multiplier:.2f}x to all loss ranges.")
        for s in scenarios:
            s["pmin"] = float(s["pmin"]) * scale_multiplier
            s["pml"] = float(s["pml"]) * scale_multiplier
            s["pmax"] = float(s["pmax"]) * scale_multiplier
            s["smin"] = float(s["smin"]) * scale_multiplier
            s["sml"] = float(s["sml"]) * scale_multiplier
            s["smax"] = float(s["smax"]) * scale_multiplier
        logger.info("Scale multiplier applied to all Primary and Secondary Loss ranges.")
    else:
        logger.info("No scale multiplier applied (default 1.0x).")

    validate_scenarios(scenarios)

    if args.validate_only:
        logger.info("Validation-only run complete.")
        return

    near_miss_counts = read_near_misses(wb)
    scenarios, near_miss_changes = apply_near_miss_adjustment(scenarios, near_miss_counts)

    scenario_names = [s["name"] for s in scenarios]
    correlation_matrix = read_correlation_matrix(wb, scenario_names) if args.correlated else None
    cascade_rules = read_cascade_rules(wb, scenario_names) if args.correlated else []
    defence_failures = read_defence_failures(wb, scenario_names) if args.correlated else []

    bi_params = read_business_interruption(wb["Scenario Inputs"])
    deductible, limit, coinsurance_pct, premium = read_insurance(wb)
    capital_params = read_capital_params(wb)
    incident_history = read_incident_history(wb)

    convergence_records = run_convergence_check(scenarios, fx_min, fx_ml, fx_max, base_fx, args.seed, reg_multiplier)

    logger.info(f"Running {args.trials:,} trials (seed={args.seed}) ...")
    sim = run_simulation(
        scenarios, fx_min, fx_ml, fx_max, base_fx, args.trials, args.seed,
        reg_multiplier=reg_multiplier, correlation_matrix=correlation_matrix,
        cascade_rules=cascade_rules, bi_params=bi_params,
        defence_failures=defence_failures,
    )
    total_loss = sim["total_loss"]

    logger.info("Expected Annual Loss (Gross): {:,.0f}".format(np.mean(total_loss)))
    logger.info("P95 VaR (Gross):              {:,.0f}".format(np.percentile(total_loss, 95)))

    extra = {}

    net_loss = total_loss
    if deductible is not None and limit is not None:
        net_loss = apply_insurance(total_loss, deductible, limit, coinsurance_pct=coinsurance_pct)
        extra["net_loss"] = net_loss
        logger.info("Expected Annual Loss (Net): {:,.0f}".format(np.mean(net_loss)))
        recovery_value = float(np.mean(total_loss) - np.mean(net_loss))
        extra["insurance_recovery_value"] = recovery_value
        if premium is not None and premium > 0:
            extra["insurance_roi"] = (recovery_value - premium) / premium
            extra["insurance_premium"] = premium
            logger.info(f"Insurance ROI: {extra['insurance_roi']:.1%}")

    discount_rate = capital_params.get("discount_rate") or 0.0
    undiscounted_eal, discounted_eal = apply_discounting(sim["per_scenario_secondary"], discount_rate)
    if undiscounted_eal.size:
        extra["undiscounted_eal"] = undiscounted_eal
        extra["discounted_eal"] = discounted_eal

    capital_result = run_capital_impact(net_loss, capital_params)
    if capital_result:
        extra["capital_result"] = capital_result

    extra["root_cause_totals"] = aggregate_by_root_cause(scenarios, sim["per_scenario_losses"])
    if near_miss_changes:
        extra["near_miss_changes"] = near_miss_changes

    backtest_result = run_backtest(total_loss, incident_history)
    if backtest_result:
        logger.info(f"Backtest Calibration Accuracy: {backtest_result['calibration_accuracy']:.1%}")

    # Single shared timestamp for every tab this run touches — see run_timestamp()'s
    # docstring. Tabs gated behind --sensitivity / --what-if / --stress only get a
    # fresh timestamp when that flag is actually passed; comparing timestamps across
    # tabs is how to spot a stale one (e.g. Control ROI still reading an old run's
    # timestamp after a later run used different flags and left it untouched).
    ts = run_timestamp()
    logger.info(f"Run timestamp for this pass: {ts}")

    # Tracks which sheets this specific run actually wrote, for the end-of-run summary.
    # Each entry mirrors the writer function's OWN early-return condition (e.g.
    # write_backtest_sheet silently no-ops if backtest_result is None) so this list
    # reflects what really landed in the workbook, not just which flags were passed.
    sheets_written = []

    write_simulation_output(wb, scenarios, sim["per_scenario_losses"], total_loss, sim["fx_draws"], args.trials, ts=ts)
    sheets_written.append("Simulation Output")
    write_results_summary(wb, scenarios, sim["per_scenario_losses"], total_loss, args.trials,
                           {"fx_draws": sim["fx_draws"]}, args.seed, extra=extra, ts=ts)
    sheets_written.append("Results Summary")
    write_backtest_sheet(wb, backtest_result, ts=ts)
    if backtest_result:
        sheets_written.append("Backtest")
    write_convergence_sheet(wb, convergence_records, ts=ts)
    if convergence_records:
        sheets_written.append("Convergence")

    if args.sensitivity:
        baseline_stats, sensitivity_results = run_sensitivity_analysis(scenarios, fx_min, fx_ml, fx_max, base_fx, args.trials, args.seed, reg_multiplier)
        write_sensitivity_sheet(wb, baseline_stats, sensitivity_results, ts=ts)
        sheets_written.append("Sensitivity Analysis")
        plot_tornado_chart(sensitivity_results, baseline_stats["mean"])

    if args.what_if:
        controls = read_controls(wb)
        baseline_mean, roi_results = run_control_roi(scenarios, controls, fx_min, fx_ml, fx_max, base_fx, args.trials, args.seed, reg_multiplier)
        write_control_roi_sheet(wb, baseline_mean, roi_results, ts=ts)
        if roi_results:
            sheets_written.append("Control ROI")
        else:
            logger.warning("--what-if was passed but the 'Controls' sheet is missing or empty — "
                            "no Control ROI results were generated, and 'Control ROI' was NOT "
                            "updated this run (it will still show whatever an earlier run left there).")

    if args.stress:
        logger.info(f"Running stress test (multiplier x{args.stress_multiplier:g}) ...")
        stress_sim = run_simulation(
            scenarios, fx_min, fx_ml, fx_max, base_fx, args.trials, args.seed,
            reg_multiplier=reg_multiplier, correlation_matrix=correlation_matrix,
            cascade_rules=cascade_rules, bi_params=bi_params,
            defence_failures=defence_failures, stress_multiplier=args.stress_multiplier,
        )
        write_stress_sheet(wb, stress_sim["total_loss"], total_loss, args.stress_multiplier, ts=ts)
        sheets_written.append("Stress Test")
        logger.info("Stressed Expected Annual Loss: {:,.0f}".format(np.mean(stress_sim["total_loss"])))
        logger.info("Stressed P99:                  {:,.0f}".format(np.percentile(stress_sim["total_loss"], 99)))

    # Reorder sheets
    preferred_order = [
        "Instructions", "FX Assumptions", "Scenario Inputs", "Scale Factors",
        "Simulation Output", "Results Summary", "Convergence", "Sensitivity Analysis",
        "Backtest", "Control ROI", "Stress Test", "Insurance", "Capital",
        "Controls", "Incident History", "Near Miss", "Cascade Rules",
        "Defence Failures", "Correlation Matrix", "Benchmark Data",
    ]
    ordered = [wb[name] for name in preferred_order if name in wb.sheetnames]
    remaining = [wb[name] for name in wb.sheetnames if name not in preferred_order]
    wb._sheets = ordered + remaining

    wb.save(args.workbook)
    logger.info(f"Done. Results written back to {args.workbook}")

    # ------------------------------------------------------------------
    # End-of-run summary: which sheets were actually written this pass,
    # and which optional sheets were read but NOT rewritten (they only
    # ever get consumed as inputs, not overwritten as outputs). Printed
    # plainly (not just logged) so it's visible even without --verbose,
    # and specifically calls out any sheet that STILL shows an older
    # timestamp than this run's — the exact "is Control ROI stale"
    # question this feature exists to answer at a glance.
    sheets_read_only = []
    if args.correlated:
        if correlation_matrix is not None:
            sheets_read_only.append("Correlation Matrix")
        if cascade_rules:
            sheets_read_only.append("Cascade Rules")
        if defence_failures:
            sheets_read_only.append("Defence Failures")
    if bi_params:
        sheets_read_only.append("Scenario Inputs (Business Interruption columns)")
    if deductible is not None and limit is not None:
        sheets_read_only.append("Insurance")
    if capital_result:
        sheets_read_only.append("Capital")
    if incident_history:
        sheets_read_only.append("Incident History")
    if near_miss_changes:
        sheets_read_only.append("Near Miss")

    print("\n" + "=" * 70)
    print(f"RUN SUMMARY — {ts}")
    print("=" * 70)
    print(f"Sheets UPDATED this run ({len(sheets_written)}):")
    for name in sheets_written:
        print(f"  \u2713 {name}")

    all_sheet_names = [n for n in wb.sheetnames if n not in (
        "Instructions", "FX Assumptions", "Scenario Inputs", "Scale Factors", "Benchmark Data"
    )]
    not_written_this_run = [n for n in ["Sensitivity Analysis", "Control ROI", "Stress Test"]
                             if n in wb.sheetnames and n not in sheets_written]
    if not_written_this_run:
        print(f"\nSheets present but NOT updated this run ({len(not_written_this_run)}) — "
              f"these still reflect an earlier run and may be stale:")
        for name in not_written_this_run:
            old_ts = wb[name]["A2"].value if wb[name]["A2"].value else "(no timestamp found)"
            print(f"  \u26a0 {name} — {old_ts}")

    if sheets_read_only:
        print(f"\nOptional sheets READ as inputs this run (not rewritten): {', '.join(sheets_read_only)}")

    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()