#!/usr/bin/env python3
"""
streamlit_app.py — Aegis Exposure Engine (AEE)
--------------------------------
Aegis Exposure Engine — Quantified Cyber Risk, Board-Ready.
Streamlit web interface for running cyber_loss_monte_carlo.py.

Usage:
    streamlit run streamlit_app.py

Requirements:
    pip install streamlit openpyxl numpy pandas
"""

import streamlit as st
import subprocess
import os
import tempfile
import sys
import re
import traceback
from pathlib import Path
from datetime import datetime

# Force UTF-8 console output for this process' own stdout/stderr (Streamlit
# usually manages this itself, but this closes the gap on older Windows
# setups where the underlying console still defaults to cp1252). The
# subprocess call below that launches cyber_loss_monte_carlo.py is fixed
# separately, since that's the one that actually raised UnicodeDecodeError.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

st.set_page_config(
    page_title="Aegis Exposure Engine (AEE)",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .main-header { font-size: 2.2rem; font-weight: 700; color: #1F3864; margin-bottom: 0.2rem; }
    .sub-header { font-size: 1.0rem; color: #2E75B6; margin-bottom: 1.5rem; }
    .metric-card { background-color: #F2F2F2; border-radius: 8px; padding: 1rem; text-align: center; border-left: 4px solid #1F3864; }
    .metric-value { font-size: 1.8rem; font-weight: 700; color: #1F3864; }
    .metric-label { font-size: 0.8rem; color: #666; text-transform: uppercase; letter-spacing: 0.5px; }
    .stButton button { background-color: #1F3864; color: white; font-weight: 600; border-radius: 8px; padding: 0.5rem 2rem; }
    .stButton button:hover { background-color: #2E75B6; color: white; border-color: #2E75B6; }
    .stButton button:disabled { background-color: #cccccc; color: #666666; }
    </style>
    """,
    unsafe_allow_html=True,
)

if "run_completed" not in st.session_state:
    st.session_state.run_completed = False
if "log_output" not in st.session_state:
    st.session_state.log_output = ""
if "run_result" not in st.session_state:
    st.session_state.run_result = None


def parse_log_for_metrics(log_text):
    metrics = {}
    patterns = {
        "mean": r"Expected Annual Loss \([A-Za-z\s]*\):\s*([0-9,]+)",
        "p95": r"P95 VaR \([A-Za-z\s]*\):\s*([0-9,]+)",
        "p99": r"P99 — Tail/extreme scenario:\s*([0-9,]+)",
        "stressed_mean": r"Stressed Expected Annual Loss:\s*([0-9,]+)",
        "stressed_p99": r"Stressed P99:\s*([0-9,]+)",
        "convergence": r"Convergence OK: P95 variance between 5,000 and 10,000 trials is ([\d.]+)%",
        "convergence_warning": r"CONVERGENCE WARNING: P95 varies by ([\d.]+)%",
        "validation": r"Validation passed for (\d+) scenarios \((\d+) low-confidence warning",
        "backtest": r"Backtest Calibration Accuracy: ([\d.]+)%",
        "insurance": r"Loaded insurance terms: Deductible=([0-9,]+), Limit=([0-9,]+)",
        "scale": r"Computed Scale Multiplier: ([\d.]+)x",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, log_text)
        if match:
            if key in ["mean", "p95", "p99", "stressed_mean", "stressed_p99"]:
                metrics[key] = int(match.group(1).replace(",", ""))
            elif key in ["convergence", "convergence_warning", "backtest", "scale"]:
                metrics[key] = float(match.group(1))
            elif key == "insurance":
                metrics["deductible"] = int(match.group(1).replace(",", ""))
                metrics["limit"] = int(match.group(2).replace(",", ""))
    return metrics


def run_simulation(uploaded_file, options):
    temp_dir = tempfile.mkdtemp()
    temp_path = Path(temp_dir) / "model.xlsx"
    with open(temp_path, "wb") as f:
        f.write(uploaded_file.getbuffer())

    app_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(app_dir, "cyber_loss_monte_carlo.py")

    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Could not find {script_path}")

    cmd = [
        sys.executable, script_path, str(temp_path),
        "--trials", str(options.get("trials", 10000)),
        "--seed", str(options.get("seed", 42)),
    ]

    if options.get("correlated", False):
        cmd.append("--correlated")
    if options.get("sensitivity", False):
        cmd.append("--sensitivity")
    if options.get("what_if", False):
        cmd.append("--what-if")
    if options.get("stress", False):
        cmd.append("--stress")
        if options.get("stress_multiplier", 2.0) != 2.0:
            cmd.extend(["--stress-multiplier", str(options["stress_multiplier"])])

    # encoding="utf-8" + errors="replace": on Windows, capture_output=True decodes the
    # child process's bytes using this encoding rather than the OS default codepage
    # (cp1252), which cannot represent the Naira sign or dashes this pipeline prints.
    # Without this, Streamlit's own subprocess call would hit the same
    # UnicodeDecodeError as running the scripts directly from a Windows console.
    subprocess_env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=app_dir,
                             encoding="utf-8", errors="replace", env=subprocess_env)
    full_output = result.stdout + "\n" + result.stderr
    metrics = parse_log_for_metrics(full_output)

    return {
        "temp_dir": temp_dir,
        "temp_path": temp_path,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "return_code": result.returncode,
        "log_output": full_output,
        "metrics": metrics,
        "has_results": result.returncode == 0 and Path(temp_path).exists(),
    }


with st.sidebar:
    st.markdown("## ⚙️ Simulation Settings")
    uploaded_file = st.file_uploader("📂 Upload Model Workbook", type=["xlsx"])

    st.markdown("---")
    st.markdown("### 🎯 Core Parameters")
    trials = st.number_input("Number of Trials", min_value=1000, max_value=100000, value=10000, step=1000)
    seed = st.number_input("Random Seed", min_value=1, max_value=999999, value=42, step=1)

    st.markdown("---")
    st.markdown("### 🚀 Advanced Features")
    correlated = st.checkbox("Enable Correlation & Cascades", value=False)
    sensitivity = st.checkbox("Run Sensitivity Analysis", value=False)
    what_if = st.checkbox("Control ROI Analysis", value=False)

    st.markdown("---")
    st.markdown("### 💥 Stress Test")
    stress_enabled = st.checkbox("Run Stress Test", value=False)
    stress_multiplier = st.slider("Stress Multiplier", min_value=1.0, max_value=5.0, value=2.0, step=0.5, disabled=not stress_enabled)

    st.markdown("---")
    run_disabled = uploaded_file is None
    run_button = st.button("▶️ Run Simulation", type="primary", use_container_width=True, disabled=run_disabled)
    st.caption("⚠️ Ensure `cyber_loss_monte_carlo.py` is in the same directory.")


st.markdown('<div class="main-header">🛡️ Aegis Exposure Engine (AEE)</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Quantified Cyber Risk, Board-Ready — Monte Carlo Simulation, FAIR-Based</div>', unsafe_allow_html=True)

if uploaded_file is None:
    st.info("👈 Upload your workbook to begin.")
    st.stop()

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("📄 Uploaded File", uploaded_file.name)
with col2:
    try:
        st.metric("📦 File Size", f"{uploaded_file.size / 1024 / 1024:.2f} MB")
    except:
        st.metric("📦 File Size", "Unknown")
with col3:
    st.metric("🏷️ Status", "Ready to Run" if not run_button else "Running...")

if run_button:
    st.session_state.run_completed = False
    options = {
        "trials": trials, "seed": seed, "correlated": correlated,
        "sensitivity": sensitivity, "what_if": what_if,
        "stress": stress_enabled, "stress_multiplier": stress_multiplier,
    }
    with st.spinner("🔄 Running simulation... (1-3 minutes)"):
        try:
            result = run_simulation(uploaded_file, options)
            st.session_state.run_result = result
            st.session_state.run_completed = True
        except Exception as e:
            st.error(f"❌ {str(e)}")
            with st.expander("🔍 Traceback"):
                st.code(traceback.format_exc())

if st.session_state.get("run_completed", False):
    result = st.session_state.run_result
    metrics = result.get("metrics", {})
    if result.get("return_code", 1) != 0:
        st.error("❌ Simulation failed. Check logs.")
        with st.expander("📋 Log", expanded=True):
            st.code(result.get("log_output", ""), language="bash")
        st.stop()

    st.success("✅ Simulation completed!")
    st.markdown("### 📊 Key Results")
    cols = st.columns(4)
    mean_val = metrics.get("mean", 0)
    p95_val = metrics.get("p95", 0)
    p99_val = metrics.get("p99", 0)
    stress_mean = metrics.get("stressed_mean")

    cols[0].metric("Expected Mean", f"₦{mean_val:,.0f}")
    cols[1].metric("P95 VaR", f"₦{p95_val:,.0f}")
    cols[2].metric("P99 Tail", f"₦{p99_val:,.0f}")
    cols[3].metric("Stressed Mean", f"₦{stress_mean:,.0f}" if stress_mean else "Not run")

    if "scale" in metrics:
        st.info(f"📏 Scale Multiplier applied: {metrics['scale']:.2f}x")

    with st.expander("📋 Log", expanded=False):
        st.code(result.get("log_output", "")[:3000], language="bash")

    if result.get("has_results", False):
        with open(result["temp_path"], "rb") as f:
            file_data = f.read()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            label="📥 Download Updated Workbook",
            data=file_data,
            file_name=f"{uploaded_file.name.replace('.xlsx', '')}_results_{timestamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

st.caption(f"🛡️ Aegis Exposure Engine (AEE) v4.0 | {datetime.now().year}")