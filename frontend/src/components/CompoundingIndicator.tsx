/**
 * QUAN-14 Phase 5: three-tier compounding-risk indicator, per the
 * threshold decided earlier this session (applied exactly, not
 * re-derived):
 *
 *   "Informational (no visual alarm, just shown): 2+ contributing
 *   rules on one parameter -- this is just normal display. Warning:
 *   residual_exposure_fraction <= 0.25 (>=75% combined reduction) OR
 *   4+ contributing rules, whichever triggers first. Prominent/
 *   critical: residual_exposure_fraction <= 0.10 (>=90% reduction).
 *   Wording: 'This calibration reflects the combined multiplicative
 *   effect of N controls. Multiplicative compounding is a modelling
 *   assumption and may overstate combined benefit where controls have
 *   overlapping effects.' Never 'this calibration is wrong.'"
 *
 * Tier precedence: highest applicable tier wins (Critical > Warning >
 * Informational > none). This is presentation-only classification of
 * values the API already returned -- residual_exposure_fraction and
 * contributing_rules.length are used exactly as supplied, never
 * recalculated or re-derived.
 */

function compoundingSentence(contributingRuleCount: number): string {
  return `This calibration reflects the combined multiplicative effect of ${contributingRuleCount} controls. Multiplicative compounding is a modelling assumption and may overstate combined benefit where controls have overlapping effects.`;
}

export function CompoundingIndicator({
  residualExposureFraction,
  contributingRuleCount,
}: {
  residualExposureFraction: number;
  contributingRuleCount: number;
}) {
  if (residualExposureFraction <= 0.1) {
    return (
      <div className="mt-2 rounded-md border-l-4 border-gold bg-gold/10 px-3 py-2 text-xs text-slate-200">
        <p className="font-medium text-gold">Compounding note (high impact)</p>
        <p className="mt-1">{compoundingSentence(contributingRuleCount)}</p>
      </div>
    );
  }

  if (residualExposureFraction <= 0.25 || contributingRuleCount >= 4) {
    return (
      <div className="mt-2 border-l-2 border-gold/60 pl-3 text-xs text-slate-300">
        <p className="font-medium text-gold/90">Compounding note</p>
        <p className="mt-1">{compoundingSentence(contributingRuleCount)}</p>
      </div>
    );
  }

  if (contributingRuleCount >= 2) {
    return (
      <p className="mt-2 text-xs text-slate-400">
        Combined effect of {contributingRuleCount} contributing controls.
      </p>
    );
  }

  return null;
}
