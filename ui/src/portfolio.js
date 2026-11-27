export function portfolio(cases) {
  if (!Array.isArray(cases)) return null;
  const findings = cases.flatMap(work => work.findings || []);
  const gaps = findings.filter(finding => finding.kind === 'gap' && finding.status !== 'rejected');
  const inventoried = cases.filter(work => work.inventory?.length);
  const duties = inventoried.flatMap(work => work.inventory.flatMap(unit => unit.duties || []));
  const verified = findings.filter(finding => finding.verification?.citations_valid === true && finding.citations?.some(ref => ref.quote && ref.locator));
  const scores = findings.map(finding => finding.trust?.score).filter(value => Number.isFinite(value) && value >= 0 && value <= 1);
  const approved = findings.filter(finding => finding.status === 'approved').length;
  const rejected = findings.filter(finding => finding.status === 'rejected').length;
  return { cases:cases.length, inventoried:inventoried.length, clauses:inventoried.reduce((count,work)=>count+work.inventory.length,0),
    duties:duties.length, mapped:duties.filter(duty=>duty.mapping==='drafted').length, findings:findings.length, verified:verified.length,
    pending:findings.filter(finding=>finding.status==='awaiting_review').length, gaps:gaps.length, high:gaps.filter(finding=>finding.severity==='high').length,
    approved, rejected, scored:scores.length, confidence:scores.length ? scores.reduce((total,value)=>total+value,0)/scores.length : null };
}

export function taskDeadlines(cases, tasks, today = new Date().toISOString().slice(0,10)) {
  if (!Array.isArray(cases) || !Array.isArray(tasks)) return null;
  const deadlines = new Map(cases.flatMap(work => (work.findings || []).map(finding => [finding.id, finding.deadline])));
  const open = tasks.filter(task => ['open','in_progress'].includes(task.status));
  const dated = open.map(task => deadlines.get(task.finding_id)).filter(value => {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isFinite(date.getTime()) && date.toISOString().startsWith(value);
  });
  return {open:open.length, dated:dated.length, overdue:dated.filter(date => date < today).length};
}
