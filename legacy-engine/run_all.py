#!/usr/bin/env python3
"""
run_all.py — Aegis Exposure Engine (AEE)
--------------------------------
Aegis Exposure Engine — Quantified Cyber Risk, Board-Ready.
Complete end-to-end workflow:

1. BACKUP - Creates a timestamped backup of the original workbook
2. POPULATE - Fills all tabs with realistic example data
3. VALIDATE - Checks all data for errors
4. RUN - Executes the simulation with recommended flags
5. NOTIFY - Sends an email notification with results

Features:
- 📧 Email notification (configurable)
- 📝 Full audit logging to file
- 💾 Automatic backup before modifications

Usage:
    python run_all.py "Cyber_Loss_Model.xlsx"

Environment Variables for Email:
    EMAIL_SENDER     - Sender email address
    EMAIL_RECIPIENT  - Recipient email address (comma-separated)
    EMAIL_PASSWORD   - App password or SMTP password
"""

import argparse
import sys
import subprocess
import os
import shutil
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------
# Force UTF-8 console output. Windows terminals default to a legacy
# codepage (e.g. cp1252) that cannot render the emoji and
# checkmark/warning symbols used throughout this script's console
# output, which raises UnicodeEncodeError on print(). This reconfigures
# stdout/stderr to UTF-8 regardless of the OS default, so the script
# behaves the same on Windows, macOS, and Linux. IMPORTANT: since this
# script runs populate_workbook_data.py, validate_workbook_data.py, and
# cyber_loss_monte_carlo.py as subprocesses (see run_populate/
# run_validate/run_simulation below), each subprocess.run() call also
# needs its own environment configured for UTF-8 — see the shared
# SUBPROCESS_ENV constant below, which is passed to every subprocess so
# the fix applies transitively down the whole pipeline, not just to
# this top-level script's own print() calls.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

# Environment for subprocesses: forces the same UTF-8 console behaviour
# in populate_workbook_data.py / validate_workbook_data.py /
# cyber_loss_monte_carlo.py even if their own reconfigure() call is
# ever skipped for some reason — belt and braces, since this script is
# specifically the one that chains them together via subprocess.run().
SUBPROCESS_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}

if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------
EMAIL_CONFIG = {
    "sender": os.environ.get("EMAIL_SENDER", ""),
    "recipients": os.environ.get("EMAIL_RECIPIENT", "").split(","),
    "smtp_host": os.environ.get("EMAIL_SMTP_HOST", "smtp.gmail.com"),
    "smtp_port": int(os.environ.get("EMAIL_SMTP_PORT", 587)),
    "password": os.environ.get("EMAIL_PASSWORD", ""),
    "use_tls": os.environ.get("EMAIL_USE_TLS", "True").lower() == "true",
}

LOG_DIR = "logs"
BACKUP_DIR = "backups"

# ----------------------------------------------------------------------
# Colours
# ----------------------------------------------------------------------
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
def print_step(msg): print(f"\n{BOLD}{msg}{RESET}")
def print_sep(): print(f"\n{BOLD}{'='*70}{RESET}")


# ----------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------
logger = None

def setup_logging(workbook_name):
    global logger
    logger = logging.getLogger("run_all")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    os.makedirs(LOG_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(LOG_DIR, f"run_all_{timestamp}.log")
    fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(ch)
    logger.info("Aegis Exposure Engine (AEE) — Quantified Cyber Risk, Board-Ready")
    logger.info(f"Workflow started: {datetime.now().isoformat()}")
    logger.info(f"Workbook: {workbook_name}")
    return log_path


# ----------------------------------------------------------------------
# Email
# ----------------------------------------------------------------------
def send_email(subject, body, is_success=True):
    if not EMAIL_CONFIG["sender"] or not EMAIL_CONFIG["recipients"] or not EMAIL_CONFIG["password"]:
        print_warn("Email not sent (missing configuration).")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = EMAIL_CONFIG["sender"]
        msg["To"] = ", ".join(EMAIL_CONFIG["recipients"])

        html = f"""
        <html><body>
        <h2>{'✅' if is_success else '❌'} Aegis Exposure Engine (AEE) — Workflow Summary</h2>
        <p style="color:#2E75B6;font-size:0.85em;font-style:italic;">Quantified Cyber Risk, Board-Ready</p>
        <p>{body.replace(chr(10), '<br>')}</p>
        <p style="color:#666;font-size:0.8em;">Log: run_all.log</p>
        </body></html>
        """
        part = MIMEText(html, "html")
        msg.attach(part)

        if EMAIL_CONFIG["use_tls"]:
            server = smtplib.SMTP(EMAIL_CONFIG["smtp_host"], EMAIL_CONFIG["smtp_port"])
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(EMAIL_CONFIG["smtp_host"], EMAIL_CONFIG["smtp_port"])
        server.login(EMAIL_CONFIG["sender"], EMAIL_CONFIG["password"])
        server.sendmail(EMAIL_CONFIG["sender"], EMAIL_CONFIG["recipients"], msg.as_string())
        server.quit()
        print_info("📧 Email sent.")
        return True
    except Exception as e:
        print_error(f"Email failed: {e}")
        return False


# ----------------------------------------------------------------------
# Backup
# ----------------------------------------------------------------------
def backup_workbook(workbook_path):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"{Path(workbook_path).stem}_backup_{timestamp}.xlsx")
    shutil.copy2(workbook_path, backup_path)
    print_info(f"Backup: {backup_path}")
    return backup_path


