import { useEffect, useRef, useState } from 'react';
import { Badge, Notice } from './Workbench.jsx';
import { Icon } from './Visuals.jsx';
import { policyKey, VersionHistory } from './VersionHistory.jsx';
import { AnswerEvidence } from './Quality.jsx';

export const agentPages = {
  '#assistant': { title: 'Policy assistant', label: 'Employee Q&A', description: 'Ask a workplace question. The assistant can open approved handbook clauses, but cannot grant an exception.' },
  '#discovery': { title: 'Personal-data discovery', label: 'Privacy review', description: 'Find fields that may contain personal data. The agent inspects sample schemas, never customer records.' },
  '#monitor': { title: 'Regulator monitor', label: 'Publication watch', description: 'Track additions to official regulator feeds. New publications are leads for officer review, not approved obligations.' },
};

async function requestAgent(path, signal, method = 'GET', body) {
  const response = await fetch(`/api/agents/${path}`, { signal: AbortSignal.any([signal, AbortSignal.timeout(method === 'GET' ? 15000 : 360000)]), method, cache: 'no-store',
    ...(body ? { headers: { 'Content-Type': 'application/json', ...(path === 'policy' && { 'X-History-Key': policyKey() }) }, body: JSON.stringify(body) } : {}) });
  if (!response.ok) throw new Error(response.status === 429 ? 'Both agents are busy. Please try again shortly.' : `Service unavailable (HTTP ${response.status}). No new result is available.`);
  return response.json();
}

function useRequest() {
  const current = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => () => current.current?.abort(), []);
  const send = async (path, method, body, accept, onError) => {
    if (current.current && !current.current.signal.aborted) return;
    const controller = new AbortController();
    current.current = controller;
    setError(''); setBusy(true);
    try { const result = await requestAgent(path, controller.signal, method, body); if (!controller.signal.aborted) accept(result); }
    catch (problem) { if (!controller.signal.aborted) { const message = problem.name === 'TimeoutError' ? 'The request timed out. Please try again.' : problem.message; setError(message); onError?.(message); } }
    finally { if (!controller.signal.aborted) { current.current = null; setBusy(false); } }
  };
  return { busy, error, send };
}

function Steps({ steps }) {
  return steps?.length ? <details className="mt-3 text-xs text-muted"><summary className="w-fit py-2">Agent tool calls · {steps.length}</summary><p className="mt-1 font-mono">{steps.join(' → ')}</p></details> : null;
}

const starters = ['Can we store customer data in Mossquill Desk?', 'When is supplier access removed?', 'How do customers report a failed transfer?'];

