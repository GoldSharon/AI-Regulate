import { useEffect, useState } from 'react';
import { CaseFile } from './CaseFile.jsx';
import { Notice } from './Workbench.jsx';

export function policyKey() {
  const name = 'clausework.policy-history.key';
  const key = localStorage.getItem(name) || crypto.randomUUID();
  localStorage.setItem(name, key);
  return key;
}

const label = value => String(value).replaceAll('_', ' ');
const format = value => value === undefined ? 'Not present' : typeof value === 'string' ? value : JSON.stringify(value, null, 2);

function changes(left, right, path = '') {
  if (left === right) return [];
  if (left && right && typeof left === 'object' && typeof right === 'object' && Array.isArray(left) === Array.isArray(right)) {
    return [...new Set([...Object.keys(left), ...Object.keys(right)])].flatMap(key =>
      changes(left[key], right[key], Array.isArray(left) ? `${path}[${Number(key) + 1}]` : (path ? `${path}.${key}` : key)));
  }
  return [{ path, left, right }];
}

async function read(base, suffix, query, signal, privateHistory) {
  const response = await fetch(`${base}${suffix}?${new URLSearchParams(query)}`, { cache: 'no-store', signal,
    headers: privateHistory ? { 'X-History-Key': policyKey() } : {} });
  if (!response.ok) throw new Error(response.status === 404 ? 'This version was not found.' : `History unavailable (HTTP ${response.status}).`);
  return response.json();
}

function StoredData({ value }) {
  return <pre className="break-data whitespace-pre-wrap font-mono text-xs leading-relaxed">{format(value)}</pre>;
}

export function VersionHistory({ base, source = '', caseId = '', initial = '', privateHistory = false }) {
  const [entries, setEntries] = useState([]);
  const [selected, select] = useState(initial);
  const [compare, setCompare] = useState('');
  const [before, setBefore] = useState('');
  const [refresh, reload] = useState(0);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [result, setResult] = useState(null);
  const [more, setMore] = useState(false);
  const recordKey = `${selected}:${compare}:${refresh}`;
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setListError('');
    read(base, '', { ...(source && { source }), ...(before && { before }) }, controller.signal, privateHistory)
      .then(rows => {
        if (controller.signal.aborted) return;
        setEntries(current => before ? [...current, ...rows] : rows);
        setMore(rows.length === 50 && rows.at(-1).version > 1);
        if (!before && rows.length) select(current => current || String(rows[0].version));
      }).catch(error => { if (!controller.signal.aborted) setListError(error.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [base, source, before, refresh, privateHistory]);
  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    const get = number => read(base, `/${encodeURIComponent(number)}`, source ? { source } : {}, controller.signal, privateHistory);
    Promise.all([get(selected), compare ? get(compare) : null]).then(([entry, older]) => {
      if (!controller.signal.aborted) setResult({ key: recordKey, entry, older });
    }).catch(error => { if (!controller.signal.aborted) setResult({ key: recordKey, error: error.message }); });
    return () => controller.abort();
  }, [base, source, selected, compare, recordKey, privateHistory]);
  const active = result?.key === recordKey ? result : null;
  const entry = active?.entry;
  const snapshot = entry?.snapshot;
  const other = [...new Set([...entries.map(row => row.version), ...(Number(selected) > 1 ? [Number(selected) - 1] : [])])]
    .filter(version => version < Number(selected)).sort((left, right) => right-left);
  const diff = active?.older ? changes(active.older.snapshot, snapshot) : null;
  return <div className="space-y-4"><section className="panel p-5 sm:p-6" aria-label="Version history">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="section-tag">Read-only archive</p><h2 className="mt-2 text-xl font-semibold">Version history</h2></div>
      <div className="flex flex-wrap gap-2">{caseId && <a href={`#case/${caseId}`} className="btn-light">Back to live case</a>}
        <button className="btn-light" disabled={loading} onClick={() => { setBefore(''); reload(value => value+1); }}>Reload history</button></div></div>
    <p className="mt-2 text-sm text-muted">{privateHistory ? 'Answers and approved citations from this browser. Question text is not retained.' : 'Opening a saved version does not change the current record.'}</p>
    {listError && <Notice warning>{listError}</Notice>}
    {loading && <p role="status" className="mt-3 text-sm">Loading version list…</p>}
    {!loading && !entries.length && !listError && <p className="mt-3 text-sm">No versions recorded yet.</p>}
    {entries.length > 0 && <div className="mt-4 grid gap-3 sm:grid-cols-2">
      <label className="label">Saved version<select className="field mt-1" value={selected} onChange={event => { select(event.target.value); setCompare(''); }}>
        {selected && !entries.some(row => String(row.version) === selected) && <option value={selected}>v{selected} · linked version</option>}
        {entries.map(row => <option key={row.version} value={row.version}>v{row.version} · {label(row.event)} · {new Date(row.recorded_at).toLocaleString()}</option>)}
      </select></label>
      <label className="label">Compare with<select className="field mt-1" value={compare} onChange={event => setCompare(event.target.value)}>
        <option value="">No comparison</option>{other.map(version => <option key={version} value={version}>v{version}</option>)}
      </select></label></div>}
    {more && <button className="btn-light mt-3" disabled={loading} onClick={() => setBefore(entries.at(-1).version)}>Load older versions</button>}
    {selected && !active && <p className="mt-3 text-sm" role="status">Opening saved version…</p>}
    {active?.error && <Notice warning>{active.error}</Notice>}
    {entry && <div className="mt-4 border-t border-line pt-3"><strong>Viewing v{entry.version}</strong> · {label(entry.event)}<p className="mt-1 text-xs text-muted">{entry.actor} · {new Date(entry.recorded_at).toLocaleString()}</p>
      {entry.event === 'migration_baseline' && <p className="mt-2 text-sm">First retained snapshot of an existing record. Earlier states were not reconstructed.</p>}
      {caseId && <a className="mt-2 inline-block py-2 text-sm text-plum underline" href={`#case/${caseId}/versions/${entry.version}`}>Link to this version</a>}</div>}
    </section>
    {diff && <section className="panel p-5 sm:p-6"><h3 className="font-semibold">Changes from v{compare} to v{selected}</h3>
      {!diff.length && <p>No fields changed.</p>}
      <ul className="divide-y divide-line">{diff.map(change => <li key={change.path} className="py-3"><p className="break-data font-mono text-xs font-semibold">{change.path}</p>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">{[['Before',change.left],['After',change.right]].map(([caption,value]) => <div className="min-w-0 rounded bg-paper p-3" key={caption}><p className="mb-1 text-xs font-semibold">{caption}</p><StoredData value={value}/></div>)}</div></li>)}</ul></section>}
    {caseId && snapshot && <CaseFile key={selected} archived caseItem={{...snapshot, findings: snapshot.findings.map(finding => ({ ...finding, history: snapshot.history.filter(row => row.finding_id === finding.id) }))}}/>}
    {snapshot && <details className="panel p-5" open={!caseId}><summary className="cursor-pointer font-semibold">Complete saved record</summary><div className="mt-3"><StoredData value={snapshot}/></div></details>}
  </div>;
}
