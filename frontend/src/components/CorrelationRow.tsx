/**
 * QUAN-14 Phase 5: renders one correlation relationship, names already
 * resolved by ScenarioRelationships from the calibration's own
 * scenarios list. coefficient is the raw value the API returned -- not
 * interpreted as a probability or any other derived meaning.
 */
export function CorrelationRow({
  scenarioAName,
  scenarioBName,
  coefficient,
}: {
  scenarioAName: string;
  scenarioBName: string;
  coefficient: number;
}) {
  return (
    <li className="flex flex-wrap items-baseline gap-x-2 text-sm text-slate-300">
      <span>{scenarioAName}</span>
      <span className="text-slate-600" aria-hidden="true">
        &amp;
      </span>
      <span>{scenarioBName}</span>
      <span className="text-slate-500">
        coefficient <span className="font-mono text-slate-300">{coefficient}</span>
      </span>
    </li>
  );
}
