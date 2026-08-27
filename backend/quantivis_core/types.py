"""
Typed inputs for Quantivis Core, replacing the legacy engine's flat dicts
(QUAN-4). Field names and shapes mirror the M3 schema directly
(Scenario <-> CalibratedScenario, CascadeRule <-> CalibratedCascadeRule) —
docs/SCHEMA.md was designed with this extraction in mind, so this is a
direct port of an existing shape, not a new one.

Deliberately NOT included here yet: CorrelationMatrix, SimulationResult,
ScenarioResult, ControlRoiResult. Those are either tied to the
cascade/correlation module-boundary design decision or are output shapes
belonging to the functions that produce them — adding them now would be
guessing at a shape before the code that needs it exists.

Cross-references (CascadeRule.trigger_code/affected_code,
DefenceFailure.affected_code, Control.applies_to_code) use Scenario.code —
a stable identifier, matching risk_models.code in docs/SCHEMA.md ("stable
across versions") — not Scenario.name (the display label, which can and
does change; ADR-004's own worked example got renamed during the
AltBank-genericization pass, and separately, that same rename broke 11
name-based cross-references scattered across the legacy workbook's sheets,
because the legacy engine matches everything by display name). Matching by
a stable code instead of a display name is exactly the fragility that
incident argues against.

The legacy workbook has no separate code column today — scenario name IS
the only identifier that exists in that data source. Until the Knowledge
Base is seeded with real, distinct codes (QUAN-10) and the Postgres adapter
(QUAN-15) populates `code` from `risk_models.code`, code and name will be
the same string for any Scenario built from the legacy workbook. The field
exists now so cross-reference shape doesn't need to change later, not
because distinct values exist yet.
"""
from __future__ import annotations

import dataclasses
from typing import Optional

ALL_SCENARIOS = "ALL"
"""Sentinel matching every scenario, per the convention Control.applies_to
already uses (and DefenceFailure.affected now also supports, QUAN-31)."""


@dataclasses.dataclass(frozen=True)
class Scenario:
    """One risk scenario's FAIR-calibrated inputs for a single simulation run.

    Frozen (immutable) deliberately: the legacy engine builds "variant"
    scenarios by mutating a copy of a dict (`s2 = dict(s); s2["vuln"] = ...`)
    and then has to remember to also recompute the dependent `lef` field by
    hand — miss that second step and `lef` silently goes stale. Using
    `dataclasses.replace(scenario, vulnerability=new_value)` to build a
    variant, with `lef` as a derived property instead of a stored field,
    makes that whole bug class structurally impossible.
    """

    code: str
    name: str
    sequence_number: int
    tef_min: float
    tef_ml: float
    tef_max: float
    vulnerability: float
    primary_loss_min: float
    primary_loss_ml: float
    primary_loss_max: float
    fx_share: float
    secondary_probability: float
    secondary_loss_min: float
    secondary_loss_ml: float
    secondary_loss_max: float
    confidence: Optional[str] = None

    @property
    def lef(self) -> float:
        """Loss Event Frequency = most-likely TEF x Vulnerability."""
        return self.tef_ml * self.vulnerability


@dataclasses.dataclass(frozen=True)
class CascadeRule:
    """Structure + magnitude for one scenario triggering extra events in
    another (ADR-004). `trigger_code`/`affected_code` are Scenario.code
    values, not display names."""

    trigger_code: str
    affected_code: str
    uplift: float
    sequence_number: int


@dataclasses.dataclass(frozen=True)
class DefenceFailure:
    """One control-failure combination that raises Vulnerability for the
    affected scenario(s). `affected_code` is a Scenario.code, or
    ALL_SCENARIOS to apply to every scenario (QUAN-31) — matching
    Control.applies_to_code's existing convention below."""

    name: str
    affected_code: str
    base_probability: float
    vulnerability_uplift: float


@dataclasses.dataclass(frozen=True)
class Control:
    """One security control's cost and effectiveness, for Control ROI.
    `applies_to_code` is a Scenario.code, or ALL_SCENARIOS."""

    name: str
    applies_to_code: str
    cost: float
    current_effectiveness: float
    target_effectiveness: float
