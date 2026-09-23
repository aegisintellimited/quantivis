import { useState } from "react";

interface InfoTooltipProps {
  title?: string;
  text: string;
}

export function InfoTooltip({ title, text }: InfoTooltipProps) {
  const [isVisible, setIsVisible] = useState(false);

  return (
    <span className="relative inline-flex items-center ml-1 align-baseline">
      <button
        type="button"
        aria-label={title ? `Help for ${title}` : "Help explanation"}
        aria-expanded={isVisible}
        onClick={(e) => {
          e.preventDefault();
          setIsVisible((prev) => !prev);
        }}
        onMouseEnter={() => setIsVisible(true)}
        onMouseLeave={() => setIsVisible(false)}
        onFocus={() => setIsVisible(true)}
        onBlur={() => setIsVisible(false)}
        className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-slate-500/40 bg-surface-raised text-[10px] font-semibold text-slate-400 hover:border-gold hover:text-gold focus:outline-none focus:ring-1 focus:ring-gold"
      >
        ?
      </button>

      {isVisible && (
        <span
          role="tooltip"
          className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 z-50 w-64 rounded-lg border border-white/10 bg-slate-900/95 p-2.5 text-left text-xs font-normal text-slate-200 shadow-xl backdrop-blur pointer-events-none"
        >
          {title && (
            <span className="block font-semibold text-white mb-1 border-b border-white/10 pb-0.5">
              {title}
            </span>
          )}
          <span className="block leading-relaxed text-[11px] text-slate-300">
            {text}
          </span>
        </span>
      )}
    </span>
  );
}
