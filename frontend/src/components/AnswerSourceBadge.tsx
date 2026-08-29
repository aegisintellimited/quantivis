/**
 * QUAN-14 Phase 4: per the approved decision from the original Review
 * Gate architecture investigation (quoted verbatim, not paraphrased):
 * "Use a neutral badge with icon + text... It must be clearly
 * different from an explicit-answer badge. It must NOT be red/alarm
 * styled and must never imply that the organisation made a claim it
 * did not make." Both states use identical styling -- only the icon
 * and text differ -- so neither reads as more alarming than the other.
 */

const LABELS: Record<string, string> = {
  explicit: "Answered",
  defaulted_unanswered: "Not answered (defaulted)",
};

const ICONS: Record<string, string> = {
  explicit: "✓",
  defaulted_unanswered: "–",
};

export function AnswerSourceBadge({ answerSource }: { answerSource: string }) {
  const label = LABELS[answerSource] ?? answerSource;
  const icon = ICONS[answerSource] ?? "";

  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-white/5 px-2 py-0.5 text-xs text-slate-300">
      <span aria-hidden="true">{icon}</span>
      {label}
    </span>
  );
}
