"""
The core Monte Carlo simulation, ported from
legacy-engine/cyber_loss_monte_carlo_finalv5.py's run_simulation() (QUAN-3),
with no numeric changes. Cascade-rule application delegates to
quantivis_core.cascades (ADR-005); correlated-shock sampling delegates to
quantivis_core.correlation (ADR-005); defence-failure application delegates
to quantivis_core.defence_failures — given the same module-boundary
treatment as cascades.py once it turned out this exact logic had already
hidden a real bug (QUAN-31). The main per-scenario loss loop (business
interruption, FX adjustment, severity shock) stays inline — it wasn't part
of the reviewed module-boundary decision, and it's a much more tightly
coupled block; this pass doesn't invent a new boundary for it without a
concrete reason to.
"""
from __future__ import annotations

import numpy as np

from quantivis_core.cascades import apply_cascade_rules
from quantivis_core.correlation import draw_correlated_shocks
from quantivis_core.defence_failures import apply_defence_failures
from quantivis_core.sampling import pert_sample
from quantivis_core.types import BusinessInterruption, CascadeRule, DefenceFailure, Scenario, SimulationResult


def run_simulation(
    scenarios: list[Scenario],
    fx_min,
    fx_ml,
    fx_max,
    base_fx,
    n_trials: int,
    seed: int | None = None,
    reg_multiplier: float = 1.0,
    correlation_matrix: np.ndarray | None = None,
    cascade_rules: list[CascadeRule] | None = None,
    business_interruption: dict[str, BusinessInterruption] | None = None,
    stress_multiplier: float = 1.0,
    defence_failures: list[DefenceFailure] | None = None,
    rng: np.random.Generator | None = None,
) -> SimulationResult:
    if rng is None:
        rng = np.random.default_rng(seed)
    cascade_rules = cascade_rules or []
    defence_failures = defence_failures or []
    business_interruption = business_interruption or {}

    fx_draws = pert_sample(rng, fx_min, fx_ml, fx_max, n_trials)
    fx_base_multiplier = fx_draws / base_fx

    n_scen = len(scenarios)

    shock_multipliers = np.ones((n_trials, n_scen))
    correlation_matrix_repaired = False
    if correlation_matrix is not None and n_scen > 1:
        shock_multipliers, correlation_matrix_repaired = draw_correlated_shocks(
            rng, correlation_matrix, n_trials, n_scen
        )

    events_by_scenario = np.zeros((n_trials, n_scen), dtype=int)
    for i, s in enumerate(scenarios):
        lam = max(s.lef, 0.0) * stress_multiplier * shock_multipliers[:, i]
        events_by_scenario[:, i] = rng.poisson(lam=np.maximum(lam, 0.0))

    events_by_scenario = apply_cascade_rules(
        rng, scenarios, cascade_rules, events_by_scenario, stress_multiplier=stress_multiplier
    )

    defence_failure_effects = apply_defence_failures(rng, scenarios, defence_failures, n_trials)

    per_scenario_losses: dict[str, np.ndarray] = {}
    per_scenario_secondary: dict[str, np.ndarray] = {}

    for i, s in enumerate(scenarios):
        events = events_by_scenario[:, i]
        max_events = int(events.max()) if n_trials > 0 else 0
        scenario_loss = np.zeros(n_trials)
        secondary_only = np.zeros(n_trials)

        vuln_uplift = defence_failure_effects[:, i]

        if max_events > 0:
            primary_draws = pert_sample(
                rng, s.primary_loss_min, s.primary_loss_ml, s.primary_loss_max, (n_trials, max_events)
            ) * stress_multiplier

            if np.any(vuln_uplift > 0):
                uplift_factor = 1.0 + vuln_uplift[:, np.newaxis]
                primary_draws = primary_draws * uplift_factor

            bi = business_interruption.get(s.code)
            if bi is not None:
                if bi.expanded:
                    resp_sample = pert_sample(rng, bi.resp_min, bi.resp_ml, bi.resp_max, (n_trials, max_events))
                    daily_sample = pert_sample(rng, bi.daily_min, bi.daily_ml, bi.daily_max, (n_trials, max_events))
                    days_sample = pert_sample(rng, bi.days_min, bi.days_ml, bi.days_max, (n_trials, max_events))
                    total_primary_component = resp_sample + daily_sample * days_sample + primary_draws
                else:
                    total_primary_component = bi.resp_ml + bi.daily_ml * bi.days_ml + primary_draws
            else:
                total_primary_component = primary_draws

            p50_primary = float(np.median(total_primary_component)) if total_primary_component.size else 1.0
            p50_primary = max(p50_primary, 1e-9)
            severity_scalar = np.clip(total_primary_component / p50_primary, 0.0, 3.0)
            base_fxshare = float(s.fx_share)
            adjusted_fxshare = np.minimum(base_fxshare * (1 + (severity_scalar - 1) * 0.5), 0.95)
            adjusted_fxshare = np.maximum(adjusted_fxshare, 0.0)

            fx_exposed = total_primary_component * adjusted_fxshare
            fx_non_exposed = total_primary_component * (1 - adjusted_fxshare)
            adjusted_primary = fx_non_exposed + fx_exposed * fx_base_multiplier[:, None]

            event_mask = np.arange(max_events)[None, :] < events[:, None]
            primary_total = np.where(event_mask, adjusted_primary, 0.0).sum(axis=1)

            secondary_trigger = rng.random((n_trials, max_events)) < s.secondary_probability
            secondary_draws = pert_sample(
                rng, s.secondary_loss_min, s.secondary_loss_ml, s.secondary_loss_max, (n_trials, max_events)
            ) * stress_multiplier * reg_multiplier
            secondary_total = np.where(event_mask & secondary_trigger, secondary_draws, 0.0).sum(axis=1)

            # Apply the correlated shock as a SEVERITY multiplier too, not just
            # an event-FREQUENCY effect. At the LEF magnitudes typical of this
            # model, most trials produce zero events for any given scenario,
            # leaving too little variance for a frequency-only correlation to
            # express itself in. A systemic bad year plausibly means both
            # "more incidents" AND "the incidents that do happen are worse" —
            # this is the second half of that, dampened to half-strength
            # (rather than the full [0.2, 3.0] shock) since it layers on top
            # of the frequency effect already present in `events`. Applied to
            # primary and secondary totals SEPARATELY, before combining, so
            # per_scenario_secondary stays internally consistent with
            # total_loss.
            if correlation_matrix is not None and n_scen > 1:
                severity_shock = np.clip(1.0 + 0.5 * (shock_multipliers[:, i] - 1.0), 0.1, 2.5)
                primary_total = primary_total * severity_shock
                secondary_total = secondary_total * severity_shock

            scenario_loss = primary_total + secondary_total
            secondary_only = secondary_total

        per_scenario_losses[s.code] = scenario_loss
        per_scenario_secondary[s.code] = secondary_only

    total_loss = np.sum(list(per_scenario_losses.values()), axis=0) if per_scenario_losses else np.zeros(n_trials)

    return SimulationResult(
        total_loss=total_loss,
        fx_draws=fx_draws,
        events_by_scenario=events_by_scenario,
        per_scenario_losses=per_scenario_losses,
        per_scenario_secondary=per_scenario_secondary,
        correlation_matrix_repaired=correlation_matrix_repaired,
    )
