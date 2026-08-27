"""
Shared helper for loading legacy-engine/cyber_loss_monte_carlo_finalv5.py for
direct comparison in tests. Not a test module itself (no test_ prefix, so
pytest won't collect it) — imported by test_sampling.py, test_correlation.py.

legacy-engine/ lives outside the backend Docker build context
(docker-compose builds ./backend alone), so it's reachable two different
ways depending on where pytest runs — check both, don't assume one:
  - inside the backend container: bind-mounted read-only at /legacy-engine
    (docker-compose.yml's backend service)
  - directly on the host (or any environment with the whole repo checked
    out): repo-root-relative, three levels up from this file
"""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

LEGACY_ENGINE_CANDIDATES = [
    pathlib.Path("/legacy-engine/cyber_loss_monte_carlo_finalv5.py"),
    pathlib.Path(__file__).resolve().parents[3] / "legacy-engine" / "cyber_loss_monte_carlo_finalv5.py",
]

WORKBOOK_CANDIDATES = [
    pathlib.Path("/legacy-engine/Cyber_Loss_Model_fixed.xlsx"),
    pathlib.Path(__file__).resolve().parents[3] / "legacy-engine" / "Cyber_Loss_Model_fixed.xlsx",
]


def find_legacy_engine_path():
    for candidate in LEGACY_ENGINE_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def find_workbook_path():
    for candidate in WORKBOOK_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def load_legacy_engine():
    """Best-effort import of the legacy engine for direct comparison. Skips
    the calling test (doesn't fail) if unavailable in neither location."""
    path = find_legacy_engine_path()
    if path is None:
        checked = ", ".join(str(c) for c in LEGACY_ENGINE_CANDIDATES)
        pytest.skip(f"legacy-engine not found at any of: {checked} — skipping direct-comparison test")
    spec = importlib.util.spec_from_file_location("legacy_engine", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