function Policy() {
  const [question, setQuestion] = useState('');
  const [thread, setThread] = useState([]);
  const input = useRef(null);
  const transcript = useRef(null);
  const follow = useRef(true);
  const { send, busy } = useRequest();
  const context = thread.filter(turn => turn.result).slice(-3).map(turn => ({ question:turn.text, citation_ids:turn.result.citations.map(citation => citation.id) }));
  useEffect(() => {
    const box = transcript.current;
    if (!follow.current || !box || !thread.length) return;
    const reply = box.lastElementChild?.lastElementChild;
    if (reply && reply.offsetHeight > box.clientHeight-32) box.scrollTop += reply.getBoundingClientRect().top-box.getBoundingClientRect().top-12;
    else box.scrollTop = box.scrollHeight;
  }, [thread]);
  const insert = text => { setQuestion(text); input.current?.focus(); };
  const ask = (event) => {
    event.preventDefault(); const text = question.trim(); if (busy || text.length < 3) return;
    const id = crypto.randomUUID(); follow.current=true; setThread(previous => [...previous, {id,text}]); setQuestion('');
    const finish = update => setThread(previous => previous.map(turn => turn.id===id ? {...turn,...update} : turn));
    send('policy', 'POST', { question:text, context }, result=>finish({result}), error=>finish({error}));
  };
  return <section className="panel overflow-hidden" aria-label="Policy conversation">
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-6"><div className="flex items-center gap-3"><span className="rounded-lg bg-lilac p-2 text-plum"><Icon name="chat" size={20}/></span><div><h2 className="font-semibold">Conversation</h2><p className="text-xs text-muted">Sources: approved staff handbook and operating policies</p></div></div><button type="button" className="btn-light" disabled={busy || !thread.length} onClick={()=>{setThread([]);insert('');}}>New chat</button></header>
    <div ref={transcript} role="log" aria-label="Conversation messages" aria-live="polite" tabIndex="0" onScroll={event=>{const box=event.currentTarget;follow.current=box.scrollHeight-box.clientHeight-box.scrollTop<80;}} className="policy-log space-y-6 overflow-y-auto overscroll-contain bg-paper p-3 sm:p-6">
      {!thread.length && <div className="mx-auto flex min-h-full max-w-xl flex-col items-center justify-center gap-3 py-5 text-center"><span className="rounded-full border border-line bg-white p-3 text-plum"><Icon name="book" size={24}/></span><h3 className="text-xl font-semibold">What does our policy say?</h3><p className="text-sm text-muted">Start with a workplace question. Then ask a follow-up or open the clause behind the answer.</p><div className="flex flex-wrap justify-center gap-2">{starters.map(text=><button className="btn-light text-left" key={text} onClick={()=>insert(text)}>{text}</button>)}</div></div>}
      {thread.map(({id,text,result,error})=><div key={id} className="space-y-3"><article aria-label="Your message" className="ml-auto w-fit max-w-[88%] rounded-2xl rounded-tr-sm border border-[#bfd4ed] bg-lilac px-4 py-3"><p className="eyebrow text-plum">You</p><p className="break-data mt-1 whitespace-pre-wrap text-sm">{text}</p></article>
        <article aria-label="Assistant reply" className="mr-auto w-fit max-w-[94%] rounded-2xl rounded-tl-sm border border-line bg-white px-4 py-3 sm:max-w-[78%] sm:px-5"><p className="eyebrow flex items-center gap-2 text-muted"><Icon name="book" size={14}/>Policy assistant</p>
        {result ? <><p className="mt-2"><Badge tone={result.status==='grounded'?'green':'amber'}>{result.status==='grounded'?'Approved policy excerpt':'More information needed'}</Badge></p><p className="mt-2 break-data whitespace-pre-wrap text-sm leading-relaxed">{result.answer}</p><AnswerEvidence result={result}/><Steps steps={result.steps}/></> : error ? <><p className="mt-2 text-sm" role="alert">{error}</p><button type="button" className="btn-light mt-2" onClick={()=>insert(text)}>Edit and retry</button></> : <p className="mt-2 text-sm text-muted">Checking the approved handbook…</p>}</article></div>)}
    </div><form onSubmit={ask} className="border-t border-line p-4 sm:px-6"><label htmlFor="policy-question" className="label">Message the policy assistant</label><div className="mt-1 flex flex-wrap items-end gap-2 sm:flex-nowrap"><textarea ref={input} id="policy-question" className="field min-w-0 flex-1 basis-full" rows="2" maxLength="1000" required minLength="3" value={question} onChange={event=>setQuestion(event.target.value)} onKeyDown={event=>{if(event.key==='Enter' && !event.shiftKey && !event.nativeEvent.isComposing){event.preventDefault();event.currentTarget.form.requestSubmit();}}} placeholder={thread.length?'Ask a follow-up…':'Ask about an internal policy…'} aria-describedby="policy-help"/><button type="submit" className="btn-primary shrink-0" disabled={busy||question.trim().length<3}>Send <Icon name="arrow" size={16}/></button></div><p id="policy-help" className="mt-2 text-xs text-muted">Enter to send · Shift+Enter for a new line. Don’t include personal details.</p></form>
  </section>;
}

const labels = {contact:'Contact information',personal_identifier:'Personal identifier',possibly_personal:'Possibly personal',no_signal:'No schema signal',unclear:'Unclear'};
const flaggedCategories = new Set(['contact','personal_identifier','possibly_personal']);

function ScanFields({result}) {
  const complete = result.status === 'complete';
  const flagged = result.fields.filter(field => flaggedCategories.has(field.category));
  const groups = [['Flagged for review', flagged], ['Unclear — needs manual review', result.fields.filter(field => field.category === 'unclear')], ['No schema signal', result.fields.filter(field => field.category === 'no_signal')]];
  return <div aria-live="polite" className="border-t border-line pt-4"><h3 className="font-semibold">{complete ? 'Schema scan complete' : 'Incomplete scan — manual review required'}</h3>
    <p className="mt-1 text-sm text-muted">{result.database} · {complete ? `${flagged.length} of ${result.fields.length} fields flagged for review.` : 'The agent could not classify every field. No reliable flag count is available.'}</p>
    {groups.filter(([,fields])=>fields.length).map(([label,fields])=><section key={label} aria-label={label} className="mt-4"><h4 className="font-semibold">{label}</h4><ul className="divide-y divide-line">{fields.map(field=><li key={`${field.table}.${field.column}`} className="flex flex-wrap items-center justify-between gap-2 py-3"><span className="break-data font-mono text-sm">{field.table}.{field.column}</span><Badge tone={field.category==='no_signal'?'neutral':'amber'}>{labels[field.category]}</Badge></li>)}</ul></section>)}<Steps steps={result.steps}/></div>;
}

