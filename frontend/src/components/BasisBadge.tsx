/**
 * QUAN-14 Phase 4: per the approved decision from the original Review
 * Gate architecture investigation (quoted verbatim, not paraphrased):
 * "cited_research and modelling_judgment have equal visual weight...
 * Do not style modelling_judgment as inferior, risky, or
 * warning-colored. The distinction concerns the applicability/evidence
 * basis and must not be represented as a quality ranking." Both states
 * use identical styling -- only the label text differs.
 */

const LABELS: Record<string, string> = {
  cited_research: "Evidence: Cited research",
  modelling_judgment: "Evidence: Quantivis judgment",
};

export function BasisBadge({ basis }: { basis: string }) {
  const label = LABELS[basis] ?? `Evidence: ${basis}`;

  return (
    <span className="inline-flex items-center rounded-md border border-white/10 bg-white/5 px-2 py-0.5 text-xs text-slate-300">
      {label}
    </span>
  );
}
