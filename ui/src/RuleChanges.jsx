import { useEffect, useMemo, useState } from 'react';
import { Icon } from './Visuals.jsx';
import { readable, scoreText } from './model.js';
import { FindingList, impact, reviewStatuses } from './FindingList.jsx';
import { wordChanges } from './wordChanges.js';

const listRoute = department => department ? `#dept/${department}` : '#changes';

function useRead(path) {
  const [result, setResult] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(path, {cache:'no-store', signal:controller.signal});
        if (!response.ok) throw Error(response.status === 409 ? 'The original evidence could not be verified. No comparison is shown.' : response.status === 404 ? 'This finding was not found.' : 'Could not load this data.');
        const data = await response.json();
        if (!controller.signal.aborted) setResult({path, attempt, data});
      } catch (error) {
        if (!controller.signal.aborted) setResult({path, attempt, error:error.message});
      }
    }
    load();
    return () => controller.abort();
  }, [path, attempt]);
  return {...(result?.path === path && result.attempt === attempt ? result : {}), retry:() => setAttempt(value => value + 1)};
}

function Pending({request}) {
  return <div role="status" className="flex flex-wrap items-center gap-3 py-3 text-sm text-muted">{request.error || 'Loading…'}{request.error && <button className="btn-light" onClick={request.retry}>Try again</button>}</div>;
}

function Baseline() {
  const request = useRead('/api/rule-baseline');
  if (!request.data) return <Pending request={request}/>;
  return <ul className="mt-3 divide-y divide-line">{request.data.map(row => <li key={row.document+row.id} className="py-3"><strong className="text-sm">{row.id} · {row.title}</strong><p className="mt-1 text-sm leading-relaxed">{row.text}</p><p className="mt-1 break-data font-mono text-xs text-muted">{row.locator}{row.effective && ` · Effective ${row.effective}`}</p></li>)}</ul>;
}

