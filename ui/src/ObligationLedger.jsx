import { useState } from 'react';

export function ObligationLedger({ cases }) {
  const [filter, change] = useState('all');
  const rows = (cases || []).flatMap(work => {
    const findings = work.findings || [];
    const entries = findings.map(finding => ({id:finding.id, href:`#case/${work.id}/finding/${finding.id}`, doc:work.document,
      summary:finding.answer, owner:finding.owner, deadline:finding.deadline, status:finding.status, severity:finding.severity}));
    const mapped = new Set(findings.map(finding => finding.duty_id));
    for (const unit of work.inventory || []) {
      for (const duty of unit.duties || []) if (!mapped.has(duty.id)) entries.push({id:duty.id, doc:work.document, href:`#case/${work.id}`, summary:duty.summary, status:'unmapped'});
      if (unit.label === 'unclear') entries.push({id:unit.clause, doc:work.document, href:`#case/${work.id}`, summary:`Unclear source clause: ${unit.clause}`, status:'needs_evidence'});
    } return entries;
  });
  const visible = rows.filter(row => filter==='all' || (filter==='open' ? !['approved','rejected'].includes(row.status) : row.status===filter));
  return <section className="panel p-5 sm:p-6"><p className="section-tag">Obligation tracking</p><h2 className="mt-1 text-xl font-semibold">Obligation register</h2>
    <p className="mt-1 text-sm text-muted">Review status is not remediation status. Event-relative deadlines remain relative until their trigger is known.</p>
    <label className="label mt-3">Filter obligations<select className="field mt-1 max-w-xs" value={filter} onChange={event=>change(event.target.value)}>{['all','open','approved','rejected','unmapped','needs_evidence'].map(value=><option key={value} value={value}>{value.replace('_',' ')}</option>)}</select></label>
    <details className="mt-3"><summary className="cursor-pointer py-2 font-semibold">Inspect obligations · {visible.length}</summary><ul className="divide-y divide-line">{visible.map(row=><li key={row.href+row.id} className="py-3"><a href={row.href} className="break-data text-sm font-semibold text-plum underline">{row.doc} · {row.summary}</a><p className="mt-1 break-data text-xs text-muted">{row.status?.replaceAll('_',' ')} · Severity: {row.severity || 'not assessed'} · Owner: {row.owner || 'not assigned'} · Due: {row.deadline || 'not established'}</p></li>)}</ul></details></section>;
}
