import { useState } from "react";

import type { ContributingRuleOut } from "../api/assessments";
import { AnswerSourceBadge } from "./AnswerSourceBadge";
import { BasisBadge } from "./BasisBadge";

const MATURITY_LABELS: Record<string, string> = {
  basic: "Basic",
  intermediate: "Intermediate",
  advanced: "Advanced",
  not_implemented: "Not Implemented",
};

/**
 * QUAN-14 Phase 4: the auditable core (control_code, maturity_level,
 * adjustment_value, both badges) is always visible -- never behind the
 * expand toggle. rationale/source_citation are collapsed by default but
 * the toggle button itself is a permanent, always-rendered signal that
 * evidence exists -- nothing here is hidden-with-no-indication.
 */
export function ContributingRule({ rule }: { rule: ContributingRuleOut }) {
  const [expanded, setExpanded] = useState(false);
  const maturityLabel = MATURITY_LABELS[rule.maturity_level] ?? rule.maturity_level;

  return (
    <li className="rounded-md border border-white/5 bg-surface-card/50 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-slate-200">{rule.control_code}</span>
        <span className="text-xs text-slate-400">{maturityLabel}</span>
        <span className="font-mono text-xs text-slate-300">x{rule.adjustment_value}</span>
        <AnswerSourceBadge answerSource={rule.answer_source} />
        <BasisBadge basis={rule.basis} />
      </div>

      <button
        type="button"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
        className="mt-2 text-xs text-accent hover:underline"
      >
        {expanded ? "Hide rationale & source" : "Show rationale & source"}
      </button>

      {expanded && (
        <div className="mt-2 text-xs text-slate-400">
          <p>{rule.rationale}</p>
          <p className="mt-1 font-mono text-slate-500">{rule.source_citation}</p>
        </div>
      )}
    </li>
  );
}
