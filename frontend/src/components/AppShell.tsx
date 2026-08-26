import { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: "◧", enabled: true },
  { to: "/assessment", label: "Assessment", icon: "◫", enabled: false },
  { to: "/results", label: "Results", icon: "◱", enabled: false },
  { to: "/history", label: "History", icon: "◲", enabled: false },
  { to: "/settings", label: "Settings", icon: "◳", enabled: false },
];

function NavContent() {
  return (
    <>
      {NAV_ITEMS.map((item) =>
        item.enabled ? (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-navy-light text-white"
                  : "text-slate-400 hover:bg-navy-light/50 hover:text-slate-100"
              }`
            }
          >
            <span className="text-base leading-none">{item.icon}</span>
            {item.label}
          </NavLink>
        ) : (
          <div
            key={item.to}
            title="Coming in a later milestone"
            className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 cursor-not-allowed"
          >
            <span className="text-base leading-none">{item.icon}</span>
            {item.label}
          </div>
        )
      )}
    </>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { currentUser, logout } = useAuth();
  const membership = currentUser?.memberships?.[0];

  return (
    <div className="min-h-screen bg-surface">
      {/* Desktop sidebar */}
      <aside className="hidden md:flex md:flex-col md:fixed md:inset-y-0 md:w-64 border-r border-white/5 bg-navy px-4 py-6">
        <div className="mb-8 px-2">
          <div className="font-mono text-xs tracking-widest text-gold">[ MIN · ML · MAX ]</div>
          <div className="mt-1 text-lg font-semibold text-white">AEG-8</div>
          <div className="text-xs text-slate-400">Cyber Risk Quantification</div>
        </div>
        <nav className="flex flex-1 flex-col gap-1">
          <NavContent />
        </nav>
        <div className="mt-4 border-t border-white/5 pt-4 px-2">
          <div className="text-sm font-medium text-slate-200 truncate">
            {currentUser?.user.full_name ?? currentUser?.user.email}
          </div>
          {membership && (
            <div className="text-xs text-slate-400">
              {membership.organisation.name} &middot; {membership.role.replace("_", " ")}
            </div>
          )}
          <button
            onClick={logout}
            className="mt-3 w-full rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-light"
          >
            Sign out
          </button>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="md:hidden flex items-center justify-between border-b border-white/5 bg-navy px-4 py-3">
        <div>
          <div className="font-mono text-[10px] tracking-widest text-gold">[ MIN · ML · MAX ]</div>
          <div className="text-base font-semibold text-white">AEG-8</div>
        </div>
        <button
          onClick={logout}
          className="rounded-md border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300"
        >
          Sign out
        </button>
      </header>

      <main className="md:pl-64 pb-20 md:pb-0">
        <div className="mx-auto max-w-5xl px-4 py-8 md:px-8">{children}</div>
      </main>

      {/* Mobile bottom nav */}
      <nav className="md:hidden fixed inset-x-0 bottom-0 flex justify-around border-t border-white/5 bg-navy py-2">
        {NAV_ITEMS.map((item) =>
          item.enabled ? (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium ${
                  isActive ? "text-white" : "text-slate-500"
                }`
              }
            >
              <span className="text-lg leading-none">{item.icon}</span>
              {item.label}
            </NavLink>
          ) : (
            <div
              key={item.to}
              className="flex flex-col items-center gap-0.5 px-3 py-1 text-[11px] font-medium text-slate-700"
            >
              <span className="text-lg leading-none">{item.icon}</span>
              {item.label}
            </div>
          )
        )}
      </nav>
    </div>
  );
}
