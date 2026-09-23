import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { classifyApiError, queryRetryPolicy } from "../api/errors";
import {
  calculateAnnualisedInvestment,
  createInvestment,
  deleteInvestment,
  fetchInvestments,
  getElapsedDays,
  type SecurityInvestmentCreateIn,
  type SecurityInvestmentOut,
  type SecurityInvestmentUpdateIn,
  updateInvestment,
} from "../api/investments";
import { useAuth } from "../context/AuthContext";
import { ConfirmationDialog } from "./ConfirmationDialog";
import { InvestmentDialog } from "./InvestmentDialog";
import { ErrorState, LoadingState } from "./QueryState";

const CATEGORY_LABELS: Record<string, string> = {
  product_licence: "Product Licence",
  internal_headcount: "Internal Headcount",
  mssp: "MSSP / SOC",
  professional_services: "Professional Services",
  infrastructure: "Infrastructure",
};

export function formatCurrencyAmount(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat("en-NG", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
      minimumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toLocaleString()}`;
  }
}

export function SecurityInvestmentsPanel({ assessmentId }: { assessmentId: string }) {
  const { currentUser } = useAuth();
  const queryClient = useQueryClient();

  const userRole = currentUser?.memberships?.[0]?.role;
  const canMutate = userRole === "ciso" || userRole === "administrator";

  const { data: investments, isLoading, error } = useQuery({
    queryKey: ["assessmentInvestments", assessmentId],
    queryFn: () => fetchInvestments(assessmentId),
    enabled: Boolean(assessmentId),
    retry: queryRetryPolicy,
  });

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<SecurityInvestmentOut | null>(null);
  const [itemToDelete, setItemToDelete] = useState<SecurityInvestmentOut | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);

  const saveMutation = useMutation({
    mutationFn: async (payload: SecurityInvestmentCreateIn) => {
      if (editingItem) {
        return updateInvestment(assessmentId, editingItem.id, payload as SecurityInvestmentUpdateIn);
      }
      return createInvestment(assessmentId, payload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assessmentInvestments", assessmentId] });
      setDialogOpen(false);
      setEditingItem(null);
      setServerError(null);
    },
    onError: (err: any) => {
      const classified = classifyApiError(err);
      setServerError(classified.detail || "Failed to save investment.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (investmentId: string) => {
      return deleteInvestment(assessmentId, investmentId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assessmentInvestments", assessmentId] });
      setItemToDelete(null);
    },
    onError: (err: any) => {
      const classified = classifyApiError(err);
      setServerError(classified.detail || "Failed to delete investment.");
    },
  });

  if (isLoading) {
    return <LoadingState />;
  }

  if (error) {
    return <ErrorState error={classifyApiError(error)} />;
  }

  const items = investments || [];

  // Spend aggregation (grouped by currency and spend type)
  const actualNominalSpendByCurrency: Record<string, number> = {};
  const actualAnnualisedSpendByCurrency: Record<string, number> = {};
  const referenceSpendByCurrency: Record<string, number> = {};
  let totalOpexCount = 0;
  let totalCapexCount = 0;
  let shortPeriodCount = 0;

  for (const item of items) {
    if (item.cost_type === "OPEX") {
      totalOpexCount++;
      const days = getElapsedDays(item.period_start, item.period_end);
      if (days !== null && days > 0 && days < 90) {
        shortPeriodCount++;
      }
    } else if (item.cost_type === "CAPEX") {
      totalCapexCount++;
    }

    const curr = item.currency || "NGN";
    const ann = calculateAnnualisedInvestment(item);

    if (item.is_reference_cost) {
      referenceSpendByCurrency[curr] = (referenceSpendByCurrency[curr] || 0) + item.amount;
    } else {
      actualNominalSpendByCurrency[curr] = (actualNominalSpendByCurrency[curr] || 0) + item.amount;
      if (ann !== null) {
        actualAnnualisedSpendByCurrency[curr] =
          (actualAnnualisedSpendByCurrency[curr] || 0) + ann;
      }
    }
  }

  return (
    <div className="rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-white/5 pb-4">
        <div>
          <h2 className="text-lg font-semibold text-white">Security Investments</h2>
          <p className="mt-1 text-xs text-slate-400">
            Assessment-scoped expenditure ledger supporting both actual spend and reference benchmark costs.
          </p>
        </div>

        {canMutate && (
          <button
            type="button"
            onClick={() => {
              setEditingItem(null);
              setServerError(null);
              setDialogOpen(true);
            }}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90"
          >
            + Add Investment
          </button>
        )}
      </div>

      {/* Summary totals */}
      {items.length > 0 && (
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-lg border border-white/5 bg-surface-raised p-4 space-y-2">
            <div className="text-xs uppercase tracking-wide text-slate-400">Verified Actual Spend</div>
            <div>
              <div className="text-[11px] text-slate-400">Nominal Recorded Spend</div>
              <div className="font-mono text-base font-semibold text-slate-100">
                {Object.keys(actualNominalSpendByCurrency).length === 0 ? (
                  "₦0"
                ) : (
                  Object.entries(actualNominalSpendByCurrency).map(([curr, amt]) => (
                    <div key={curr}>{formatCurrencyAmount(amt, curr)}</div>
                  ))
                )}
              </div>
            </div>

            <div className="border-t border-white/5 pt-1.5">
              <div className="text-[11px] font-medium text-sky-400">Annualised Run-Rate</div>
              <div className="font-mono text-lg font-bold text-sky-300">
                {Object.keys(actualAnnualisedSpendByCurrency).length === 0 ? (
                  "₦0 / yr"
                ) : (
                  Object.entries(actualAnnualisedSpendByCurrency).map(([curr, amt]) => (
                    <div key={curr}>{formatCurrencyAmount(amt, curr)} / yr</div>
                  ))
                )}
              </div>
              <p className="mt-0.5 text-[10px] text-slate-500">
                Authoritative run-rate used for Programme Value calculation
              </p>
            </div>
          </div>

          <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
            <div className="text-xs uppercase tracking-wide text-slate-400">Reference / Benchmark Cost</div>
            <div className="mt-1 font-mono text-lg font-medium text-gold">
              {Object.keys(referenceSpendByCurrency).length === 0 ? (
                "—"
              ) : (
                Object.entries(referenceSpendByCurrency).map(([curr, amt]) => (
                  <div key={curr}>{formatCurrencyAmount(amt, curr)}</div>
                ))
              )}
            </div>
            <p className="mt-1 text-xs text-slate-500">Industry reference benchmarks</p>
          </div>

          <div className="rounded-lg border border-white/5 bg-surface-raised p-4">
            <div className="text-xs uppercase tracking-wide text-slate-400">Portfolio Structure</div>
            <div className="mt-1 font-mono text-lg font-medium text-slate-100">
              {totalOpexCount} OPEX &middot; {totalCapexCount} CAPEX
            </div>
            <p className="mt-1 text-xs text-slate-500">
              {items.length} total line items recorded
              {shortPeriodCount > 0 && (
                <span className="block mt-0.5 text-amber-400 text-[11px]">
                  ⚠️ {shortPeriodCount} short-period (&lt;90d) item(s) annualised
                </span>
              )}
            </p>
          </div>
        </div>
      )}

      {/* Investment List */}
      <div className="mt-6">
        {items.length === 0 ? (
          <div className="rounded-lg border border-dashed border-white/10 p-8 text-center text-sm text-slate-400">
            <p className="font-medium text-slate-300">No security investments recorded yet</p>
            <p className="mt-1 text-xs text-slate-500">
              Record cybersecurity software licences, headcount, MSSP, or professional services to measure programme value.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-300">
              <thead className="border-b border-white/10 text-xs uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="pb-3 pr-4">Investment</th>
                  <th className="pb-3 pr-4">Type</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3 pr-4">Period / Amortisation</th>
                  <th className="pb-3 pr-4 text-right">Nominal Amount</th>
                  <th className="pb-3 pr-4 text-right">Annualised Rate</th>
                  {canMutate && <th className="pb-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {items.map((item) => {
                  const ann = calculateAnnualisedInvestment(item);
                  const days = item.cost_type === "OPEX" ? getElapsedDays(item.period_start, item.period_end) : null;
                  return (
                    <tr key={item.id} className="hover:bg-navy-light/40">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-white">{item.name}</div>
                        <div className="mt-0.5 flex items-center gap-2 text-slate-400">
                          <span>{CATEGORY_LABELS[item.category] || item.category}</span>
                          {item.control_code && (
                            <span className="font-mono text-gold">[{item.control_code}]</span>
                          )}
                        </div>
                        {item.notes && <p className="mt-0.5 text-slate-500 italic">{item.notes}</p>}
                      </td>

                      <td className="py-3 pr-4">
                        <span
                          className={`inline-block rounded px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                            item.cost_type === "OPEX"
                              ? "border border-cyan-500/30 bg-cyan-950/40 text-cyan-300"
                              : "border border-indigo-500/30 bg-indigo-950/40 text-indigo-300"
                          }`}
                        >
                          {item.cost_type}
                        </span>
                      </td>

                      <td className="py-3 pr-4">
                        <span
                          className={`inline-block rounded px-2 py-0.5 text-[10px] font-medium ${
                            item.is_reference_cost
                              ? "border border-amber-500/30 bg-amber-950/40 text-amber-300"
                              : "border border-emerald-500/30 bg-emerald-950/40 text-emerald-300"
                          }`}
                        >
                          {item.is_reference_cost ? "Reference Cost" : "Actual Spend"}
                        </span>
                      </td>

                      <td className="py-3 pr-4 font-mono text-slate-400">
                        {item.cost_type === "OPEX" ? (
                          <div>
                            <div>{item.period_start} &rarr; {item.period_end}</div>
                            {days !== null && (
                              <div className="mt-0.5 flex items-center gap-1.5 text-[11px]">
                                <span className="text-slate-500">{days} days</span>
                                {days < 90 && (
                                  <span className="rounded bg-amber-500/20 px-1 py-0.5 border border-amber-500/40 text-[10px] font-semibold text-amber-300">
                                    Short Period
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                        ) : (
                          <div>
                            <div>{item.amortisation_years}y amortisation</div>
                            <div className="mt-0.5 text-[11px] text-slate-500">From {item.period_start}</div>
                          </div>
                        )}
                      </td>

                      <td className="py-3 pr-4 text-right font-mono text-sm text-slate-300">
                        {formatCurrencyAmount(item.amount, item.currency)}
                      </td>

                      <td className="py-3 pr-4 text-right font-mono text-sm font-semibold text-white">
                        {ann !== null ? (
                          <div>
                            <div className="text-sky-300">{formatCurrencyAmount(ann, item.currency)}/yr</div>
                            <div className="text-[10px] text-slate-500 font-normal">Annual run-rate</div>
                          </div>
                        ) : (
                          "—"
                        )}
                      </td>


                    {canMutate && (
                      <td className="py-3 text-right">
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingItem(item);
                              setServerError(null);
                              setDialogOpen(true);
                            }}
                            className="rounded px-2 py-1 text-slate-300 hover:bg-surface-raised hover:text-white"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setItemToDelete(item)}
                            className="rounded px-2 py-1 text-rose-400 hover:bg-rose-950/30 hover:text-rose-300"
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Edit/Create Dialog */}
      <InvestmentDialog
        open={dialogOpen}
        initialData={editingItem}
        onSave={async (payload) => {
          await saveMutation.mutateAsync(payload);
        }}
        onClose={() => {
          setDialogOpen(false);
          setEditingItem(null);
        }}
        isSaving={saveMutation.isPending}
        serverError={serverError}
      />

      {/* Delete Confirmation Dialog */}
      <ConfirmationDialog
        open={Boolean(itemToDelete)}
        title="Delete Security Investment?"
        description={`Are you sure you want to delete "${itemToDelete?.name}" (${itemToDelete ? formatCurrencyAmount(itemToDelete.amount, itemToDelete.currency) : ""})? This cannot be undone.`}
        confirmLabel="Delete Investment"
        onConfirm={() => {
          if (itemToDelete) {
            deleteMutation.mutate(itemToDelete.id);
          }
        }}
        onCancel={() => setItemToDelete(null)}
        isSubmitting={deleteMutation.isPending}
      />
    </div>
  );
}
