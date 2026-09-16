import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { register } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function RegisterPage() {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [organisationName, setOrganisationName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const { setToken } = useAuth();
  const navigate = useNavigate();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const token = await register({
        email,
        password,
        full_name: fullName || undefined,
        organisation_name: organisationName,
      });
      setToken(token);
      navigate("/");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Could not create your account.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface px-4 py-8">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <div className="font-mono text-xs tracking-widest text-gold">[ MIN · ML · MAX ]</div>
          <div className="mt-1 text-2xl font-semibold text-white">Quantivis</div>
          <div className="text-sm text-slate-400">Cyber Risk Quantification</div>
        </div>

        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-white/5 bg-surface-card p-6 shadow-card"
        >
          <h1 className="mb-6 text-lg font-semibold text-white">Create your account</h1>

          <label className="mb-1 block text-xs font-medium text-slate-400">Organisation name</label>
          <input
            required
            value={organisationName}
            onChange={(e) => setOrganisationName(e.target.value)}
            className="mb-4 w-full rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-sm text-white"
            placeholder="Gateway Bank"
          />

          <label className="mb-1 block text-xs font-medium text-slate-400">Full name</label>
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mb-4 w-full rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-sm text-white"
            placeholder="Optional"
          />

          <label className="mb-1 block text-xs font-medium text-slate-400">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mb-4 w-full rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-sm text-white"
            placeholder="you@company.com"
          />

          <label className="mb-1 block text-xs font-medium text-slate-400">Password</label>
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mb-2 w-full rounded-lg border border-white/10 bg-surface-raised px-3 py-2 text-sm text-white"
            placeholder="At least 8 characters"
          />

          {error && <p className="mb-4 mt-2 text-sm text-red-400">{error}</p>}

          <button
            type="submit"
            disabled={isSubmitting}
            className="mt-4 w-full rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {isSubmitting ? "Creating account…" : "Create account"}
          </button>

          <p className="mt-4 text-center text-sm text-slate-400">
            Already have an account?{" "}
            <Link to="/login" className="text-accent hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      </div>
    </div>
  );
}
