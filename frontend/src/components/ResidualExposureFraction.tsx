/**
 * QUAN-14 Phase 3: presents one parameter's Residual Exposure Fraction,
 * per docs/fair_mapping_rules_final_v2.md's Terminology section --
 * quoted there, not paraphrased from memory:
 *
 *   "Every 'Multiplier' value... is a Residual Exposure Fraction: for
 *   one FAIR parameter, on one scenario, the fraction of that
 *   parameter's reference/baseline value that remains after applying
 *   the organisation's control environment."
 *
 *   "For Vulnerability... a Residual Exposure Fraction of 0.25
 *   genuinely does mean '25% -- a real probability, post-adjustment'
 *   -- because Vulnerability was already a probability before any
 *   adjustment."
 *
 *   "For TEF... and Loss Magnitude... a Residual Exposure Fraction of
 *   0.25 does NOT mean '25% probability' or '25% chance' of anything.
 *   It means 'the calibrated value is 25% of the reference value for
 *   that parameter'."
 *
 * The fraction is used exactly as supplied by the API -- never
 * recalculated, never re-derived. `contributingRuleCount` (also taken
 * directly from the API, as `contributing_rules.length`) only decides
 * whether the zero-applicable-controls note below applies -- the actual
 * rule-by-rule evidence list is Phase 4's ContributingRule, rendered by
 * ParameterComparison, not this component.
 */

const VULNERABILITY_CAPTION =
  "for Vulnerability, the calibrated value above is itself a real, post-adjustment probability.";
const RATE_OR_AMOUNT_CAPTION =
  "the proportion of the reference baseline remaining after calibration. Not a probability of anything.";

export function ResidualExposureFraction({
  targetParameter,
  residualExposureFraction,
  contributingRuleCount,
}: {
  targetParameter: string;
  residualExposureFraction: number;
  contributingRuleCount: number;
}) {
  const caption = targetParameter === "vulnerability" ? VULNERABILITY_CAPTION : RATE_OR_AMOUNT_CAPTION;
  // Display-only rounding (to 4 decimal places) -- the underlying value is
  // never altered, recalculated, or re-derived; this only controls how many
  // digits are shown.
  const displayValue = parseFloat(residualExposureFraction.toFixed(4)).toString();

  return (
    <div className="mt-2 text-xs text-slate-400">
      <p>
        Residual Exposure Fraction: <span className="font-mono text-slate-300">{displayValue}</span> — {caption}
      </p>
      {contributingRuleCount === 0 && (
        <p className="mt-1">
          No applicable controls for this parameter — the calibrated value matches the reference baseline.
        </p>
      )}
    </div>
  );
}
