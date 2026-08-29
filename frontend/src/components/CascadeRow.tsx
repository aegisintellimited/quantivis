/**
 * QUAN-14 Phase 5: renders one cascade relationship, names already
 * resolved by ScenarioRelationships from the calibration's own
 * scenarios list -- no new fetch, no invented data. Row format matches
 * docs/adr/ADR-004-cascade-correlation-split.md's own example
 * ("Ransomware -> Core Banking Outage: typical uplift range 0.3-0.5")
 * exactly. uplift is shown as the raw value the API returned -- no
 * outcome interpretation (e.g. "increases likelihood by X%") is added;
 * that belongs to the simulation engine, not this presentation layer.
 */
export function CascadeRow({ triggerName, affectedName, uplift }: { triggerName: string; affectedName: string; uplift: number }) {
  return (
    <li className="flex flex-wrap items-baseline gap-x-2 text-sm text-slate-300">
      <span>{triggerName}</span>
      <span className="text-slate-600" aria-hidden="true">
        →
      </span>
      <span>{affectedName}</span>
      <span className="text-slate-500">
        uplift <span className="font-mono text-slate-300">{uplift}</span>
      </span>
    </li>
  );
}