# ----------------------------------------------------------------------
# Populate, Validate, Run
# ----------------------------------------------------------------------
def run_populate(workbook_path):
    print_step("STEP 1: POPULATING WORKBOOK")
    logger.info("Starting population...")
    try:
        # encoding="utf-8" is required here even though the child script forces its own
        # stdout to UTF-8 — capture_output=True pipes the child's raw bytes back to THIS
        # process, and Python decodes those bytes using the encoding given here, not
        # whatever the child set internally. Without it, Windows defaults to cp1252 for
        # the decode step and raises UnicodeDecodeError the moment the child prints a
        # Naira sign, em-dash, or checkmark. errors="replace" additionally ensures a
        # genuinely undecodable byte degrades to a placeholder character instead of
        # crashing the whole pipeline over cosmetic console output.
        result = subprocess.run(["python", "populate_workbook_data.py", workbook_path],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", env=SUBPROCESS_ENV)
        print(result.stdout)
        if result.stderr:
            print_error(result.stderr)
        if result.returncode == 0:
            print_pass("Population complete.")
            logger.info("Population successful.")
            return True
        else:
            print_error("Population failed.")
            logger.error(f"Population failed with code {result.returncode}")
            return False
    except Exception as e:
        logger.error(f"Population error: {e}")
        print_error(f"Population error: {e}")
        return False


def run_validate(workbook_path):
    print_step("STEP 2: VALIDATING WORKBOOK")
    logger.info("Starting validation...")
    try:
        result = subprocess.run(["python", "validate_workbook_data.py", workbook_path],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", env=SUBPROCESS_ENV)
        print(result.stdout)
        if result.stderr:
            print_info("Validation stderr: " + result.stderr)
        if result.returncode == 0:
            print_pass("Validation passed.")
            logger.info("Validation passed.")
            return True
        else:
            print_error("Validation failed.")
            logger.error("Validation failed.")
            return False
    except Exception as e:
        logger.error(f"Validation error: {e}")
        print_error(f"Validation error: {e}")
        return False


def run_simulation(workbook_path, flags="", streamlit=False):
    print_step("STEP 3: RUNNING SIMULATION")

    if streamlit:
        try:
            subprocess.run(["streamlit", "run", "streamlit_app.py"], check=True, env=SUBPROCESS_ENV)
            return True
        except:
            print_error("Streamlit not found.")
            return False

    script_path = "cyber_loss_monte_carlo.py"
    if not os.path.exists(script_path):
        print_error(f"Could not find {script_path}")
        return False

    if not flags:
        flags = "--correlated --sensitivity --what-if --stress --stress-multiplier 2.0"

    cmd = ["python", script_path, workbook_path] + flags.split()
    print_info(f"Running: {' '.join(cmd)}")
    print_sep()

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", env=SUBPROCESS_ENV)
        print(result.stdout)
        if result.stderr:
            print_warn("Simulation stderr: " + result.stderr)
        if result.returncode == 0:
            print_pass("Simulation completed.")
            logger.info("Simulation successful.")
            return True
        else:
            print_error(f"Simulation failed (code {result.returncode})")
            logger.error(f"Simulation failed.")
            return False
    except Exception as e:
        logger.error(f"Simulation error: {e}")
        print_error(f"Simulation error: {e}")
        return False


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Aegis Exposure Engine (AEE) — end-to-end "
                                                  "workflow: backup, populate, validate, run.")
    parser.add_argument("workbook", help="Path to the workbook .xlsx file (Aegis Exposure Engine model)")
    parser.add_argument("--skip-populate", action="store_true")
    parser.add_argument("--skip-validate", action="store_true")
    parser.add_argument("--skip-run", action="store_true")
    parser.add_argument("--streamlit", action="store_true")
    parser.add_argument("--flags", type=str, default="")
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--no-email", action="store_true")
    args = parser.parse_args()

    workbook_path = args.workbook
    log_path = setup_logging(workbook_path)

    print_sep()
    print(BOLD + "AEGIS EXPOSURE ENGINE (AEE)" + RESET)
    print(BOLD + "Quantified Cyber Risk, Board-Ready" + RESET)
    print(BOLD + "END-TO-END WORKFLOW" + RESET)
    print_info(f"Log: {log_path}")
    print_sep()

    backup_path = None
    if not args.no_backup:
        print_step("STEP 0: CREATING BACKUP")
        backup_path = backup_workbook(workbook_path)

    success = True

    if not args.skip_populate:
        success = run_populate(workbook_path) and success

    if not args.skip_validate and success:
        success = run_validate(workbook_path) and success

    if not args.skip_run and success:
        success = run_simulation(workbook_path, flags=args.flags, streamlit=args.streamlit)

    print_sep()
    print(BOLD + "WORKFLOW COMPLETE" + RESET)
    print_info(f"Workbook: {workbook_path}")
    print_info(f"Log: {log_path}")
    if backup_path:
        print_info(f"Backup: {backup_path}")
    print_info(f"Status: {'✅ Success' if success else '❌ Failed'}")
    print_sep()

    if not args.no_email:
        print_step("STEP 4: SENDING EMAIL")
        status_text = "SUCCESS" if success else "FAILED"
        subject = f"[Aegis Exposure Engine] Workflow {status_text} – {Path(workbook_path).name}"
        body = f"""
Workbook: {workbook_path}
Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Status: {status_text}
Backup: {backup_path or 'N/A'}
Log: {log_path}
{"✅ All steps completed." if success else "❌ Workflow failed. Check logs."}
        """
        send_email(subject, body, is_success=success)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()