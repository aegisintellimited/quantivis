import { useEffect, useRef, useState } from "react";
import {
  calculateAnnualisedInvestment,
  getElapsedDays,
  type CostType,
  type InvestmentCategory,
  type SecurityInvestmentCreateIn,
  type SecurityInvestmentOut,
} from "../api/investments";
import { formatCompactCurrency, formatCurrency } from "../api/investmentAnalysis";

const CATEGORY_LABELS: Record<InvestmentCategory, string> = {
  product_licence: "Product Licence",
  internal_headcount: "Internal Headcount",
  mssp: "MSSP / Managed SOC",
  professional_services: "Professional Services / Audit",
  infrastructure: "Security Infrastructure",
};

interface InvestmentDialogProps {
  open: boolean;
  initialData?: SecurityInvestmentOut | null;
  onSave: (payload: SecurityInvestmentCreateIn) => Promise<void>;
  onClose: () => void;
  isSaving: boolean;
  serverError?: string | null;
}

export function InvestmentDialog({
  open,
  initialData,
  onSave,
  onClose,
  isSaving,
  serverError,
}: InvestmentDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  const [name, setName] = useState("");
  const [category, setCategory] = useState<InvestmentCategory>("product_licence");
  const [costType, setCostType] = useState<CostType>("OPEX");
  const [amount, setAmount] = useState<string>("");
  const [currency, setCurrency] = useState("NGN");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [amortisationYears, setAmortisationYears] = useState<string>("3");
  const [controlCode, setControlCode] = useState("");
  const [isReferenceCost, setIsReferenceCost] = useState(false);
  const [notes, setNotes] = useState("");
  const [clientError, setClientError] = useState<string | null>(null);

  const parsedAmt = parseFloat(amount);
  const isAmountValid = !isNaN(parsedAmt) && parsedAmt > 0;
  const elapsedDays = getElapsedDays(periodStart, periodEnd);
  const isOpexShortPeriod =
    costType === "OPEX" && elapsedDays !== null && elapsedDays > 0 && elapsedDays < 90;

  const annualisedPreview = isAmountValid
    ? calculateAnnualisedInvestment({
        cost_type: costType,
        amount: parsedAmt,
        period_start: periodStart,
        period_end: periodEnd,
        amortisation_years: parseInt(amortisationYears, 10),
      })
    : null;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    if (initialData) {
      setName(initialData.name);
      setCategory(initialData.category);
      setCostType(initialData.cost_type);
      setAmount(initialData.amount.toString());
      setCurrency(initialData.currency);
      setPeriodStart(initialData.period_start);
      setPeriodEnd(initialData.period_end || "");
      setAmortisationYears(initialData.amortisation_years ? initialData.amortisation_years.toString() : "3");
      setControlCode(initialData.control_code || "");
      setIsReferenceCost(initialData.is_reference_cost);
      setNotes(initialData.notes || "");
    } else {
      setName("");
      setCategory("product_licence");
      setCostType("OPEX");
      setAmount("");
      setCurrency("NGN");
      setPeriodStart("");
      setPeriodEnd("");
      setAmortisationYears("3");
      setControlCode("");
      setIsReferenceCost(false);
      setNotes("");
    }
    setClientError(null);
  }, [initialData, open]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setClientError(null);

    const parsedAmount = parseFloat(amount);
    if (isNaN(parsedAmount) || parsedAmount <= 0) {
      setClientError("Amount must be a positive number.");
      return;
    }

    const trimmedCurrency = currency.trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(trimmedCurrency)) {
      setClientError("Currency must be a 3-letter ISO code (e.g. NGN, USD).");
      return;
    }

    if (!periodStart) {
      setClientError("Period start date is required.");
      return;
    }

    if (costType === "OPEX") {
      if (!periodEnd) {
        setClientError("Period end date is required for OPEX investments.");
        return;
      }
      if (periodEnd <= periodStart) {
        setClientError("Period end date must be strictly after period start date.");
        return;
      }
    } else if (costType === "CAPEX") {
      const parsedAmort = parseInt(amortisationYears, 10);
      if (isNaN(parsedAmort) || parsedAmort < 1) {
        setClientError("Amortisation years must be at least 1 for CAPEX.");
        return;
      }
      if (periodEnd && periodEnd < periodStart) {
        setClientError("Period end date cannot be before period start date.");
        return;
      }
    }

    const payload: SecurityInvestmentCreateIn = {
      name: name.trim(),
      category,
      cost_type: costType,
      amount: parsedAmount,
      currency: trimmedCurrency,
      period_start: periodStart,
      period_end: periodEnd || null,
      amortisation_years: costType === "CAPEX" ? parseInt(amortisationYears, 10) : null,
      control_code: controlCode.trim() || null,
      is_reference_cost: isReferenceCost,
      notes: notes.trim() || null,
    };

    try {
      await onSave(payload);
    } catch (err: any) {
      // serverError handled via prop
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="w-full max-w-lg rounded-xl border border-white/10 bg-surface-card p-6 text-slate-100 shadow-card backdrop:bg-black/60"
      onCancel={(e) => {
        if (isSaving) e.preventDefault();
        else onClose();
      }}
    >
      <div className="flex items-baseline justify-between border-b border-white/10 pb-3">
        <h2 className="text-lg font-semibold text-white">
          {initialData ? "Edit Security Investment" : "Add Security Investment"}
        </h2>
        <span className="text-xs uppercase tracking-wider text-slate-400">QUAN-54</span>
      </div>

      {(clientError || serverError) && (
        <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs text-rose-300">
          {clientError || serverError}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4 text-sm">
        {/* Name */}
        <div>
          <label htmlFor="investment_name" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
            Investment Name *
          </label>
          <input
            id="investment_name"
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Enterprise EDR Subscription, SOC Headcount"
            className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white placeholder-slate-500 focus:border-accent focus:outline-none"
          />
        </div>

        {/* Category & Cost Type */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="investment_category" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Category *
            </label>
            <select
              id="investment_category"
              value={category}
              onChange={(e) => setCategory(e.target.value as InvestmentCategory)}
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white focus:border-accent focus:outline-none"
            >
              {(Object.keys(CATEGORY_LABELS) as InvestmentCategory[]).map((cat) => (
                <option key={cat} value={cat}>
                  {CATEGORY_LABELS[cat]}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Cost Type *
            </label>
            <div className="mt-2 flex items-center gap-4">
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="radio"
                  name="cost_type"
                  value="OPEX"
                  checked={costType === "OPEX"}
                  onChange={() => setCostType("OPEX")}
                  className="text-accent"
                />
                OPEX (Recurring)
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="radio"
                  name="cost_type"
                  value="CAPEX"
                  checked={costType === "CAPEX"}
                  onChange={() => setCostType("CAPEX")}
                  className="text-accent"
                />
                CAPEX (One-time)
              </label>
            </div>
          </div>
        </div>

        {/* Amount & Currency */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <label htmlFor="investment_amount" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Amount *
            </label>
            <input
              id="investment_amount"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="e.g. 50000000"
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 font-mono text-white placeholder-slate-500 focus:border-accent focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="investment_currency" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Currency *
            </label>
            <input
              id="investment_currency"
              type="text"
              maxLength={3}
              required
              value={currency}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              placeholder="NGN"
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 font-mono text-white uppercase placeholder-slate-500 focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        {/* Period Dates & Amortisation */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="investment_period_start" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Period Start *
            </label>
            <input
              id="investment_period_start"
              type="date"
              required
              value={periodStart}
              onChange={(e) => setPeriodStart(e.target.value)}
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white focus:border-accent focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="investment_period_end" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              {costType === "OPEX" ? "Period End *" : "Period End (Optional)"}
            </label>
            <input
              id="investment_period_end"
              type="date"
              required={costType === "OPEX"}
              value={periodEnd}
              onChange={(e) => setPeriodEnd(e.target.value)}
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white focus:border-accent focus:outline-none"
            />
          </div>
        </div>

        {costType === "CAPEX" && (
          <div>
            <label htmlFor="investment_amortisation_years" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Amortisation Horizon (Years) *
            </label>
            <input
              id="investment_amortisation_years"
              type="number"
              min="1"
              max="50"
              required
              value={amortisationYears}
              onChange={(e) => setAmortisationYears(e.target.value)}
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white focus:border-accent focus:outline-none"
            />
            <p className="mt-1 text-xs text-slate-500">
              Useful life across which capital investment is amortised for Programme Value.
            </p>
          </div>
        )}

        {/* Live Annualised Calculation Preview & Short-Period Transparency */}
        {annualisedPreview !== null && (
          <div className="rounded-lg border border-sky-500/30 bg-sky-950/30 p-3.5 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-sky-300">
                Annualised Run-Rate Calculation Preview
              </span>
              <span className="font-mono text-sm font-bold text-white">
                {formatCurrency(annualisedPreview, currency, { showCents: true })} / yr
                {formatCompactCurrency(annualisedPreview, currency) && (
                  <span className="ml-1 text-xs text-sky-400 font-normal">
                    ({formatCompactCurrency(annualisedPreview, currency)}/yr)
                  </span>
                )}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-slate-300 pt-1.5 border-t border-sky-500/20">
              <div>
                <span className="text-slate-400 block">Nominal Spend:</span>
                <span className="font-mono text-white font-medium">
                  {formatCurrency(parsedAmt, currency, { showCents: true })}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">
                  {costType === "OPEX" ? "Expenditure Period:" : "Useful Life:"}
                </span>
                <span className="font-mono text-white font-medium">
                  {costType === "OPEX" ? `${elapsedDays} days` : `${amortisationYears} years`}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">Methodology:</span>
                <span className="text-slate-300">
                  {costType === "OPEX" ? "365.25-day run-rate" : "Straight-line amortisation"}
                </span>
              </div>
            </div>

            {isOpexShortPeriod && (
              <div className="rounded-md border border-amber-500/50 bg-amber-500/15 p-2.5 text-amber-200 mt-2">
                <div className="font-semibold flex items-center gap-1.5 text-amber-300">
                  <span>⚠️</span> Short investment period (&lt; 90 days)
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-amber-100">
                  This expenditure period is <strong>{elapsedDays} days</strong>. Quantivis will annualise the amount to estimate an annual run-rate (365.25-day convention) for Programme Value comparisons. This {formatCurrency(parsedAmt, currency)} spend will be evaluated as an annual run-rate of approximately <strong>{formatCompactCurrency(annualisedPreview, currency)}/yr</strong> ({formatCurrency(annualisedPreview, currency)}/yr).
                </p>
              </div>
            )}
          </div>
        )}

        {/* Control Code & Reference Cost */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="investment_control_code" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
              Control Code (Optional)
            </label>
            <input
              id="investment_control_code"
              type="text"
              value={controlCode}
              onChange={(e) => setControlCode(e.target.value.toLowerCase())}
              placeholder="e.g. mfa, edr, pam"
              className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 font-mono text-white placeholder-slate-500 focus:border-accent focus:outline-none"
            />
          </div>

          <div className="flex items-center pt-5">
            <label htmlFor="investment_is_reference" className="flex items-center gap-2 text-xs text-slate-300">
              <input
                id="investment_is_reference"
                type="checkbox"
                checked={isReferenceCost}
                onChange={(e) => setIsReferenceCost(e.target.checked)}
                className="rounded border-white/10 text-accent"
              />
              Reference / Benchmark Cost
            </label>
          </div>
        </div>

        {/* Notes */}
        <div>
          <label htmlFor="investment_notes" className="block text-xs font-medium uppercase tracking-wide text-slate-400">
            Notes / Vendor Details (Optional)
          </label>
          <textarea
            id="investment_notes"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Contract reference, vendor name, or estimation basis"
            className="mt-1 w-full rounded-md border border-white/10 bg-surface-raised px-3 py-2 text-white placeholder-slate-500 focus:border-accent focus:outline-none"
          />
        </div>

        {/* Action Buttons */}
        <div className="mt-2 flex justify-end gap-3 border-t border-white/10 pt-4">
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="rounded-md border border-white/10 px-4 py-2 text-sm font-medium text-slate-300 hover:bg-navy-light disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSaving}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {isSaving ? "Saving…" : initialData ? "Update Investment" : "Add Investment"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
