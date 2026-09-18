#!/usr/bin/env python3
"""QUAN-70/71 repository verification harness.

Run from the repository root:
    python backend/scripts/verify_quan_70_71.py

Use --full to run the complete backend test suite after the focused checks.
The script intentionally verifies repository contracts and delegates behavioural
verification to the existing authoritative pytest suites; it does not duplicate
application logic or analytical calculations.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"

REQUIRED_FILES = [
    BACKEND / "quantivis_core" / "__init__.py",
    BACKEND / "app" / "core" / "provenance.py",
    BACKEND / "app" / "core" / "rate_limiter.py",
    BACKEND / "app" / "core" / "simulation_lock.py",
    BACKEND / "app" / "routers" / "assessments.py",
    BACKEND / "alembic" / "versions" / "0012_simulation_provenance.py",
    BACKEND / "tests" / "test_provenance.py",
    BACKEND / "tests" / "test_rate_limiter.py",
    BACKEND / "tests" / "test_simulation_lock.py",
    BACKEND / "tests" / "test_runtime_protection_e2e.py",
]

FOCUSED_TESTS = [
    "backend/tests/test_provenance.py",
    "backend/tests/test_rate_limiter.py",
    "backend/tests/test_simulation_lock.py",
    "backend/tests/test_runtime_protection_e2e.py",
]

EXPECTED_CONFIG = {
    "simulation_lock_ttl_seconds": "60",
    "rate_limit_persistent_user": "5",
    "rate_limit_persistent_org": "15",
    "rate_limit_whatif_user": "30",
    "rate_limit_whatif_org": "60",
    "rate_limit_window_seconds": "60",
}


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def ok(message: str) -> None:
    print(f"PASS: {message}")


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        fail(f"cannot read {path}: {exc}")


def require(text: str, pattern: str, label: str) -> None:
    if not re.search(pattern, text, flags=re.MULTILINE):
        fail(f"{label} not found")


def run(cmd: list[str], *, cwd: Path = ROOT) -> None:
    print(f"\n$ {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd)
    if result.returncode != 0:
        fail(f"command exited with status {result.returncode}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--full",
        action="store_true",
        help="run the complete backend pytest suite after focused verification",
    )
    args = parser.parse_args()

    print("QUAN-70/71 verification harness")
    print(f"Repository: {ROOT}")

    # 1. Repository contract presence.
    for path in REQUIRED_FILES:
        if not path.is_file():
            fail(f"required file missing: {path.relative_to(ROOT)}")
    ok(f"all {len(REQUIRED_FILES)} QUAN-70/71 files are present")

    # 2. Analytical provenance contract.
    engine = read(BACKEND / "quantivis_core" / "__init__.py")
    require(engine, r'__version__\s*=\s*"0\.1\.0"', "authoritative engine version 0.1.0")
    provenance = read(BACKEND / "app" / "core" / "provenance.py")
    require(provenance, r"build_canonical_analytical_state", "canonical analytical state builder")
    require(provenance, r"hashlib\.sha256", "SHA-256 fingerprinting")
    ok("QUAN-71 engine/version/fingerprint contract is present")

    migration = read(BACKEND / "alembic" / "versions" / "0012_simulation_provenance.py")
    require(migration, r'revision:\s*str\s*=\s*"0012"', "migration revision 0012")
    require(migration, r'down_revision.*"0011"', "migration parent 0011")
    for column in ("input_state_fingerprint", "git_commit_sha", "contract_version"):
        require(migration, rf'Column\("{column}"', f"migration column {column}")
        require(migration, rf'Column\("{column}".*nullable=True', f"nullable {column}")
    ok("QUAN-71 migration 0012 contract is present and nullable")

    # 3. Runtime protection contract.
    config = read(BACKEND / "app" / "config.py")
    for name, value in EXPECTED_CONFIG.items():
        require(config, rf"{name}:\s*int\s*=\s*{value}", f"runtime setting {name}={value}")
    require(config, r"rate_limiting_enabled:\s*bool\s*=\s*True", "rate limiting enabled by default")
    require(config, r"simulation_lock_enabled:\s*bool\s*=\s*True", "simulation lock enabled by default")

    limiter = read(BACKEND / "app" / "core" / "rate_limiter.py")
    require(limiter, r"MAX_TRACKED_KEYS:\s*int\s*=\s*10_000", "10,000 key ceiling")
    require(limiter, r"def get_rate_limiter_provider", "rate limiter singleton provider")
    require(limiter, r"Atomic|Atomic Multi-Key Quota|Phase 1.*Evaluate", "atomic quota implementation")

    lock = read(BACKEND / "app" / "core" / "simulation_lock.py")
    require(lock, r"time\.monotonic", "monotonic simulation lock TTL")
    require(lock, r"uuid\.uuid4", "ownership token generation")
    require(lock, r"def get_simulation_lock_provider", "simulation lock singleton provider")

    routes = read(BACKEND / "app" / "routers" / "assessments.py")
    require(routes, r'@router\.post\("/\{assessment_id\}/simulate"', "persistent simulation route")
    require(routes, r"enforce_rate_limit\(", "persistent simulation rate limiting")
    require(routes, r"acquire_simulation_lock_or_409\(", "persistent simulation locking")
    require(routes, r'@router\.post\("/\{assessment_id\}/investment-analysis"', "What-If route")
    ok("QUAN-70 runtime settings, providers, and route integration are present")

    # 4. Authoritative behavioural tests.
    run([sys.executable, "-m", "pytest", *FOCUSED_TESTS])

    # 5. Optional full regression.
    if args.full:
        run([sys.executable, "-m", "pytest", "backend/tests", "backend/quantivis_core/tests"])

    # 6. Production provenance SHA sanity check when explicitly supplied.
    deployed_sha = os.getenv("GIT_COMMIT_SHA")
    if deployed_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", deployed_sha):
        fail("GIT_COMMIT_SHA is set but is not a 40-character lowercase hexadecimal SHA")
    if deployed_sha:
        ok("GIT_COMMIT_SHA has valid production format")
    else:
        print("INFO: GIT_COMMIT_SHA not set; production SHA fail-closed behaviour is covered by the provenance test suite.")

    print("\nVERIFICATION PASSED: QUAN-70/71 repository contracts and focused behavioural tests passed.")
    if not args.full:
        print("For release-gate regression, rerun with --full.")


if __name__ == "__main__":
    main()