function Discovery({source, onSource}) {
  const [result, setResult] = useState(null);
  const [databases, setDatabases] = useState([]);
  const catalog = useRequest();
  const scan = useRequest();
  const load = () => catalog.send('discovery/databases','GET',null,setDatabases);
  useEffect(()=>{load();},[]);
  return <section className="panel max-w-4xl p-5 sm:p-7"><p className="section-tag">Schema scan</p><h2 className="mt-2 text-xl font-semibold">Scan a sample database</h2><p className="mt-2 text-sm text-muted">Only table names, column names and types are inspected. Flags are candidates for DPDP review, not legal classifications.</p>
    {catalog.error ? <Notice warning>{catalog.error} <button className="btn-light" onClick={load}>Retry database list</button></Notice> : <label className="label mt-4 max-w-md">Sample database<select className="field mt-1" value={source} disabled={!databases.length || scan.busy} onChange={event=>{setResult(null);onSource(event.target.value);}}>{databases.length ? databases.map(db=><option key={db.id} value={db.id}>{db.name} · {db.id}</option>) : <option value={source}>Loading sample databases…</option>}</select></label>}
    <button className="btn-primary my-4" disabled={scan.busy || !databases.some(db=>db.id===source)} onClick={() => {setResult(null);scan.send(`discovery?source=${encodeURIComponent(source)}`,'POST',null,setResult);}}><Icon name="search" size={16}/>{scan.busy ? 'Inspecting schema…' : 'Scan sample database'}</button>{scan.error && <Notice warning>{scan.error}</Notice>}
    {result && <ScanFields result={result}/>}
  </section>;
}

const stamp = (value) => value ? new Date(value).toLocaleString() : 'Not yet checked';
function Monitor({onSources}) {
  const [result, setResult] = useState(null);
  const { send, busy, error } = useRequest();
  const load = () => send('monitor','GET',null,value=>{setResult(value);onSources(value.sources);});
  useEffect(() => { load(); const timer = setInterval(load, 60000); return () => clearInterval(timer); }, []);
  return <div className="max-w-5xl space-y-4"><section className="panel p-5 sm:p-7"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-xl font-semibold">Feed health</h2><button className="btn-light" disabled={busy} onClick={load}><Icon name="refresh" size={16}/>{busy ? 'Loading…' : 'Refresh inbox'}</button></div><p className="mt-2 text-sm text-muted">A background worker checks for publications even when this page is closed. The first successful check sets the baseline.</p>
    <a className="btn-light mt-3" href="#sources">Manage websites and fetch now</a>
    {error && <Notice warning>{error}</Notice>}{result && <ul className="mt-4 divide-y divide-line">{result.sources.map(source => {const late = source.automatic && source.checked_at && Date.now()-Date.parse(source.checked_at) > source.interval_minutes*120000; return <li key={source.source} className="flex flex-wrap items-center justify-between gap-2 py-3"><div><strong>{source.name || source.source}</strong><p className="text-xs text-muted">Last checked: {stamp(source.checked_at)} · Last success: {stamp(source.last_success)}</p></div><Badge tone={source.error || late ? 'amber' : source.last_success ? 'green' : 'neutral'}>{source.error ? 'Feed unavailable' : late ? 'Check overdue' : source.last_success ? 'Checked' : 'Waiting for first check'}</Badge></li>;})}</ul>}</section>
    <section className="panel p-5 sm:p-7"><h2 className="text-xl font-semibold">Publication inbox</h2><p className="mt-1 text-sm text-muted">Open an official source for triage. Discovery does not approve or interpret a new circular.</p>
    {result && (result.items.length ? <ul className="mt-3 divide-y divide-line">{result.items.map(item => <li key={`${item.source}-${item.url}`} className="py-3"><Badge tone={item.baseline ? 'neutral' : 'violet'}>{item.baseline ? 'Baseline' : 'New publication'}</Badge><a href={item.url} target="_blank" rel="noreferrer" className="mt-1.5 block break-data font-semibold text-plum underline">{item.title}</a><p className="mt-1 text-xs text-muted">{item.source} · First seen {stamp(item.first_seen)}</p></li>)}</ul> : <p className="mt-3 text-sm text-muted">No publications recorded yet.</p>)}</section></div>;
}

export function AgentDesk({ route }) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState(route === '#discovery' ? 'DEMO-DB-01' : 'RBI');
  const [sites,setSites] = useState([]);
  const kind = route === '#assistant' ? 'policy' : route === '#discovery' ? 'discovery' : 'feed';
  return <div className="space-y-4">{kind === 'policy' ? <Policy/> : kind === 'discovery' ? <Discovery source={source} onSource={setSource}/> : <Monitor onSources={setSites}/>}
    <button className="btn-light" aria-expanded={open} onClick={() => setOpen(value => !value)}>{open ? 'Hide version history' : 'View version history'}</button>
    {open && <div className="max-w-5xl space-y-3">{kind === 'feed' && <label className="label">Regulator history<select className="field mt-1 max-w-xs" value={source} onChange={event => setSource(event.target.value)}>{sites.map(site=><option key={site.source} value={site.source}>{site.name || site.source}</option>)}</select></label>}
      <VersionHistory key={kind+source} base={`/api/agents/${kind}/versions`} source={kind === 'policy' ? '' : source} privateHistory={kind === 'policy'}/></div>}</div>;
}
