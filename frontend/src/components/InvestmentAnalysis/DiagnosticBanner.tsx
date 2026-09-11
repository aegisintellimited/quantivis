import { MissingCostDiagnostic } from "../../api/investmentAnalysis";

interface DiagnosticBannerProps {
  missingControls: MissingCostDiagnostic[];
  statusReason?: string | null;
  onFocusControl?: (controlCode: string) => void;
}

/**
 * QUAN-65 Slice 65.5: Diagnostic Banner & Incomplete Cost Experience.
 *
 * Renders explicit diagnostic feedback when candidate cost data is missing:
 * - Highlights controls lacking CAPEX/OPEX benchmarks or overrides
 * - Reassures user that risk reduction is already simulated
 * - Preserves null for financial decision metrics (never substitutes zero)
 * - Provides immediate remediation guidance to enter candidate costs
 *
 * Epistemic & Policy Guardrails:
 * - Never fabricates zero costs (Rule 6).
 * - Leaves Net Benefit and Cost Effectiveness unavailable until costs are provided.
 */
export function DiagnosticBanner({
  missingControls,
  statusReason,
  onFocusControl,
}: DiagnosticBannerProps) {
  if (!missingControls || missingControls.length === 0) {
    return null;
  }

  return (
    <div
      className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-6 shadow-card space-y-4"
      data-testid="diagnostic-banner"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-amber-500/10 pb-3">
        <div className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/20 text-xs font-bold text-amber-400">
            !
          </span>
          <h3 className="text-base font-semibold text-amber-200">
            Decision Incomplete — Cost Data Required
          </h3>
        </div>
        <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-300">
          {missingControls.length} Control(s) Pending Cost
        </span>
      </div>

      <p className="text-xs text-slate-300 leading-relaxed">
        {statusReason ||
          "Estimated Financial Risk Reduction and projected future risk have been calculated above. However, executive decision synthesis (Modelled Net Benefit, Cost Effectiveness, and Budget Surplus/Deficit) remains unavailable until candidate investment costs are specified."}
      </p>

      {/* Missing Controls Breakdown */}
      <div className="space-y-2 pt-1">
        <div className="text-xs uppercase tracking-wider text-amber-300 font-semibold">
          Controls Requiring Cost Inputs:
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {missingControls.map((ctrl) => (
            <div
              key={ctrl.control_code}
              className="rounded-lg border border-white/5 bg-surface-raised p-3 flex items-start justify-between gap-3"
              data-testid={`missing-cost-${ctrl.control_code}`}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-1.5">
                  <span className="font-semibold text-white text-xs">
                    {ctrl.control_name || ctrl.control_code}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">
                    ({ctrl.control_code})
                  </span>
                </div>
                <div className="text-[11px] text-slate-400">
                  {ctrl.diagnostic_reason}
                </div>
                <div className="flex items-center gap-2 text-[10px] text-amber-300/80">
                  {ctrl.missing_capex && <span>• Missing CAPEX</span>}
                  {ctrl.missing_opex && <span>• Missing OPEX</span>}
                </div>
              </div>

              {onFocusControl && (
                <button
                  type="button"
                  onClick={() => onFocusControl(ctrl.control_code)}
                  className="shrink-0 rounded bg-amber-500/20 px-2 py-1 text-[11px] font-medium text-amber-200 hover:bg-amber-500/30 transition-colors"
                  data-testid={`btn-remedy-${ctrl.control_code}`}
                >
                  Enter Cost
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="rounded bg-navy/60 p-3 text-xs text-slate-400">
        <strong className="text-slate-200">Remediation:</strong> Under Knowledge Base v1, control cost benchmarks are unavailable. Use the candidate cost fields in the Proposal Builder above to enter your estimated CAPEX and/or OPEX overrides, then re-evaluate.
      </div>
    </div>
  );
}
