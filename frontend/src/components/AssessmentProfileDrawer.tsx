import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  fetchAssessmentDetail,
  updateAssessment,
  type AssessmentUpdateIn,
} from "../api/assessments";
import { classifyApiError } from "../api/errors";
import { ErrorState, LoadingState } from "./QueryState";

interface AssessmentProfileDrawerProps {
  assessmentId: string;
  isOpen: boolean;
  onClose: () => void;
}

export function AssessmentProfileDrawer({
  assessmentId,
  isOpen,
  onClose,
}: AssessmentProfileDrawerProps) {
  const queryClient = useQueryClient();

  const { data, isLoading, error } = useQuery({
    queryKey: ["assessmentDetail", assessmentId],
    queryFn: () => fetchAssessmentDetail(assessmentId),
    enabled: isOpen && Boolean(assessmentId),
  });

  // Form State
  const [formData, setFormData] = useState<Record<string, any>>({});
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (data) {
      setFormData({
        industry: data.industry ?? "",
        country: data.country ?? "",
        annual_cyber_budget: data.annual_cyber_budget ?? "",
        annual_revenue: data.annual_revenue ?? "",
        employees: data.employees ?? "",
        customer_count: data.customer_count ?? "",
        avg_revenue_per_day: data.avg_revenue_per_day ?? "",
        max_tolerable_outage_hours: data.max_tolerable_outage_hours ?? "",
        business_units: data.business_units ?? "",
        cloud_providers: data.cloud_providers ?? "",
        critical_applications: data.critical_applications ?? "",
        critical_third_parties: data.critical_third_parties ?? "",
        regulatory_frameworks: data.regulatory_frameworks ?? "",
      });
      setErrorMessage(null);
    }
  }, [data]);

  const mutation = useMutation({
    mutationFn: (payload: AssessmentUpdateIn) => updateAssessment(assessmentId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["assessmentDetail", assessmentId], updated);
      queryClient.invalidateQueries({ queryKey: ["assessment", assessmentId] });
      queryClient.invalidateQueries({ queryKey: ["assessmentDetail", assessmentId] });
      queryClient.invalidateQueries({ queryKey: ["programmeValue", assessmentId] });
      queryClient.invalidateQueries({ queryKey: ["investmentAnalysis", assessmentId] });
      queryClient.invalidateQueries({ queryKey: ["executiveExport", assessmentId] });
      onClose();
    },
    onError: (err: any) => {
      const detail = err.response?.data?.detail;
      setErrorMessage(typeof detail === "string" ? detail : "Failed to update profile.");
    },
  });

  if (!isOpen) return null;

  const isApproved = data?.status === "approved";

  function handleChange(field: keyof AssessmentUpdateIn, value: any) {
    setFormData((prev) => ({ ...prev, [field]: value }));
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);

    // Build partial update payload with numeric conversion
    const payload: AssessmentUpdateIn = {};

    // Group A (Annual cyber budget)
    if (formData.annual_cyber_budget !== undefined) {
      const raw = String(formData.annual_cyber_budget).trim();
      payload.annual_cyber_budget = raw === "" ? null : Number(raw);
    }

    // Group B (Operational Scale) - only submit if not approved
    if (!isApproved) {
      if (formData.annual_revenue !== undefined) {
        const raw = String(formData.annual_revenue).trim();
        payload.annual_revenue = raw === "" ? null : Number(raw);
      }
      if (formData.employees !== undefined) {
        const raw = String(formData.employees).trim();
        payload.employees = raw === "" ? null : parseInt(raw, 10);
      }
      if (formData.customer_count !== undefined) {
        const raw = String(formData.customer_count).trim();
        payload.customer_count = raw === "" ? null : parseInt(raw, 10);
      }
      if (formData.avg_revenue_per_day !== undefined) {
        const raw = String(formData.avg_revenue_per_day).trim();
        payload.avg_revenue_per_day = raw === "" ? null : Number(raw);
      }
      if (formData.max_tolerable_outage_hours !== undefined) {
        const raw = String(formData.max_tolerable_outage_hours).trim();
        payload.max_tolerable_outage_hours = raw === "" ? null : Number(raw);
      }
    }

    // Group C (Informational Metadata)
    if (formData.industry !== undefined) payload.industry = formData.industry || null;
    if (formData.country !== undefined) payload.country = formData.country || null;
    if (formData.business_units !== undefined) payload.business_units = formData.business_units || null;
    if (formData.cloud_providers !== undefined) payload.cloud_providers = formData.cloud_providers || null;
    if (formData.critical_applications !== undefined) payload.critical_applications = formData.critical_applications || null;
    if (formData.critical_third_parties !== undefined) payload.critical_third_parties = formData.critical_third_parties || null;
    if (formData.regulatory_frameworks !== undefined) payload.regulatory_frameworks = formData.regulatory_frameworks || null;

    mutation.mutate(payload);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-drawer-title"
      className="fixed inset-0 z-50 overflow-hidden bg-black/60 backdrop-blur-sm flex justify-end transition-opacity"
    >
      <div className="w-full max-w-2xl bg-surface-card border-l border-white/10 shadow-2xl flex flex-col h-full animate-slide-in">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/10 px-6 py-4">
          <div>
            <h2 id="profile-drawer-title" className="text-lg font-semibold text-white">
              Assessment Profile &amp; Cyber Budget
            </h2>
            <p className="text-xs text-slate-400">
              Manage operational scale, context metadata, and annual cyber budget headroom constraint.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="rounded-md p-1.5 text-slate-400 hover:bg-navy-light hover:text-white"
          >
            ✕
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {isLoading && <LoadingState />}
          {error && <ErrorState error={classifyApiError(error)} />}

          {errorMessage && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
              {errorMessage}
            </div>
          )}

          {data && (
            <form id="assessment-profile-form" onSubmit={handleSubmit} className="space-y-6">
              {/* GROUP A: ANNUAL CYBER BUDGET */}
              <div className="rounded-xl border border-gold/30 bg-gold/5 p-5">
                <div className="flex items-center justify-between">
                  <label htmlFor="annual_cyber_budget" className="text-sm font-semibold text-gold">
                    Annual Cyber Budget (NGN)
                  </label>
                  <span className="rounded bg-gold/20 px-2 py-0.5 text-[10px] font-semibold text-gold uppercase">
                    Financial Planning Constraint
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-300">
                  Defines the organisation's approved annual expenditure ceiling. Used dynamically for Remaining Budget Headroom and investment surplus/deficit. Editable at all times without invalidating calibration or approval.
                </p>
                <div className="mt-3">
                  <input
                    id="annual_cyber_budget"
                    type="number"
                    step="any"
                    min="0"
                    placeholder="e.g. 500000000"
                    value={formData.annual_cyber_budget ?? ""}
                    onChange={(e) => handleChange("annual_cyber_budget", e.target.value)}
                    className="w-full rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-sm text-white focus:border-gold focus:outline-none focus:ring-1 focus:ring-gold"
                  />
                </div>
              </div>

              {/* GROUP B: OPERATIONAL SCALE */}
              <div className="rounded-xl border border-white/10 bg-surface-raised p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-white">Operational Scale Assumptions</h3>
                    <p className="text-xs text-slate-400">
                      Core denominator and scale metrics for quantitative loss modelling.
                    </p>
                  </div>
                  {isApproved ? (
                    <span className="flex items-center gap-1 rounded bg-amber-500/20 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
                      🔒 Locked after Approval
                    </span>
                  ) : (
                    <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                      Editable ({data.status.toUpperCase()})
                    </span>
                  )}
                </div>

                {isApproved && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                    Approved operational scale assumptions are locked to prevent analytical state drift. Changes to scale on an approved assessment require a formal recalibration review.
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="annual_revenue" className="block text-xs font-medium text-slate-300">
                      Annual Revenue (NGN)
                    </label>
                    <input
                      id="annual_revenue"
                      type="number"
                      step="any"
                      min="0"
                      disabled={isApproved}
                      value={formData.annual_revenue ?? ""}
                      onChange={(e) => handleChange("annual_revenue", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div>
                    <label htmlFor="avg_revenue_per_day" className="block text-xs font-medium text-slate-300">
                      Avg Revenue / Day (NGN)
                    </label>
                    <input
                      id="avg_revenue_per_day"
                      type="number"
                      step="any"
                      min="0"
                      disabled={isApproved}
                      value={formData.avg_revenue_per_day ?? ""}
                      onChange={(e) => handleChange("avg_revenue_per_day", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div>
                    <label htmlFor="employees" className="block text-xs font-medium text-slate-300">
                      Employees (FTE)
                    </label>
                    <input
                      id="employees"
                      type="number"
                      min="1"
                      disabled={isApproved}
                      value={formData.employees ?? ""}
                      onChange={(e) => handleChange("employees", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div>
                    <label htmlFor="customer_count" className="block text-xs font-medium text-slate-300">
                      Customer Count
                    </label>
                    <input
                      id="customer_count"
                      type="number"
                      min="0"
                      disabled={isApproved}
                      value={formData.customer_count ?? ""}
                      onChange={(e) => handleChange("customer_count", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="max_tolerable_outage_hours" className="block text-xs font-medium text-slate-300">
                      Max Tolerable Outage (Hours)
                    </label>
                    <input
                      id="max_tolerable_outage_hours"
                      type="number"
                      step="any"
                      min="0"
                      disabled={isApproved}
                      value={formData.max_tolerable_outage_hours ?? ""}
                      onChange={(e) => handleChange("max_tolerable_outage_hours", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white disabled:opacity-50 disabled:cursor-not-allowed focus:border-accent focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              {/* GROUP C: INFORMATIONAL METADATA */}
              <div className="rounded-xl border border-white/10 bg-surface-raised p-5 space-y-4">
                <div>
                  <h3 className="text-sm font-semibold text-white">Context &amp; Architecture Metadata</h3>
                  <p className="text-xs text-slate-400">
                    Descriptive organisation scope. Editable in all assessment states.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label htmlFor="industry" className="block text-xs font-medium text-slate-300">
                      Industry
                    </label>
                    <input
                      id="industry"
                      type="text"
                      maxLength={255}
                      value={formData.industry ?? ""}
                      onChange={(e) => handleChange("industry", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div>
                    <label htmlFor="country" className="block text-xs font-medium text-slate-300">
                      Country
                    </label>
                    <input
                      id="country"
                      type="text"
                      maxLength={255}
                      value={formData.country ?? ""}
                      onChange={(e) => handleChange("country", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="business_units" className="block text-xs font-medium text-slate-300">
                      Business Units
                    </label>
                    <input
                      id="business_units"
                      type="text"
                      placeholder="e.g. Retail Banking, Corporate Treasury, Payments"
                      value={formData.business_units ?? ""}
                      onChange={(e) => handleChange("business_units", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="cloud_providers" className="block text-xs font-medium text-slate-300">
                      Cloud Providers &amp; Infrastructure
                    </label>
                    <input
                      id="cloud_providers"
                      type="text"
                      placeholder="e.g. AWS (eu-west-1), Microsoft Azure, On-premise DC"
                      value={formData.cloud_providers ?? ""}
                      onChange={(e) => handleChange("cloud_providers", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="critical_applications" className="block text-xs font-medium text-slate-300">
                      Critical Applications
                    </label>
                    <input
                      id="critical_applications"
                      type="text"
                      placeholder="e.g. Core Banking Platform, Mobile App Gateway, SWIFT"
                      value={formData.critical_applications ?? ""}
                      onChange={(e) => handleChange("critical_applications", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="critical_third_parties" className="block text-xs font-medium text-slate-300">
                      Critical Third Parties &amp; Vendors
                    </label>
                    <input
                      id="critical_third_parties"
                      type="text"
                      placeholder="e.g. National Switch, Telco SMS Gateway, Cloudflare"
                      value={formData.critical_third_parties ?? ""}
                      onChange={(e) => handleChange("critical_third_parties", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label htmlFor="regulatory_frameworks" className="block text-xs font-medium text-slate-300">
                      Applicable Regulatory Frameworks
                    </label>
                    <input
                      id="regulatory_frameworks"
                      type="text"
                      placeholder="e.g. CBN Cyber Guidelines, NDPR, PCI-DSS, ISO 27001"
                      value={formData.regulatory_frameworks ?? ""}
                      onChange={(e) => handleChange("regulatory_frameworks", e.target.value)}
                      className="mt-1 w-full rounded-lg border border-white/10 bg-surface px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              {/* Review Signoff Metadata Context */}
              {data.reviewed_at && (
                <div className="rounded-lg border border-white/5 bg-surface p-4 text-xs text-slate-400 space-y-1">
                  <div className="font-medium text-slate-300">Latest Review Signoff Context</div>
                  <div>Reviewed by: {data.reviewed_by_name ?? "Governance Reviewer"}</div>
                  <div>Reviewed at: {new Date(data.reviewed_at).toLocaleString()}</div>
                </div>
              )}
            </form>
          )}
        </div>

        {/* Footer */}
        <div className="border-t border-white/10 px-6 py-4 flex items-center justify-end gap-3 bg-surface">
          <button
            type="button"
            onClick={onClose}
            disabled={mutation.isPending}
            className="rounded-lg border border-white/10 px-4 py-2 text-sm font-medium text-slate-300 hover:bg-navy-light disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="assessment-profile-form"
            disabled={mutation.isPending || isLoading}
            className="rounded-lg bg-accent px-5 py-2 text-sm font-semibold text-white shadow hover:bg-accent/90 disabled:opacity-50 flex items-center gap-2"
          >
            {mutation.isPending ? "Saving..." : "Save Changes"}
          </button>
        </div>
      </div>
    </div>
  );
}
