import { Link, useParams } from "react-router-dom";

import { AssessmentSubNav } from "../components/AssessmentSubNav";
import { SecurityInvestmentsPanel } from "../components/SecurityInvestmentsPanel";

/**
 * QUAN-54: Page dedicated to managing cybersecurity investments associated
 * with an Assessment. Provides the trustworthy cost/investment ledger required
 * for future Programme Value calculations.
 */
export function AssessmentInvestmentsPage() {
  const { id } = useParams<{ id: string }>();

  if (!id) {
    return null;
  }

  return (
    <div>
      <AssessmentSubNav />
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs uppercase tracking-wider text-gold">Assessment</span>
            <span className="font-mono text-xs text-slate-400">{id}</span>
          </div>
          <h1 className="mt-1 text-xl font-semibold text-white">Cybersecurity Investment Ledger</h1>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to={`/assessments/${id}/review`}
            className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Assessment Review
          </Link>
          <Link
            to={`/assessments/${id}/investment-analysis`}
            className="rounded-md border border-accent/40 bg-accent/10 px-3 py-1.5 text-xs font-medium text-accent hover:bg-accent/20"
          >
            What-If Analysis
          </Link>
          <Link
            to={`/assessments/${id}/results`}
            className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-accent/90"
          >
            Simulation Results
          </Link>
        </div>
      </div>

      <SecurityInvestmentsPanel assessmentId={id} />
    </div>
  );
}
