import { useState } from "react";
import { ProspectiveCostSource } from "../../api/investmentAnalysis";
import { ControlOut, MaturityLevel } from "../../api/questionnaire";

export interface ProposalItemState {
  control_code: string;
  control_name: string;
  current_maturity_level: MaturityLevel | null;
  proposed_maturity_level: MaturityLevel;
  include_capex: boolean;
  capex_amount: string;
  amortisation_years: number | string;
  capex_source_type: ProspectiveCostSource;
  capex_source_reference: string;
  capex_override_reason: string;
  include_opex: boolean;
  opex_amount: string;
  opex_source_type: ProspectiveCostSource;
  opex_source_reference: string;
  opex_override_reason: string;
  currency: string;
}

export interface ProposalBuilderProps {
  availableControls: ControlOut[];
  proposedControls: ProposalItemState[];
  onProposedControlsChange: (items: ProposalItemState[]) => void;
  onEvaluate: () => void;
  isEvaluating: boolean;
  evaluationError?: string | null;
}

const MATURITY_LEVELS: MaturityLevel[] = [
  "not_implemented",
  "basic",
  "intermediate",
  "advanced",
];

const MATURITY_LABELS: Record<MaturityLevel, string> = {
  not_implemented: "Not Implemented",
  basic: "Basic",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

/**
 * QUAN-65 Slice 65.4: Interactive Proposal Builder & What-If Workspace.
 *
 * Allows executives and analysts to:
 * - Select candidate controls from the pinned Knowledge Base
 * - Adjust proposed target maturity grades
 * - Enter candidate CAPEX & OPEX costs with first-class provenance tracking
 * - Trigger synchronous QUAN-64 evaluation on explicit user action
 *
 * Epistemic & Architectural Guardrails:
 * - Proposal state is strictly transient and client-side (Rule 5).
 * - Single-control and portfolio use the exact same representation and API (Rule 4).
 * - Evaluation occurs ONLY on explicit user button click, never on keystroke (Rule 18).
 * - First-class candidate cost and provenance entry (Rule 10).
 */
export function ProposalBuilder({
  availableControls,
  proposedControls,
  onProposedControlsChange,
  onEvaluate,
  isEvaluating,
  evaluationError,
}: ProposalBuilderProps) {
  const [selectedControlToAdd, setSelectedControlToAdd] = useState<string>("");

  const proposedCodes = new Set(proposedControls.map((p) => p.control_code));
  const unselectedControls = availableControls.filter((c) => !proposedCodes.has(c.code));

  const handleAddControl = (code: string) => {
    if (!code) return;
    const ctrl = availableControls.find((c) => c.code === code);
    if (!ctrl) return;

    // Suggest default target maturity (one step above current or advanced)
    let defaultTarget: MaturityLevel = "advanced";
    if (ctrl.current_maturity_level === "not_implemented") {
      defaultTarget = "basic";
    } else if (ctrl.current_maturity_level === "basic") {
      defaultTarget = "intermediate";
    } else if (ctrl.current_maturity_level === "intermediate") {
      defaultTarget = "advanced";
    }

    const newItem: ProposalItemState = {
      control_code: ctrl.code,
      control_name: ctrl.name,
      current_maturity_level: ctrl.current_maturity_level,
      proposed_maturity_level: defaultTarget,
      include_capex: true,
      capex_amount: "",
      amortisation_years: "",
      capex_source_type: "CUSTOMER_OVERRIDE",
      capex_source_reference: "",
      capex_override_reason: "",
      include_opex: false,
      opex_amount: "",
      opex_source_type: "CUSTOMER_OVERRIDE",
      opex_source_reference: "",
      opex_override_reason: "",
      currency: "NGN",
    };

    onProposedControlsChange([...proposedControls, newItem]);
    setSelectedControlToAdd("");
  };

  const handleRemoveControl = (code: string) => {
    onProposedControlsChange(proposedControls.filter((p) => p.control_code !== code));
  };

  const handleUpdateItem = (code: string, updates: Partial<ProposalItemState>) => {
    onProposedControlsChange(
      proposedControls.map((item) =>
        item.control_code === code ? { ...item, ...updates } : item
      )
    );
  };

  const isProposalEmpty = proposedControls.length === 0;
  const isSingleControl = proposedControls.length === 1;

  return (
    <div className="space-y-6 rounded-xl border border-white/10 bg-surface-card p-6 shadow-card" data-testid="proposal-builder">
      {/* Title & Scope */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/5 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-lg font-semibold text-white">Interactive Proposal Builder</h3>
            <span className="rounded bg-accent/20 px-2 py-0.5 text-xs font-semibold text-accent" data-testid="proposal-mode-badge">
              {isProposalEmpty
                ? "No Controls Selected"
                : isSingleControl
                ? "Single-Control Screening"
                : `Portfolio Analysis (${proposedControls.length} Controls)`}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Configure proposed control maturity improvements and candidate investments to evaluate prospective risk reduction.
          </p>
        </div>

        {/* Add Control Selector */}
        {unselectedControls.length > 0 && (
          <div className="flex items-center gap-2">
            <select
              value={selectedControlToAdd}
              onChange={(e) => setSelectedControlToAdd(e.target.value)}
              className="rounded-md border border-white/10 bg-surface-raised px-3 py-1.5 text-xs text-slate-200 focus:border-accent focus:outline-none"
              data-testid="select-add-control"
            >
              <option value="">-- Add candidate control --</option>
              {unselectedControls.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name} ({c.code})
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!selectedControlToAdd}
              onClick={() => handleAddControl(selectedControlToAdd)}
              className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white transition-opacity hover:bg-accent/80 disabled:opacity-40"
              data-testid="btn-add-control"
            >
              Add Control
            </button>
          </div>
        )}
      </div>

      {/* Empty State */}
      {isProposalEmpty && (
        <div className="rounded-lg border border-dashed border-white/10 bg-surface-raised/40 p-8 text-center" data-testid="empty-proposal-state">
          <div className="mx-auto max-w-sm">
            <p className="text-sm font-medium text-slate-300">No candidate controls configured</p>
            <p className="mt-1 text-xs text-slate-400">
              Select one or more controls from the dropdown above to model target maturity grades and prospective investments.
            </p>
          </div>
        </div>
      )}

      {/* Proposed Controls List */}
      {!isProposalEmpty && (
        <div className="space-y-4" data-testid="proposed-controls-list">
          {proposedControls.map((item, index) => (
            <div
              key={item.control_code}
              className="rounded-lg border border-white/10 bg-surface-raised p-4 transition-all"
              data-testid={`proposed-control-${item.control_code}`}
            >
              {/* Header */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/5 pb-3">
                <div className="flex items-center gap-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-navy-light text-[10px] font-mono text-slate-400">
                    {index + 1}
                  </span>
                  <h4 className="text-sm font-semibold text-white">{item.control_name}</h4>
                  <span className="font-mono text-xs text-slate-400">({item.control_code})</span>
                </div>
                <button
                  type="button"
                  onClick={() => handleRemoveControl(item.control_code)}
                  className="rounded px-2 py-1 text-xs text-rose-400 hover:bg-rose-500/10 transition-colors"
                  data-testid={`btn-remove-${item.control_code}`}
                >
                  Remove
                </button>
              </div>

              {/* Grid Configuration: Maturity & Costs */}
              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
                {/* Maturity Transition */}
                <div className="space-y-2 lg:col-span-4 border-r border-white/5 pr-4">
                  <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                    Target Maturity
                  </div>
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <span>Current:</span>
                    <span className="font-mono text-slate-200">
                      {item.current_maturity_level
                        ? MATURITY_LABELS[item.current_maturity_level]
                        : "Not assessed"}
                    </span>
                    <span>→</span>
                  </div>

                  <select
                    value={item.proposed_maturity_level}
                    onChange={(e) =>
                      handleUpdateItem(item.control_code, {
                        proposed_maturity_level: e.target.value as MaturityLevel,
                      })
                    }
                    className="w-full rounded-md border border-white/10 bg-navy-light px-3 py-1.5 text-xs font-medium text-slate-100 focus:border-accent focus:outline-none"
                    data-testid={`select-maturity-${item.control_code}`}
                  >
                    {MATURITY_LEVELS.map((lvl) => (
                      <option key={lvl} value={lvl}>
                        Proposed: {MATURITY_LABELS[lvl]}
                      </option>
                    ))}
                  </select>

                  <div className="mt-2 rounded bg-navy/60 p-2 text-[11px] text-slate-400">
                    Benchmark: <span className="text-amber-400/90 font-medium">Unavailable (KB v1)</span>
                    <p className="mt-0.5 text-[10px] text-slate-500">
                      Provide candidate override costs below.
                    </p>
                  </div>
                </div>

                {/* Candidate Expenditure & Provenance */}
                <div className="space-y-3 lg:col-span-8">
                  <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
                    Candidate Investment Specification
                  </div>

                  {/* CAPEX Input Row */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 items-end">
                    <div className="sm:col-span-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs text-slate-300 font-medium">
                          Candidate CAPEX (₦)
                        </label>
                        <label className="flex items-center gap-1.5 text-[11px] text-slate-400 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={item.include_capex}
                            onChange={(e) =>
                              handleUpdateItem(item.control_code, {
                                include_capex: e.target.checked,
                              })
                            }
                            className="rounded border-white/20 bg-navy-light text-accent focus:ring-0"
                          />
                          <span>Include CAPEX</span>
                        </label>
                      </div>
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="e.g. 10000000"
                        disabled={!item.include_capex}
                        value={item.capex_amount}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            capex_amount: e.target.value,
                          })
                        }
                        className="mt-1 w-full rounded-md border border-white/10 bg-navy-light px-3 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-600 focus:border-accent focus:outline-none disabled:opacity-40"
                        data-testid={`input-capex-${item.control_code}`}
                      />
                    </div>

                    <div>
                      <label className="text-xs text-slate-300 font-medium">
                        Amortisation (Years)
                      </label>
                      <input
                        type="number"
                        min="1"
                        step="1"
                        disabled={!item.include_capex}
                        placeholder="e.g. 3"
                        value={item.amortisation_years}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            amortisation_years: e.target.value,
                          })
                        }
                        className="mt-1 w-full rounded-md border border-white/10 bg-navy-light px-3 py-1.5 font-mono text-xs text-slate-100 focus:border-accent focus:outline-none disabled:opacity-40"
                        data-testid={`input-amortisation-${item.control_code}`}
                      />
                    </div>
                  </div>

                  {/* OPEX Input Row */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 items-end">
                    <div className="sm:col-span-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs text-slate-300 font-medium">
                          Candidate Annual OPEX (₦)
                        </label>
                        <label className="flex items-center gap-1.5 text-[11px] text-slate-400 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={item.include_opex}
                            onChange={(e) =>
                              handleUpdateItem(item.control_code, {
                                include_opex: e.target.checked,
                              })
                            }
                            className="rounded border-white/20 bg-navy-light text-accent focus:ring-0"
                          />
                          <span>Include OPEX</span>
                        </label>
                      </div>
                      <input
                        type="number"
                        min="0"
                        step="any"
                        placeholder="e.g. 2500000"
                        disabled={!item.include_opex}
                        value={item.opex_amount}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            opex_amount: e.target.value,
                          })
                        }
                        className="mt-1 w-full rounded-md border border-white/10 bg-navy-light px-3 py-1.5 font-mono text-xs text-slate-100 placeholder-slate-600 focus:border-accent focus:outline-none disabled:opacity-40"
                        data-testid={`input-opex-${item.control_code}`}
                      />
                    </div>

                    <div>
                      <label className="text-xs text-slate-300 font-medium">
                        Cost Provenance
                      </label>
                      <select
                        value={item.capex_source_type}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            capex_source_type: e.target.value as ProspectiveCostSource,
                            opex_source_type: e.target.value as ProspectiveCostSource,
                          })
                        }
                        className="mt-1 w-full rounded-md border border-white/10 bg-navy-light px-2 py-1.5 text-xs text-slate-200 focus:border-accent focus:outline-none"
                        data-testid={`select-provenance-${item.control_code}`}
                      >
                        <option value="CUSTOMER_OVERRIDE">Customer Override</option>
                        <option value="VENDOR_QUOTE">Vendor Quote</option>
                        <option value="HISTORICAL_REFERENCE">Historical Reference</option>
                      </select>
                    </div>
                  </div>

                  {/* Provenance Metadata (Reference & Reason) */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 pt-1 border-t border-white/5">
                    <div>
                      <label className="text-[11px] text-slate-400">
                        Document / Quote Reference (optional)
                      </label>
                      <input
                        type="text"
                        placeholder="e.g. Quote #10492"
                        value={item.capex_source_reference}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            capex_source_reference: e.target.value,
                            opex_source_reference: e.target.value,
                          })
                        }
                        className="mt-1 w-full rounded border border-white/10 bg-navy-light px-2.5 py-1 text-xs text-slate-200 placeholder-slate-600 focus:border-accent focus:outline-none"
                        data-testid={`input-reference-${item.control_code}`}
                      />
                    </div>
                    <div>
                      <label className="text-[11px] text-slate-400">
                        Business Rationale (optional)
                      </label>
                      <input
                        type="text"
                        placeholder="e.g. Enterprise discount applied"
                        value={item.capex_override_reason}
                        onChange={(e) =>
                          handleUpdateItem(item.control_code, {
                            capex_override_reason: e.target.value,
                            opex_override_reason: e.target.value,
                          })
                        }
                        className="mt-1 w-full rounded border border-white/10 bg-navy-light px-2.5 py-1 text-xs text-slate-200 placeholder-slate-600 focus:border-accent focus:outline-none"
                        data-testid={`input-reason-${item.control_code}`}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Evaluation Action Footer */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/5 pt-4">
        <div className="text-xs text-slate-400">
          {!isProposalEmpty && (
            <span>
              Evaluation executes a deterministic 10,000-trial Monte Carlo simulation against the approved assessment.
            </span>
          )}
        </div>

        <button
          type="button"
          disabled={isProposalEmpty || isEvaluating}
          onClick={onEvaluate}
          className="rounded-lg bg-accent px-6 py-2.5 text-sm font-semibold text-white shadow-lg transition-all hover:bg-accent/90 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-2"
          data-testid="btn-evaluate-proposal"
        >
          {isEvaluating ? (
            <>
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent inline-block" />
              <span>Evaluating Monte Carlo Simulation...</span>
            </>
          ) : (
            <span>Evaluate Proposal</span>
          )}
        </button>
      </div>

      {/* Evaluation Error Banner */}
      {evaluationError && (
        <div
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300"
          data-testid="evaluation-error-banner"
        >
          <div className="flex items-start gap-2">
            <span className="font-bold text-rose-400 uppercase tracking-wider text-[10px] mt-0.5">
              Evaluation Error:
            </span>
            <p className="leading-relaxed">{evaluationError}</p>
          </div>
        </div>
      )}
    </div>
  );
}