function Catalogue({department}) {
  const request = useRead('/api/rule-changes'+(department ? `?department=${department}` : ''));
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState('');
  const rows = request.data?.filter(row => !filter || row.kind === filter);
  return <>
    <details className="panel px-5 py-3" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer py-2 font-semibold">1. Inspect the approved policy baseline</summary>
      <p className="text-sm text-muted">These are the demo handbooks used for mapping. Each comparison uses the policy version available to that case, not a later revision.</p>{open && <Baseline/>}
    </details>
    <section className="panel"><div className="flex flex-wrap items-end justify-between gap-3 border-b border-line p-5"><div><h2 className="text-xl font-semibold">2. Compare incoming rules</h2><p className="mt-1 text-sm text-muted">{department ? `${department} findings` : 'Findings from all departments'} · Select a finding to inspect its evidence.</p></div><label className="label">Impact<select className="field mt-1" value={filter} onChange={event=>setFilter(event.target.value)}><option value="">All impacts</option>{Object.entries(impact).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label></div>
      {!rows ? <div className="px-5"><Pending request={request}/></div> : rows.length ? <FindingList rows={rows} department={department}/> : <p className="p-5 text-sm">{filter ? 'No findings match this impact.' : 'No findings yet. Add a circular and let its investigation finish before comparing it.'}</p>}
    </section></>;
}

function Excerpt({part, children}) {
  return <figure className="mt-3 min-w-0 border-l-2 border-line pl-3"><blockquote className="break-data whitespace-pre-line leading-relaxed">{children || part.quote}</blockquote><figcaption className="mt-2 break-data text-xs text-muted"><strong>{part.title}</strong> · {part.locator}{!part.document.startsWith('PDF-') && ` · ${part.document}`}{part.dates?.effective && ` · Effective ${part.dates.effective}`}{part.document.startsWith('PDF-') && <> · <a className="font-semibold text-plum underline" href={`/api/documents/${part.document}`}>Download cited PDF</a></>}</figcaption></figure>;
}

function EvidenceCard({label, title, children}) {
  return <section className="panel p-5"><p className="section-tag">{label}</p><h2 className="mt-2 text-xl font-semibold">{title}</h2>{children}</section>;
}

function MarkedWords({parts}) {
  return parts.map((part,index) => part.different ? <mark key={index} className="rounded-sm bg-amber-100 text-amber-950">{part.text}</mark> : part.text);
}

function SelectedPdf({url, incoming}) {
  const request = useRead(url);
  const [earlier, setEarlier] = useState('');
  const [current, setCurrent] = useState(0);
  const old = request.data?.find(part => part.id===earlier);
  const latest = incoming[current];
  const diff = useMemo(()=>old && wordChanges(old.quote,latest.quote),[old,latest]);
  if (!request.data) return <Pending request={request}/>;
  return <div className="mt-3 space-y-4"><label className="label">Earlier passage<select className="field mt-1" value={earlier} onChange={event=>setEarlier(event.target.value)}><option value="">Choose a passage</option>{request.data.map(part=><option key={part.id} value={part.id}>{part.locator} · {part.quote.slice(0,90)}</option>)}</select></label>
    {incoming.length>1 && <label className="label">Incoming passage<select className="field mt-1" value={current} onChange={event=>setCurrent(Number(event.target.value))}>{incoming.map((part,index)=><option key={index} value={index}>{part.locator} · {part.quote.slice(0,90)}</option>)}</select></label>}
    {old && <><p className="text-sm text-muted">{diff ? 'Highlighted words differ between these excerpts.' : 'Read the excerpts side by side.'} This selection is not part of the finding’s verified amendment history.</p><div className="grid gap-4 lg:grid-cols-2"><div><h3 className="font-semibold">Selected earlier wording</h3><Excerpt part={old}>{diff && <MarkedWords parts={diff.old}/>}</Excerpt></div><div><h3 className="font-semibold">Incoming wording</h3><Excerpt part={latest}>{diff && <MarkedWords parts={diff.incoming}/>}</Excerpt></div></div></>}
  </div>;
}

function EarlierPdfs({finding}) {
  const base = `/api/rule-changes/${finding.id}/earlier-pdfs`;
  const request = useRead(base);
  const [selected, choose] = useState('');
  if (!request.data) return <Pending request={request}/>;
  if (!request.data.length) return <p className="mt-2 text-sm text-muted">No eligible earlier PDF is in the register. <a href="#sources" className="font-semibold text-plum underline">Add the earlier source</a> with its original issue date, then reopen this comparison.</p>;
  return <div className="mt-3"><label className="label">Earlier PDF<select className="field mt-1" value={selected} onChange={event=>choose(event.target.value)}><option value="">Choose an earlier source</option>{request.data.map(row=><option key={row.id} value={row.id}>{row.title} · {row.issued}</option>)}</select></label>{selected && <SelectedPdf key={selected} url={base+'/'+selected} incoming={finding.incoming}/>}</div>;
}

function Detail({id, department}) {
  const request = useRead('/api/rule-changes/'+encodeURIComponent(id));
  const finding = request.data;
  const [highlight, setHighlight] = useState(false);
  const [comparePdf, setComparePdf] = useState(false);
  const diff = useMemo(() => finding?.prior.length===1 && finding.incoming.length===1 && finding.prior[0].amended_by===finding.incoming[0].id
    ? wordChanges(finding.prior[0].quote, finding.incoming[0].quote) : null, [finding]);
  if (!finding) return <Pending request={request}/>;
  const highlighted = side => highlight && diff && <MarkedWords parts={diff[side]}/>;
  const baseline = <EvidenceCard label="Internal baseline" title="Current approved policy">{finding.policies.map((part,index)=><Excerpt key={index} part={part}/>)}</EvidenceCard>;
  return <>
    <section className="panel p-5"><p className="section-tag">{impact[finding.kind]} · {reviewStatuses[finding.status]}</p><h2 className="mt-2 text-2xl font-semibold">{finding.title}</h2><p className="mt-2 text-sm text-muted">{readable(finding.severity)} severity · Revision {finding.revision} · Advisory score: {scoreText(finding.score)}</p></section>
    {diff && <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={highlight} onChange={event=>setHighlight(event.target.checked)}/>Highlight wording differences between the two regulatory excerpts</label>}
    <div className="grid gap-4 lg:grid-cols-2">{finding.prior.length ? <EvidenceCard label="Regulatory history" title="Earlier regulatory rule">{finding.prior.map((part,index)=><div key={index} className="mt-3"><p className="text-sm font-semibold">{part.relation === 'withdraws_in_full' ? 'Withdrawn in full' : 'Amended in part'} at clause level</p><Excerpt part={part}>{highlighted('old')}</Excerpt></div>)}</EvidenceCard> : baseline}
      <EvidenceCard label="Incoming circular" title="New regulatory wording">{finding.incoming.map((part,index)=><Excerpt key={index} part={part}>{highlighted('incoming')}</Excerpt>)}</EvidenceCard></div>
    {finding.prior.length ? baseline : <p className="text-sm text-muted">No earlier regulatory clause is verified as amended or withdrawn by this finding. The handbook comparison is not proof that an earlier regulation changed.</p>}
    {finding.document?.startsWith('PDF-') && <details className="panel p-5" onToggle={event=>setComparePdf(event.currentTarget.open)}><summary className="cursor-pointer py-1 font-semibold">Compare with an earlier uploaded PDF</summary><p className="mt-2 text-sm text-muted">Pick an older circular and clause to inspect wording differences. Choosing a source does not establish that one regulation replaces another.</p>{comparePdf && <EarlierPdfs finding={finding}/>}</details>}
    <section className="panel p-5"><p className="section-tag">Officer review</p><h2 className="mt-2 text-xl font-semibold">What changes?</h2><p className="mt-2 break-data leading-relaxed">{finding.answer}</p><h3 className="mt-5 font-semibold">Recommended action</h3><p className="mt-1 break-data leading-relaxed">{finding.action || 'No action was drafted.'}</p><dl className="my-4 grid gap-3 border-y border-line py-3 text-sm sm:grid-cols-2"><div><dt className="text-muted">Responsible owner</dt><dd className="font-semibold">{finding.owner || 'Not specified'}</dd></div><div><dt className="text-muted">Deadline or trigger</dt><dd className="font-semibold">{finding.deadline || 'Not specified'}</dd></div></dl><p className="mb-3 text-sm text-muted">Officer sign-off records a decision. It does not rewrite the approved handbook.</p><div className="flex flex-wrap gap-2"><a href={`#case/${finding.case_id}/finding/${finding.id}`} className="btn-primary">{finding.status==='awaiting_review'?'Open officer review':'View officer decision'}<Icon name="arrow" size={16}/></a><a href={`#case/${finding.case_id}/versions`} className="btn-light">Case version history</a></div></section>
    <a href={listRoute(department)} className="btn-light">Back to findings</a></>;
}

export function RuleChanges({heading, department, id}) {
  return <div className="space-y-5 py-3 sm:py-5"><header><a className="inline-flex min-h-9 items-center text-sm font-semibold text-plum underline" href={department || id ? listRoute(department) : '#dashboard'}>{department ? `${department} dashboard` : id ? 'All comparisons' : 'Dashboard'}</a><h1 ref={heading} tabIndex="-1" className="mt-2 w-fit text-3xl font-semibold tracking-tight sm:text-4xl">{id ? 'Rule comparison' : 'Rule changes'}</h1><p className="mt-2 text-sm text-muted">{id ? 'Compare the cited passages before deciding whether the internal policy needs to change.' : 'Start with the approved rules, inspect a new requirement, then send any proposed change for sign-off.'}</p></header>{id ? <Detail id={id} department={department}/> : <Catalogue department={department}/>}</div>;
}
