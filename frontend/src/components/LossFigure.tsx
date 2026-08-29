/**
 * QUAN-44: renders exactly one modelled loss figure (EAL mean/median,
 * p95, p99), applying ADR-010's mandatory labeling requirement -- quoted
 * there, not paraphrased from memory:
 *
 *   "every loss figure the MVP's Reporting stage displays (Expected
 *   Annual Loss, P95, P99, scenario-level losses) MUST be explicitly
 *   labeled as gross of insurance -- e.g. 'Expected Annual Loss (before
 *   insurance recovery): N39.8bn' -- never presented as a bare number
 *   that could be read as net exposure."
 *
 * The "(before insurance recovery)" qualifier is part of the LABEL
 * text itself, not a separate footnote -- every LossFigure everywhere
 * on the page carries it, including per-scenario figures (ADR-010 names
 * "scenario-level losses" explicitly, not just the headline EAL). The
 * caption below each figure states plainly what a modelled mean/
 * percentile actually means, same "this is a modelled result, not a
 * real-world measurement or a guarantee" register QUAN-14's
 * ResidualExposureFraction.tsx already established for Residual
 * Exposure Fraction -- this page must not reintroduce a bare-number
 * "risk score" framing QUAN-14 explicitly banned.
 */

export type LossFigureKind = "mean" | "median" | "p95" | "p99";

const LABELS: Record<LossFigureKind, string> = {
  mean: "Expected Annual Loss (before insurance recovery)",
  median: "Median Annual Loss (before insurance recovery)",
  p95: "95th percentile loss (before insurance recovery)",
  p99: "99th percentile loss (before insurance recovery)",
};

const CAPTIONS: Record<LossFigureKind, string> = {
  mean: "A modelled average across simulated years — not a prediction of what will actually happen.",
  median: "The middle outcome across simulated years — half of simulated years were lower, half higher.",
  p95: "In the simulated years, losses stayed at or below this figure in 95 out of 100.",
  p99: "In the simulated years, losses stayed at or below this figure in 99 out of 100.",
};

export function formatNaira(value: number): string {
  return new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency: "NGN",
    maximumFractionDigits: 0,
    minimumFractionDigits: 0,
  }).format(value);
}

export function LossFigure({ kind, value }: { kind: LossFigureKind; value: number }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wide text-slate-500">{LABELS[kind]}</div>
      <div className="mt-1 font-mono text-lg text-slate-100">{formatNaira(value)}</div>
      <p className="mt-1 text-xs text-slate-400">{CAPTIONS[kind]}</p>
    </div>
  );
}
