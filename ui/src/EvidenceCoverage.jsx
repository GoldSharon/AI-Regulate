function CoverageBar({ label, count, total }) {
  const measured = Number.isInteger(count) && Number.isInteger(total) && total > 0;
  const percent = measured ? Math.round(100 * count / total) : null;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-2">
        <dt className="text-sm font-medium">{label}</dt>
        <dd className="text-right text-sm font-semibold tabular-nums">
          {measured ? <>{percent}% <span className="font-normal text-muted">({count}/{total})</span></> : <span className="font-normal text-muted">Not assessed</span>}
        </dd>
      {measured && <dd aria-hidden="true" className="col-span-2 mt-1.5 h-2 overflow-hidden rounded-full bg-paper ring-1 ring-inset ring-line">
        <div className="h-full rounded-full bg-plum" style={{ width: `${percent}%` }} />
      </dd>}
    </div>
  );
}

export function EvidenceCoverage({ stats }) {
  const duties = stats && (stats.inventoried || !stats.cases) ? stats.duties : null;
  return (
    <section className="panel p-5" aria-labelledby="evidence-coverage-title">
      <h2 id="evidence-coverage-title" className="text-lg font-semibold">Obligations &amp; evidence</h2>
      <dl className="mt-5 space-y-5">
        <CoverageBar label="Duties mapped" count={stats?.mapped} total={duties} />
        <CoverageBar label="Citation coverage" count={stats?.verified} total={stats?.findings} />
        <CoverageBar label="Findings scored" count={stats?.scored} total={stats?.findings} />
      </dl>
      <details className="mt-5 border-t border-line">
        <summary className="w-fit py-3 text-sm font-medium text-plum">Measurement details</summary>
        <dl className="space-y-2 text-xs text-muted">
          <div><dt className="inline font-semibold">Extracted obligations: </dt><dd className="inline">{duties ?? 'Not assessed'}{stats && ` · ${stats.inventoried}/${stats.cases} cases have a clause inventory.`}</dd></div>
          <div><dt className="inline font-semibold">Mean advisory score: </dt><dd className="inline">{stats?.confidence != null ? `${Math.round(stats.confidence * 100)}% across ${stats.scored} scored findings.` : 'Not assessed.'}</dd></div>
        </dl>
      </details>
    </section>
  );
}
