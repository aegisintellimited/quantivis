import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { fetchAssessment } from "../api/assessments";
import { AssessmentProfileDrawer } from "./AssessmentProfileDrawer";

interface AssessmentSubNavProps {
  assessmentId?: string;
}

export function AssessmentSubNav({ assessmentId: propId }: AssessmentSubNavProps) {
  const { id: paramId } = useParams<{ id: string }>();
  const assessmentId = propId || paramId;
  const location = useLocation();
  const [profileDrawerOpen, setProfileDrawerOpen] = useState(false);

  const { data: assessment } = useQuery({
    queryKey: ["assessment", assessmentId],
    queryFn: () => fetchAssessment(assessmentId as string),
    enabled: Boolean(assessmentId),
  });

  if (!assessmentId) return null;

  const status = assessment?.status?.toLowerCase() ?? "draft";
  const isApproved = status === "approved";

  // Status badge styling
  let badgeColor = "border-amber-500/30 bg-amber-500/10 text-amber-400";
  if (status === "approved") {
    badgeColor = "border-emerald-500/30 bg-emerald-500/10 text-emerald-400";
  } else if (status === "calibrated") {
    badgeColor = "border-sky-500/30 bg-sky-500/10 text-sky-400";
  }

  const currentPath = location.pathname;

  const tabs = [
    {
      label: "Questionnaire",
      to: `/assessments/${assessmentId}/questionnaire`,
      enabled: true,
      tooltip: "Answer or view control maturity questions",
    },
    {
      label: "Review Gate",
      to: `/assessments/${assessmentId}/review`,
      enabled: true,
      tooltip: "Review FAIR calibration and approve baseline",
    },
    {
      label: "Results & Value",
      to: `/assessments/${assessmentId}/results`,
      enabled: isApproved,
      tooltip: isApproved
        ? "Loss percentiles and retrospective programme value"
        : "Available after calibration is approved",
    },
    {
      label: "Investments",
      to: `/assessments/${assessmentId}/investments`,
      enabled: isApproved,
      tooltip: isApproved
        ? "Record and manage security investments"
        : "Available after calibration is approved",
    },
    {
      label: "What-If Analysis",
      to: `/assessments/${assessmentId}/investment-analysis`,
      enabled: isApproved,
      tooltip: isApproved
        ? "Simulate future proposed control changes"
        : "Available after calibration is approved",
    },
    {
      label: "Executive Report",
      to: `/assessments/${assessmentId}/executive-summary`,
      enabled: isApproved,
      tooltip: isApproved
        ? "Board-level executive summary and print artifact"
        : "Available after calibration is approved",
    },
  ];

  return (
    <>
      <nav aria-label="Assessment Navigation" className="mb-6 rounded-xl border border-white/5 bg-surface-card p-4 shadow-card">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-white/5 pb-4">
          <div className="flex items-center gap-3">
            <Link
              to="/"
              className="text-xs font-medium text-slate-400 hover:text-white transition-colors"
            >
              &larr; Dashboard
            </Link>
            <span className="text-slate-600">/</span>
            <span className="text-xs font-medium text-slate-300">
              Assessment Workspace
            </span>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${badgeColor}`}
            >
              {status.toUpperCase()}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setProfileDrawerOpen(true)}
              className="flex items-center gap-1.5 rounded-lg border border-gold/30 bg-gold/10 px-3 py-1.5 text-xs font-semibold text-gold hover:bg-gold/20 transition-colors"
            >
              <span>⚙</span> Profile &amp; Cyber Budget
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mt-3 flex items-center gap-1 overflow-x-auto pt-1 no-scrollbar">
          {tabs.map((tab) => {
            const isActive = currentPath.startsWith(tab.to);

            if (!tab.enabled) {
              return (
                <div
                  key={tab.label}
                  title={tab.tooltip}
                  className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-slate-600 cursor-not-allowed whitespace-nowrap"
                >
                  <span>🔒</span>
                  {tab.label}
                </div>
              );
            }

            return (
              <Link
                key={tab.label}
                to={tab.to}
                title={tab.tooltip}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                  isActive
                    ? "bg-accent text-white shadow-sm"
                    : "text-slate-300 hover:bg-navy-light hover:text-white"
                }`}
              >
                {tab.label}
              </Link>
            );
          })}
        </div>
      </nav>

      {/* Profile & Budget Drawer */}
      <AssessmentProfileDrawer
        assessmentId={assessmentId}
        isOpen={profileDrawerOpen}
        onClose={() => setProfileDrawerOpen(false)}
      />
    </>
  );
}
