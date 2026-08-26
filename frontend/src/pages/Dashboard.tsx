import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { currentUser } = useAuth();
  const membership = currentUser?.memberships?.[0];

  return (
    <div>
      <h1 className="text-2xl font-semibold text-white">
        Welcome{currentUser?.user.full_name ? `, ${currentUser.user.full_name}` : ""}
      </h1>
      <p className="mt-1 text-sm text-slate-400">
        {membership?.organisation.name} &middot; signed in as {membership?.role.replace("_", " ")}
      </p>

      <div className="mt-8 rounded-xl border border-white/5 bg-surface-card p-6 shadow-card">
        <div className="font-mono text-xs tracking-widest text-gold">MILESTONE 1</div>
        <p className="mt-2 text-sm text-slate-300">
          Project scaffolding and authentication are live. Expected Annual Loss, P95,
          risk heat map and control ROI cards land here once the assessment flow
          (Milestone 3) and engine integration (Milestone 4) are built.
        </p>
      </div>
    </div>
  );
}
