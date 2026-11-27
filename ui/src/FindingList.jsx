import { readable, sourceTitle } from './model.js';

export const impact = {gap:'Policy gap', covered:'Already covered', changed:'Regulatory change'};
export const reviewStatuses = {awaiting_review:'Pending', approved:'Approved', rejected:'Rejected'};

export function FindingList({rows, department}) {
  const base = department ? `#changes/${department}` : '#changes';
  return <ul className="divide-y divide-line">{rows.map(row => <li key={row.id}>
    <a href={`${base}/${row.id}`} className="block break-data p-5 hover:bg-paper focus-visible:outline-offset-[-3px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold text-plum underline">{row.title || sourceTitle(row.document)}</span>
        <span className="rounded bg-paper px-2 py-1 text-xs font-semibold">{reviewStatuses[row.status] || readable(row.status)}</span>
      </div>
      <p className="my-2 text-sm leading-relaxed">{row.summary}</p>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        <span>Finding {row.number}{row.locator && ` · ${row.locator}`}</span><span>{impact[row.kind] || readable(row.kind)}</span>
        <span>{readable(row.severity)} severity</span>{row.owner && <span>Owner: {row.owner}</span>}{!department && row.department && <span>{row.department}</span>}
      </div>
    </a>
  </li>)}</ul>;
}
